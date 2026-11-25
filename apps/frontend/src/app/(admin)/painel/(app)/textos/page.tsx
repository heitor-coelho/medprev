import type { Metadata } from "next";
import { ConsentTexts } from "@/features/legal/consent-texts";

export const metadata: Metadata = { title: "Textos de autorização" };

export default function Page() {
  return <ConsentTexts />;
}
