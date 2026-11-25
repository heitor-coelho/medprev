"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { BrandMark } from "@/components/site/brand-mark";
import { ApiError, api } from "@/lib/api";
import { brand } from "@/lib/brand";
import { type Me, type Role, roleLabel } from "@/types/auth";
import { Notifications } from "./notifications";

const MeContext = createContext<Me | null>(null);

/** Usuário logado e papel ativo, para as telas do painel. */
export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe fora do PanelShell");
  return me;
}

type Mode = Me["operation_mode"];
const BOTH: Mode[] = ["auto", "assisted"];

// No modo automático, o atendimento manual (Kanban e casos) sai do menu.
const NAV: { href: string; label: string; roles: Role[]; modes?: Mode[] }[] = [
  { href: "/painel", label: "Início", roles: ["ADMIN", "OPERATOR", "LAWYER", "ANALYST"] },
  { href: "/painel/captados", label: "Captados", roles: ["ADMIN"], modes: ["auto"] },
  { href: "/painel/indicadores", label: "Indicadores", roles: ["ADMIN", "OPERATOR", "ANALYST"] },
  { href: "/painel/leads", label: "Leads", roles: ["ADMIN", "OPERATOR", "LAWYER"], modes: ["assisted"] },
  { href: "/painel/casos", label: "Casos do escritório", roles: ["ADMIN", "OPERATOR", "LAWYER"], modes: ["assisted"] },
  { href: "/painel/escritorio", label: "Escritório parceiro", roles: ["ADMIN"] },
  { href: "/painel/campanhas", label: "Campanhas", roles: ["ADMIN", "OPERATOR", "LAWYER", "ANALYST"] },
  { href: "/painel/textos", label: "Textos de autorização", roles: ["ADMIN", "OPERATOR", "LAWYER", "ANALYST"] },
];

export function PanelShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api<Me>("/auth/me/")
      .then(setMe)
      .catch((err: unknown) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          router.replace("/painel/login");
        } else {
          setFailed(true);
        }
      });
  }, [router]);

  async function logout() {
    await api("/auth/logout/", { method: "POST" }).catch(() => undefined);
    router.replace("/painel/login");
  }

  if (failed) {
    return <p className="m-auto p-10 text-muted">Não foi possível carregar o painel. Recarregue a página.</p>;
  }
  if (!me) return <p className="m-auto p-10 text-muted">Carregando…</p>;

  const active = me.memberships.find((m) => m.organization_id === me.active_organization_id);
  const items = NAV.filter(
    (n) => me.role && n.roles.includes(me.role) && (n.modes ?? BOTH).includes(me.operation_mode),
  );

  return (
    <MeContext.Provider value={me}>
      <div className="flex min-h-full w-full flex-1 max-md:flex-col">
        <aside className="flex w-60 flex-none flex-col gap-1 bg-ink px-3.5 py-5 text-[#B8C8C3] max-md:w-full max-md:flex-row max-md:flex-wrap max-md:items-center">
          <Link href="/painel" className="mb-4 flex items-center gap-2.5 px-2 text-lg font-extrabold text-white max-md:mb-0">
            <BrandMark size={28} />
            {brand.name}
          </Link>
          <nav aria-label="Painel" className="contents">
            {items.map((item) => {
              const current = item.href === "/painel" ? pathname === "/painel" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={current ? "page" : undefined}
                  className={`rounded-lg px-3 py-2.5 text-[14.5px] font-medium hover:bg-white/10 hover:text-white ${current ? "bg-white text-ink hover:bg-white hover:text-ink" : ""}`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          {me.operation_mode === "assisted" && (me.role === "ADMIN" || me.role === "OPERATOR") && <Notifications />}
          <button
            type="button"
            onClick={() => void logout()}
            className="ml-auto min-h-11 rounded-lg px-3 text-[14.5px] font-medium text-white underline md:hidden"
          >
            Sair
          </button>
          <div className="mt-auto border-t border-white/10 px-2 pt-4 text-[13.5px] max-md:hidden">
            <b className="block font-semibold text-white">{me.user.name}</b>
            {active?.organization_name} · {me.role ? roleLabel[me.role] : ""}
            <button type="button" onClick={() => void logout()} className="mt-3 block text-white underline">
              Sair
            </button>
          </div>
        </aside>
        <div className="min-w-0 flex-1 bg-soft">{children}</div>
      </div>
    </MeContext.Provider>
  );
}
