import type { Metadata } from "next";
import { wrap } from "@/components/site/wrap";

export const metadata: Metadata = { title: "Política de Privacidade" };

export default function PrivacyPage() {
  return (
    <article className={`${wrap} max-w-[760px] py-16`}>
      <h1 className="text-[clamp(30px,3.6vw,44px)] font-bold tracking-tight">Política de Privacidade</h1>
      <p className="mt-4 rounded-xl bg-brand-50 px-4 py-3 text-[15px] text-[#2B425B]">
        [TEXTO EM APROVAÇÃO PELO ESCRITÓRIO PARCEIRO]
      </p>

      <h2 id="autorizacoes" className="mt-12 text-2xl font-bold tracking-tight">
        Como gerenciar suas autorizações
      </h2>
      <p className="mt-3 text-muted">
        Cada autorização (contato por e-mail, WhatsApp, conteúdos educativos) é registrada
        separadamente, com a versão do texto que você aceitou. Para cancelar, use o link
        &ldquo;Gerenciar minhas autorizações&rdquo; que enviamos por e-mail, ou peça à nossa equipe.
        O cancelamento vale na hora.
      </p>

      <h2 id="encarregado" className="mt-12 text-2xl font-bold tracking-tight">
        Encarregado de dados (DPO)
      </h2>
      <p className="mt-3 text-muted">[NOME DO ENCARREGADO] · [E-MAIL DE CONTATO]</p>
    </article>
  );
}
