import { LayoutGrid, List, TrendingUp } from "lucide-react";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutGrid },
  { to: "/stocks", label: "All Stocks", icon: List },
  { to: "/performance", label: "Performance", icon: TrendingUp },
] as const;
