import type { Metadata } from "next";
import { wrap } from "@/components/site/wrap";
import { OutcomeConfirm } from "@/features/auto/outcome";

export const metadata: Metadata = {
  title: "Retorno do escritório",
  robots: { index: false, follow: false },
};

export default function OutcomePage() {
  return (
    <article className={`${wrap} max-w-[640px] py-16`}>
      <h1 className="mb-6 text-[clamp(28px,3.4vw,40px)] font-bold tracking-tight">Retorno do atendimento</h1>
      <OutcomeConfirm />
    </article>
  );
}
