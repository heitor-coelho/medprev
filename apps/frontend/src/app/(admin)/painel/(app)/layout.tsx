import type { ReactNode } from "react";
import { PanelShell } from "@/features/panel/panel-shell";

export default function AppLayout({ children }: { children: ReactNode }) {
  return <PanelShell>{children}</PanelShell>;
}
