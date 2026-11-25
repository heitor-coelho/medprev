import type { Metadata } from "next";
import { LeadsBoard } from "@/features/crm/leads-board";

export const metadata: Metadata = { title: "Leads" };

export default function LeadsPage() {
  return <LeadsBoard />;
}
