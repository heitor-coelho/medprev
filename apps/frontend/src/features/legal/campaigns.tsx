"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { useMe } from "@/features/panel/panel-shell";
import { dateTime } from "@/features/crm/time";
import { Notice, PageHeader } from "./ui";

type Status = "DRAFT" | "PENDING_REVIEW" | "APPROVED" | "REJECTED" | "ARCHIVED";
interface Campaign {
  id: string;
  name: string;
  channel: string;
  utm_source: string;
  utm_medium: string;
  utm_campaign: string;
  landing_path: string;
  content: string;
  status: Status;
  review_notes: string;
  reviewed_at: string | null;
  submitted_at: string | null;
}

const STATUS: Record<Status, { label: string; tone: string }> = {
  DRAFT: { label: "Rascunho", tone: "bg-soft text-muted" },
  PENDING_REVIEW: { label: "Aguardando advogado", tone: "bg-[#FFF5DE] text-[#7A4D00]" },
  APPROVED: { label: "Aprovada", tone: "bg-[#E3F3EC] text-ok" },
  REJECTED: { label: "Recusada", tone: "bg-[#FBEDE7] text-[#9A3412]" },
  ARCHIVED: { label: "Arquivada", tone: "bg-soft text-muted" },
};
const CHANNELS: [string, string][] = [
  ["INSTAGRAM", "Instagram"],
  ["FACEBOOK", "Facebook"],
  ["GOOGLE", "Google"],
  ["LINKEDIN", "LinkedIn"],
  ["YOUTUBE", "YouTube"],
  ["EMAIL", "E-mail para quem autorizou"],
  ["EVENT", "Evento ou material impresso"],
  ["OTHER", "Outro"],
];
const FILTERS: [Status | "", string][] = [
  ["", "Todas"],
  ["PENDING_REVIEW", "Aguardando advogado"],
  ["APPROVED", "Aprovadas"],
  ["DRAFT", "Rascunhos"],
  ["REJECTED", "Recusadas"],
];

const input = "min-h-11 w-full rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm";

export function Campaigns() {
  const me = useMe();
  const isStaff = me.role === "ADMIN" || me.role === "OPERATOR";
  const isLawyer = me.role === "LAWYER";
  const [list, setList] = useState<Campaign[] | null>(null);
  const [filter, setFilter] = useState<Status | "">(isLawyer ? "PENDING_REVIEW" : "");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    api<Campaign[]>(`/campaigns/${filter ? `?status=${filter}` : ""}`)
      .then((d) => alive && setList(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [filter, version]);

  const reload = () => setVersion((v) => v + 1);

  async function act(path: string, body?: unknown, method = "POST") {
    setError("");
    try {
      await api(path, { method, body });
      reload();
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    }
  }

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    if (await act("/campaigns/", f)) setCreating(false);
  }

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Campanhas"
        lead="Toda campanha passa pela revisão de um advogado antes de ser publicada. Se o conteúdo mudar depois da aprovação, ela volta para rascunho."
        action={
          isStaff && (
            <button type="button" onClick={() => setCreating((c) => !c)} className="min-h-11 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white">
              {creating ? "Fechar" : "Nova campanha"}
            </button>
          )
        }
      />
      {error && <Notice tone="error">{error}</Notice>}

      {creating && (
        <form onSubmit={create} className="mb-6 grid gap-3 rounded-2xl border border-line bg-white p-5 md:grid-cols-2">
          <Field id="c-name" label="Nome interno"><input id="c-name" name="name" required maxLength={120} className={input} /></Field>
          <Field id="c-channel" label="Canal">
            <select id="c-channel" name="channel" required className={input}>
              {CHANNELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field id="c-src" label="utm_source"><input id="c-src" name="utm_source" required pattern="[a-z0-9_-]+" placeholder="instagram" className={input} /></Field>
          <Field id="c-med" label="utm_medium"><input id="c-med" name="utm_medium" required pattern="[a-z0-9_-]+" placeholder="carrossel" className={input} /></Field>
          <Field id="c-camp" label="utm_campaign"><input id="c-camp" name="utm_campaign" required pattern="[a-z0-9_-]+" placeholder="cnis-nov-2026" className={input} /></Field>
          <Field id="c-path" label="Página de destino"><input id="c-path" name="landing_path" defaultValue="/" required className={input} /></Field>
          <div className="md:col-span-2">
            <Field id="c-content" label="Texto e descrição do criativo (o que o advogado vai revisar)">
              <textarea id="c-content" name="content" required rows={4} className="w-full rounded-xl border-[1.5px] border-[#CBD7D3] p-3 text-sm" />
            </Field>
          </div>
          <button type="submit" className="justify-self-start min-h-11 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white">Salvar rascunho</button>
        </form>
      )}

      <div role="group" aria-label="Filtrar" className="mb-4 flex flex-wrap gap-1.5">
        {FILTERS.map(([v, l]) => (
          <button
            key={v || "all"}
            type="button"
            aria-pressed={filter === v}
            onClick={() => setFilter(v)}
            className="min-h-10 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm font-medium aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
          >
            {l}
          </button>
        ))}
      </div>

      {!list ? (
        <p className="text-muted">Carregando…</p>
      ) : list.length === 0 ? (
        <p className="rounded-2xl bg-white p-6 text-muted">Nenhuma campanha neste filtro.</p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {list.map((c) => (
            <CampaignCard key={c.id} c={c} isStaff={isStaff} isLawyer={isLawyer} act={act} />
          ))}
        </div>
      )}
    </div>
  );
}

function CampaignCard({
  c,
  isStaff,
  isLawyer,
  act,
}: {
  c: Campaign;
  isStaff: boolean;
  isLawyer: boolean;
  act: (path: string, body?: unknown, method?: string) => Promise<boolean>;
}) {
  const [notes, setNotes] = useState("");
  const [copied, setCopied] = useState(false);
  const link = `${typeof window === "undefined" ? "" : window.location.origin}${c.landing_path}?utm_source=${c.utm_source}&utm_medium=${c.utm_medium}&utm_campaign=${c.utm_campaign}`;

  return (
    <article className="grid content-start gap-3 rounded-2xl border border-line bg-white p-5">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">{c.name}</h2>
          <p className="text-[13px] text-muted">{CHANNELS.find(([v]) => v === c.channel)?.[1]} · {c.utm_source}/{c.utm_medium}/{c.utm_campaign}</p>
        </div>
        <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${STATUS[c.status].tone}`}>{STATUS[c.status].label}</span>
      </header>
      <p className="whitespace-pre-line rounded-xl bg-soft p-3.5 text-[14.5px]">{c.content}</p>

      {c.review_notes && (
        <p className="text-sm"><b>Parecer do advogado{c.reviewed_at ? ` (${dateTime(c.reviewed_at)})` : ""}:</b> {c.review_notes}</p>
      )}

      {c.status === "APPROVED" && (
        <div className="grid gap-1.5 text-sm">
          <span className="font-semibold">Link para usar na campanha</span>
          <div className="flex gap-2">
            <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap rounded-lg bg-soft px-3 py-2 text-xs">{link}</code>
            <button
              type="button"
              onClick={() => {
                navigator.clipboard.writeText(link).then(() => setCopied(true)).catch(() => undefined);
              }}
              className="rounded-lg border-[1.5px] border-[#CBD7D3] px-3 text-xs font-semibold"
            >
              {copied ? "Copiado" : "Copiar"}
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {isStaff && (c.status === "DRAFT" || c.status === "REJECTED") && (
          <button type="button" onClick={() => void act(`/campaigns/${c.id}/submit/`)} className="min-h-10 rounded-full bg-brand-700 px-4 text-sm font-semibold text-white">
            Enviar para o advogado
          </button>
        )}
        {isStaff && c.status !== "ARCHIVED" && (
          <button type="button" onClick={() => void act(`/campaigns/${c.id}/archive/`)} className="min-h-10 rounded-full border-[1.5px] border-[#CBD7D3] px-4 text-sm font-semibold">
            Arquivar
          </button>
        )}
      </div>

      {isLawyer && c.status === "PENDING_REVIEW" && (
        <div className="grid gap-2 border-t border-line pt-3">
          <label htmlFor={`n-${c.id}`} className="text-sm font-semibold">Parecer (obrigatório para recusar)</label>
          <textarea id={`n-${c.id}`} value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className="rounded-xl border-[1.5px] border-[#CBD7D3] p-3 text-sm" />
          <div className="flex gap-2">
            <button type="button" onClick={() => void act(`/campaigns/${c.id}/approve/`, { decision: "approve", notes }, "PATCH")} className="min-h-10 rounded-full bg-ok px-4 text-sm font-semibold text-white">
              Aprovar
            </button>
            <button type="button" disabled={!notes.trim()} onClick={() => void act(`/campaigns/${c.id}/approve/`, { decision: "reject", notes }, "PATCH")} className="min-h-10 rounded-full bg-[#B23B12] px-4 text-sm font-semibold text-white disabled:opacity-50">
              Recusar
            </button>
          </div>
        </div>
      )}
    </article>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-[13.5px] font-semibold">{label}</label>
      {children}
    </div>
  );
}
