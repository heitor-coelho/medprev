import type { Metadata } from "next";
import { LawFirmSettings } from "@/features/auto/law-firm";

export const metadata: Metadata = { title: "Escritório parceiro" };

export default function Page() {
  return <LawFirmSettings />;
}
