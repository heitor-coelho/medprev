"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiError, api, errorMessage } from "@/lib/api";
import { brand } from "@/lib/brand";
import { type Me, roleLabel } from "@/types/auth";

export function SessionPanel() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Me>("/auth/me/")
      .then(setMe)
      .catch((err: unknown) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          router.replace("/painel/login");
        } else {
          setError(errorMessage(err));
        }
      });
  }, [router]);

  async function logout() {
    await api("/auth/logout/", { method: "POST" }).catch(() => undefined);
    router.replace("/painel/login");
  }

  async function switchOrg(organizationId: string) {
    try {
      setMe(await api<Me>("/auth/organization/", { method: "POST", body: { organization_id: organizationId } }));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (error) return <Alert>{error}</Alert>;
  if (!me) return <p className="text-slate-500">Carregando...</p>;

  const active = me.memberships.find((m) => m.organization_id === me.active_organization_id);

  return (
    <div className="w-full space-y-6">
      <header className="flex items-center justify-between border-b border-slate-200 pb-4">
        <div>
          <p className="text-sm text-slate-500">{brand.name} · Painel</p>
          <h1 className="text-xl font-semibold text-slate-900">Olá, {me.user.name}</h1>
        </div>
        <Button variant="secondary" onClick={logout}>
          Sair
        </Button>
      </header>

      {active ? (
        <p className="text-slate-700">
          {active.organization_name} · <span className="font-medium">{roleLabel[active.role]}</span>
        </p>
      ) : (
        <div className="space-y-3">
          <p className="text-slate-700">Escolha a organização:</p>
          {me.memberships.length === 0 ? (
            <Alert>Você ainda não tem acesso a nenhuma organização. Fale com o administrador.</Alert>
          ) : (
            <div className="flex flex-wrap gap-2">
              {me.memberships.map((m) => (
                <Button key={m.id} variant="secondary" onClick={() => switchOrg(m.organization_id)}>
                  {m.organization_name} ({roleLabel[m.role]})
                </Button>
              ))}
            </div>
          )}
        </div>
      )}

      <Alert tone="info">
        Leads, pipeline e campanhas chegam nas próximas sprints. A sessão expira em{" "}
        {new Date(me.session_expires_at).toLocaleString("pt-BR")}.
      </Alert>
    </div>
  );
}
