import { Link } from "@tanstack/react-router";
import { NAV } from "./nav";

export function Sidebar() {
  return (
    <aside className="sticky top-12 hidden h-[calc(100vh-3rem)] w-52 shrink-0 border-r border-sidebar-border bg-sidebar md:block">
      <nav aria-label="Primary" className="flex flex-col gap-0.5 p-2">
        {NAV.map((n) => (
          <Link
            key={n.to}
            to={n.to}
            activeOptions={{ exact: true }}
            className="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm text-sidebar-foreground hover:bg-sidebar-accent"
            activeProps={{
              className:
                "bg-sidebar-accent text-sidebar-accent-foreground font-medium [&>svg]:text-primary",
            }}
          >
            <n.icon className="size-4" aria-hidden />
            {n.label}
          </Link>
        ))}
      </nav>
      <p className="absolute bottom-3 left-3 right-3 text-[11px] leading-snug text-muted-foreground">
        Indian listed equities · daily EOD prices. Research only — not trading advice.
      </p>
    </aside>
  );
}
