import type { Metadata } from "next";
import { wrap } from "@/components/site/wrap";
import { UploadPage } from "@/features/documents/upload-page";

export const metadata: Metadata = {
  title: "Enviar documentos",
  robots: { index: false, follow: false },
};

export default function SendDocumentsPage() {
  return (
    <section className={`${wrap} max-w-[720px] py-14`}>
      <UploadPage />
    </section>
  );
}
