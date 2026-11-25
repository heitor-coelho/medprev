import type { Metadata } from "next";
import { Campaigns } from "@/features/legal/campaigns";

export const metadata: Metadata = { title: "Campanhas" };

export default function Page() {
  return <Campaigns />;
}
