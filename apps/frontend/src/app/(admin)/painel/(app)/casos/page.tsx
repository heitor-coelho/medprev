import type { Metadata } from "next";
import { Cases } from "@/features/legal/cases";

export const metadata: Metadata = { title: "Casos do escritório" };

export default function Page() {
  return <Cases />;
}
