import type { ReactNode } from "react";
import { StockModalProvider } from "@/components/stocks/StockModalContext";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <StockModalProvider>
      <div className="min-h-screen">
        <Header />
        <div className="flex">
          <Sidebar />
          <main className="min-w-0 flex-1 px-4 py-5 lg:px-6">{children}</main>
        </div>
      </div>
    </StockModalProvider>
  );
}
