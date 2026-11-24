import Link from "next/link";
import type { ReactNode } from "react";
import { Container } from "@/components/ui/container";
import { brand } from "@/lib/brand";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <header className="border-b border-slate-200">
        <Container>
          <div className="flex h-16 items-center justify-between">
            <Link href="/" className="text-lg font-semibold text-brand-900">
              {brand.name}
            </Link>
          </div>
        </Container>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-slate-200 py-8 text-sm text-slate-600">
        <Container>
          <p>
            Conteúdo informativo. A análise de cada situação é feita individualmente por
            advogado, sem garantia de resultado.
          </p>
        </Container>
      </footer>
    </>
  );
}
