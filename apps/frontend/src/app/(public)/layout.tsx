import Link from "next/link";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/site/brand-mark";
import { wrap } from "@/components/site/wrap";
import { VisitBeacon } from "@/features/analytics/visit-beacon";
import { brand } from "@/lib/brand";

const nav = [
  { href: "/#para-quem", label: "Para quem é" },
  { href: "/#teto", label: "O teto do INSS" },
  { href: "/#como-funciona", label: "Como funciona" },
  { href: "/#duvidas", label: "Dúvidas" },
];

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <div className="bg-brand-800 text-[13.5px] text-[#CFE0F1]">
        <div className={`${wrap} py-2`}>
          Atendimento por consultor e análise jurídica por advogados parceiros. Seus dados protegidos pela LGPD.
        </div>
      </div>

      <header className="sticky top-0 z-30 border-b border-line bg-white">
        <div className={`${wrap} flex min-h-[76px] items-center justify-between gap-6`}>
          <Link
            href="/"
            className="flex items-center gap-2.5 text-[22px] font-extrabold tracking-tight text-ink"
          >
            <BrandMark />
            {brand.name}
          </Link>
          <nav aria-label="Principal" className="flex items-center gap-8 text-[15.5px] font-medium">
            {nav.map((item) => (
              <Link key={item.href} href={item.href} className="hidden text-ink hover:text-brand-700 lg:inline">
                {item.label}
              </Link>
            ))}
            <Link
              href="/#verificar"
              className="inline-flex min-h-[46px] items-center rounded-full bg-brand-700 px-5 font-semibold text-white hover:bg-brand-800"
            >
              Verificar meu caso
            </Link>
          </nav>
        </div>
      </header>

      <VisitBeacon />
      <main className="flex-1">{children}</main>

      <footer className="bg-ink text-[14.5px] text-[#AEBBCB]">
        <div className={`${wrap} grid gap-10 py-16 md:grid-cols-[1.6fr_1fr_1fr]`}>
          <div className="grid content-start gap-3.5">
            <span className="flex items-center gap-2.5 text-xl font-extrabold text-white">
              <BrandMark size={30} />
              {brand.name}
            </span>
            <p>Informação e organização de documentos para médicos. Não presta serviço jurídico.</p>
          </div>
          <FooterList
            title="Para médicos"
            links={[
              ["/#teto", "O teto do INSS"],
              ["/#como-funciona", "Como funciona"],
              ["/#verificar", "Verificar meu caso"],
              ["/#duvidas", "Dúvidas frequentes"],
            ]}
          />
          <FooterList
            title="Privacidade"
            links={[
              ["/privacidade", "Política de Privacidade"],
              ["/privacidade#autorizacoes", "Gerenciar autorizações"],
              ["/privacidade#encarregado", "Encarregado de dados"],
            ]}
          />
        </div>
        <div className="border-t border-[#2A3A4C]">
          <div className={`${wrap} flex flex-wrap justify-between gap-4 py-5 text-[13px]`}>
            <span>
              [NOME OU RAZÃO SOCIAL] · CPF/CNPJ [Nº] · Não somos escritório de advocacia: a análise
              jurídica é feita por advogados parceiros.
            </span>
            <span className="text-[#7F8EA0]">Fotos: Pexels</span>
          </div>
        </div>
      </footer>
    </>
  );
}

function FooterList({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <div>
      <h2 className="mb-3.5 text-[14.5px] font-semibold text-white">{title}</h2>
      <ul className="grid gap-2.5">
        {links.map(([href, label]) => (
          <li key={href}>
            <Link href={href} className="hover:text-white">
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
