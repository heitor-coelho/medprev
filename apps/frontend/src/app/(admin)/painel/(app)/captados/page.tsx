import type { Metadata } from "next";
import { Captured } from "@/features/auto/captured";

export const metadata: Metadata = { title: "Captados" };

export default function Page() {
  return <Captured />;
}
