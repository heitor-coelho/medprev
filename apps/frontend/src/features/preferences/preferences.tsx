"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

type State = {
  purpose: string;
  channel: string;
  granted: boolean;
  text_version: number;
  since: string;
};

const LABELS: Record<string, string> = {
  "SERVICE_CONTACT/EMAIL": "Contato sobre a sua solicitação por e-mail",
  "SERVICE_CONTACT/WHATSAPP": "Mensagens pelo WhatsApp sobre a sua solicitação",
  "SERVICE_CONTACT/PHONE": "Ligações sobre a sua solicitação",
  "LAW_FIRM_SHARING/NONE": "Envio dos seus dados ao consultor e aos advogados parceiros",
  "EDUCATIONAL_CONTENT/EMAIL": "Conteúdos educativos por e-mail",
};

// O token vem depois do "#": nunca é enviado ao servidor do site nem aparece em logs.
function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readToken = () => window.location.hash.slice(1);
const serverToken = () => null;

export function Preferences() {
  const token = useSyncExternalStore(subscribe, readToken, serverToken);
  const [items, setItems] = useState<State[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!token) return;
    fetch(`/api/v1/consents/preferences/${encodeURIComponent(token)}/`)
      .then(async (res) => {
        if (!res.ok) throw new Error();
        setItems((await res.json()) as State[]);
      })
      .catch(() => setError("Este link é inválido ou expirou. Peça um novo à nossa equipe."));
  }, [token]);

  async function revoke(item: State) {
    const key = `${item.purpose}/${item.channel}`;
    setBusy(key);
    setError("");
    try {
      const res = await fetch(`/api/v1/consents/preferences/${encodeURIComponent(token ?? "")}/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ purpose: item.purpose, channel: item.channel }),
      });
      if (!res.ok) throw new Error();
      setItems((await res.json()) as State[]);
    } catch {
      setError("Não foi possível cancelar agora. Tente de novo em instantes.");
    } finally {
      setBusy("");
    }
  }

  if (token === "") {
    return (
      <p role="alert" className="mt-8 rounded-xl bg-[#FBEDE7] px-4 py-3 font-semibold text-[#9A3412]">
        Abra esta página pelo link que enviamos por e-mail.
      </p>
    );
  }
  if (error) {
    return <p role="alert" className="mt-8 rounded-xl bg-[#FBEDE7] px-4 py-3 font-semibold text-[#9A3412]">{error}</p>;
  }
  if (!items) return <p className="mt-8 text-muted">Carregando…</p>;

  return (
    <ul className="mt-8 divide-y divide-line border-y border-line">
      {items.map((item) => {
        const key = `${item.purpose}/${item.channel}`;
        return (
          <li key={key} className="flex flex-wrap items-center justify-between gap-4 py-5">
            <div>
              <b className="block">{LABELS[key] ?? key}</b>
              <span className="text-sm text-muted">
                {item.granted ? "Autorizado" : "Cancelado"} em{" "}
                {new Date(item.since).toLocaleDateString("pt-BR")} · texto versão {item.text_version}
              </span>
            </div>
            {item.granted ? (
              <button
                type="button"
                onClick={() => void revoke(item)}
                disabled={busy === key}
                className="min-h-11 rounded-full border-[1.5px] border-[#C5D2E0] px-5 font-semibold text-ink hover:border-ink disabled:opacity-60"
              >
                {busy === key ? "Cancelando…" : "Cancelar autorização"}
              </button>
            ) : (
              <span className="rounded-full bg-soft px-4 py-2 text-sm font-semibold text-muted">Cancelada</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
