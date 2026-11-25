import type { Metadata } from "next";
import { Dashboard } from "@/features/analytics/dashboard";

export const metadata: Metadata = { title: "Indicadores" };

export default function Page() {
  return <Dashboard />;
}
