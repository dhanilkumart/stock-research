"""Authenticated HTTP transport over the existing collector/CSV contracts."""

from __future__ import annotations

import asyncio
import hmac
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from stock_research.bridge.config import BridgeSettings
from stock_research.bridge.jobs import BridgeError, JobManager
from stock_research.ingestion.adapters.breeze import BreezeError
from stock_research.ingestion.breeze_transfer import CollectionRequest


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


class Guard:
    """Authenticate before body parsing; cap streaming/chunked bodies before buffering."""

    def __init__(self, app: ASGIApp, settings: BridgeSettings):
        self.app, self.settings = app, settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope["path"] == "/health" and scope["method"] == "GET":
            await self.app(scope, receive, send)
            return
        auth = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
        expected = ("Bearer " + self.settings.token.get_secret_value()).encode()
        if len(auth) != 1 or not hmac.compare_digest(auth[0], expected):
            await error(401, "unauthorized", "Valid bridge authentication is required.")(
                scope, receive, send
            )
            return
        headers = {k.lower(): v for k, v in scope["headers"]}
        if b"content-encoding" in headers:
            await error(415, "unsupported_encoding", "Compressed request bodies are not accepted.")(
                scope, receive, send
            )
            return
        length = headers.get(b"content-length")
        if length is not None:
            try:
                if int(length) < 0:
                    raise ValueError
                if int(length) > self.settings.max_request_bytes:
                    await error(413, "request_too_large", "Request body exceeds the limit.")(
                        scope, receive, send
                    )
                    return
            except ValueError:
                await error(400, "invalid_request", "Invalid request length.")(scope, receive, send)
                return
        body = bytearray()
        size = 0
        try:
            async with asyncio.timeout(self.settings.request_timeout_seconds):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    size += len(message.get("body", b""))
                    if size > self.settings.max_request_bytes:
                        await error(413, "request_too_large", "Request body exceeds the limit.")(
                            scope, receive, send
                        )
                        return
                    body.extend(message.get("body", b""))
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await error(408, "request_timeout", "Request body deadline exceeded.")(
                scope, receive, send
            )
            return

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return {"type": "http.disconnect"}
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        async def private_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                    ]
                )
            await send(message)

        await self.app(scope, replay, private_send)


def create_app(settings: BridgeSettings, manager: JobManager | None = None) -> ASGIApp:
    store = manager or JobManager(settings)

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        await run_in_threadpool(store.start)
        try:
            yield
        finally:
            await run_in_threadpool(store.close)

    async def health(request: Request) -> Response:
        if store.stop_event.is_set() or store.lease is None:
            return error(503, "unavailable", "Bridge is unavailable.")
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})

    async def submit(request: Request) -> Response:
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            return error(415, "unsupported_media_type", "Use application/json.")
        keys = request.headers.getlist("idempotency-key")
        if len(keys) != 1:
            return error(400, "invalid_idempotency_key", "Supply exactly one Idempotency-Key.")
        try:
            original = CollectionRequest.model_validate_json(await request.body())
        except (ValidationError, BreezeError, ValueError):
            # Pydantic errors include input values; never return/record them.
            return error(
                422,
                "invalid_request",
                "Invalid stock identity, supported symbol or completed-day date range.",
            )
        job = await run_in_threadpool(store.submit, original, keys[0])
        return JSONResponse(
            job.public(),
            status_code=202,
            headers={"Location": f"/v1/history-jobs/{job.request.job_id}"},
        )

    def job_id(request: Request) -> UUID:
        value = request.path_params["job_id"]
        try:
            result = UUID(value)
            if str(result) != value:
                raise ValueError
            return result
        except ValueError:
            raise BridgeError(404, "not_found", "Job not found.") from None

    async def status(request: Request) -> Response:
        job = await run_in_threadpool(store.get, job_id(request))
        return JSONResponse(job.public())

    async def download(request: Request) -> Response:
        if request.query_params:
            return error(400, "invalid_request", "Result downloads accept no query parameters.")
        raw, manifest = await run_in_threadpool(store.download, job_id(request))
        return Response(
            raw,
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{manifest.job_id}.csv"',
                "ETag": f'"{manifest.sha256}"',
                "X-Checksum-SHA256": manifest.sha256,
                "X-CSV-Version": str(manifest.csv_version),
            },
        )

    async def bridge_error(request: Request, exc: Exception) -> Response:
        if isinstance(exc, BridgeError):
            return error(exc.status, exc.code, str(exc))
        return error(500, "internal_error", "Bridge could not complete the request.")

    async def http_error(request: Request, exc: Exception) -> Response:
        return error(
            exc.status_code if isinstance(exc, HTTPException) else 500,
            "http_error",
            "Request route or method is unavailable.",
        )

    app = Starlette(
        debug=False,
        lifespan=lifespan,
        routes=[
            Route("/health", health, methods=["GET"]),
            Route("/v1/history-jobs", submit, methods=["POST"]),
            Route("/v1/history-jobs/{job_id}", status, methods=["GET"]),
            Route("/v1/history-jobs/{job_id}/result", download, methods=["GET"]),
        ],
        exception_handlers={
            BridgeError: bridge_error,
            HTTPException: http_error,
            Exception: bridge_error,
        },
    )

    # Catch storage/configuration failures inside ServerErrorMiddleware so Uvicorn
    # never receives a raw exception to log (which may contain environment details).
    class SafeErrors:
        def __init__(self, inner: ASGIApp):
            self.inner = inner

        async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
            started = False

            async def track(message: Message) -> None:
                nonlocal started
                if message["type"] == "http.response.start":
                    started = True
                if message["type"] in ("lifespan.startup.failed", "lifespan.shutdown.failed"):
                    message = {
                        "type": message["type"],
                        "message": "Bridge lifecycle failed; inspect private configuration and storage.",
                    }
                await send(message)

            try:
                await self.inner(scope, receive, track)
            except Exception:
                if scope["type"] != "http":
                    raise RuntimeError(
                        "Bridge startup/shutdown failed; check private configuration and storage."
                    ) from None
                if not started:
                    await error(500, "internal_error", "Bridge could not complete the request.")(
                        scope, receive, send
                    )

    return SafeErrors(Guard(app, settings))


def configured_app() -> ASGIApp:
    """Uvicorn factory: no .env loading or SDK/DB operations during module import."""
    try:
        return create_app(BridgeSettings())  # type: ignore[call-arg]
    except Exception:
        raise RuntimeError(
            "Invalid bridge configuration; inspect private environment settings."
        ) from None
