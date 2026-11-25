"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { useMe } from "@/features/panel/panel-shell";
import { consentLabel } from "@/types/crm";
import { dateTime } from "@/features/crm/time";
import { PageHeader, Notice } from "./ui";

interface ConsentText {
  id: string;
  purpose: string;
  channel: string;
  version: number;
  body: string;
  status: "DRAFT" | "APPROVED" | "RETIRED";
  approved_at: string | null;
  created_at: string;
}

const PAIRS = [
  ["SERVICE_CONTACT", "EMAIL"],
  ["LAW_FIRM_SHARING", "NONE"],
  ["SERVICE_CONTACT", "WHATSAPP"],
  ["EDUCATIONAL_CONTENT", "EMAIL"],
] as const;
const REQUIRED = new Set(["SERVICE_CONTACT/EMAIL", "LAW_FIRM_SHARING/NONE"]);

export function ConsentTexts() {
  const me = useMe();
  const [texts, setTexts] = useState<ConsentText[] | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    api<ConsentText[]>("/consent-texts/")
      .then((d) => alive && setTexts(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [version]);

  const reload = () => setVersion((v) => v + 1);
  const missing = PAIRS.filter(
    ([p, c]) => REQUIRED.has(`${p}/${c}`) && !texts?.some((t) => t.purpose === p && t.channel === c && t.status === "APPROVED"),
  );

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Textos de autorização"
        lead="São os textos que o médico lê ao marcar cada caixa do formulário. Só valem depois de aprovados, e um texto aprovado nunca muda: alterar cria uma nova versão. Fica registrado quem aprovou cada versão."
      />
      {error && <Notice tone="error">{error}</Notice>}
      {texts && missing.length > 0 && (
        <Notice tone="warn">
          O formulário do site está fechado até que os textos obrigatórios sejam aprovados:{" "}
          {missing.map(([p, c]) => consentLabel[`${p}/${c}`]).join(" e ")}.
        </Notice>
      )}
      {!texts ? (
        <p className="text-muted">Carregando…</p>
      ) : (
        <div className="grid gap-5 xl:grid-cols-2">
          {PAIRS.map(([purpose, channel]) => (
            <TextGroup
              key={`${purpose}/${channel}`}
              purpose={purpose}
              channel={channel}
              texts={texts.filter((t) => t.purpose === purpose && t.channel === channel)}
              canApprove={me.role === "LAWYER" || (me.role === "ADMIN" && me.consent_admin_can_approve)}
              canCreate={me.role === "ADMIN"}
              onChanged={reload}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function TextGroup({
  purpose,
  channel,
  texts,
  canApprove,
  canCreate,
  onChanged,
}: {
  purpose: string;
  channel: string;
  texts: ConsentText[];
  canApprove: boolean;
  canCreate: boolean;
  onChanged: () => void;
}) {
  const [error, setError] = useState("");
  const [read, setRead] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState("");
  const approved = texts.find((t) => t.status === "APPROVED");
  const drafts = texts.filter((t) => t.status === "DRAFT");
  const key = `${purpose}/${channel}`;

  async function approve(id: string) {
    setError("");
    try {
      await api(`/consent-texts/${id}/approve/`, { method: "POST" });
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function create(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api("/consent-texts/", { method: "POST", body: { purpose, channel, body: draft } });
      setDraft("");
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <section className="grid content-start gap-3 rounded-2xl border border-line bg-white p-5">
      <header className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-bold">{consentLabel[key] ?? key}</h2>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${REQUIRED.has(key) ? "bg-brand-50 text-brand-800" : "bg-soft text-muted"}`}>
          {REQUIRED.has(key) ? "Obrigatória no formulário" : "Opcional"}
        </span>
      </header>

      {approved ? (
        <div className="rounded-xl border border-[#BFE3D4] bg-[#F1FAF6] p-3.5">
          <p className="mb-1.5 text-xs font-semibold text-ok">Em uso · versão {approved.version} · aprovada em {approved.approved_at ? dateTime(approved.approved_at) : ""}</p>
          <p className="text-[14.5px]">{approved.body}</p>
        </div>
      ) : (
        <p className="rounded-xl bg-soft p-3.5 text-sm text-muted">Nenhuma versão aprovada.</p>
      )}

      {drafts.map((d) => (
        <div key={d.id} className="grid gap-2.5 rounded-xl border-[1.5px] border-dashed border-[#C5D2E0] p-3.5">
          <p className="text-xs font-semibold text-muted">Rascunho · versão {d.version}</p>
          <p className="text-[14.5px]">{d.body}</p>
          {canApprove && (
            <>
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={!!read[d.id]}
                  onChange={(e) => setRead({ ...read, [d.id]: e.target.checked })}
                  className="mt-0.5 size-4 accent-brand-700"
                />
                Li o texto acima e o aprovo para uso no formulário do site.
              </label>
              <button
                type="button"
                disabled={!read[d.id]}
                onClick={() => void approve(d.id)}
                className="justify-self-start min-h-11 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white disabled:opacity-50"
              >
                Aprovar versão {d.version}
              </button>
            </>
          )}
        </div>
      ))}

      {canCreate && (
        <form onSubmit={create} className="grid gap-2">
          <label htmlFor={`new-${key}`} className="text-sm font-semibold">Propor nova versão</label>
          <textarea
            id={`new-${key}`}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={3}
            minLength={20}
            required
            className="rounded-xl border-[1.5px] border-[#CBD7D3] p-3 text-sm"
          />
          <button type="submit" className="justify-self-start rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold">
            Enviar para o advogado aprovar
          </button>
        </form>
      )}

      {texts.some((t) => t.status === "RETIRED") && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Versões anteriores</summary>
          <ul className="mt-2 grid gap-2">
            {texts
              .filter((t) => t.status === "RETIRED")
              .map((t) => (
                <li key={t.id} className="rounded-lg bg-soft p-2.5">
                  <b>v{t.version}</b> · {t.body}
                </li>
              ))}
          </ul>
        </details>
      )}
      {error && <Notice tone="error">{error}</Notice>}
    </section>
  );
}
