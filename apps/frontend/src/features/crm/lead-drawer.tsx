"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { useMe } from "@/features/panel/panel-shell";
import {
  type LeadDetail,
  type Stage,
  type TeamMember,
  NEEDS_REASON,
  consentLabel,
  incomeLabel,
} from "@/types/crm";
import { Tag } from "./leads-board";
import { DocumentsPanel } from "@/features/documents/documents-panel";
import { Messages } from "./messages";
import { Questionnaire } from "./questionnaire";
import { dateTime } from "./time";

interface CaseRow {
  id: string;
  status_label: string;
}
interface CaseDecision {
  id: string;
  kind: string;
  kind_label: string;
  documents: string[];
  reasoning: string;
  occurred_at: string;
}

/** Situação no escritório e pedidos de documentos, para a equipe acompanhar. */
function CaseSummary({ leadId }: { leadId: string }) {
  const [rows, setRows] = useState<CaseRow[]>([]);
  const [requests, setRequests] = useState<CaseDecision[]>([]);

  useEffect(() => {
    let alive = true;
    api<CaseRow[]>(`/legal-cases/?lead_id=${leadId}`)
      .then(async (list) => {
        if (!alive) return;
        setRows(list);
        if (list[0]) {
          const detail = await api<{ decisions: CaseDecision[] }>(`/legal-cases/${list[0].id}/`);
          if (alive) setRequests(detail.decisions.filter((d) => d.kind === "DOCUMENTS_REQUESTED"));
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [leadId]);

  if (rows.length === 0) return null;
  return (
    <Section title="Escritório">
      <p className="text-sm">
        Caso: <b>{rows[0].status_label}</b>
      </p>
      {requests.map((r) => (
        <div key={r.id} className="mt-2 rounded-lg bg-brand-50 px-3 py-2 text-[13.5px]">
          <b>Documentos pedidos em {dateTime(r.occurred_at)}:</b>
          <ul className="ml-4 list-disc">
            {r.documents.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
          {r.reasoning && <p className="mt-1 text-muted">{r.reasoning}</p>}
        </div>
      ))}
    </Section>
  );
}

const STAFF_TARGETS: Stage[] = [
  "NEW",
  "INTERESTED",
  "AWAITING_CONTACT",
  "IN_SERVICE",
  "PREQUALIFIED",
  "AWAITING_DOCUMENTS",
  "DOCUMENTS_RECEIVED",
  "FORWARDED",
  "CLOSED",
];
const LAWYER_TARGETS: Stage[] = ["IN_LEGAL_REVIEW", "REVIEW_DONE", "HIRED", "NOT_VIABLE"];

export function LeadDrawer({
  id,
  labels,
  onClose,
  onChanged,
}: {
  id: string;
  labels: Record<Stage, string>;
  onClose: () => void;
  onChanged: () => void;
}) {
  const me = useMe();
  const isStaff = me.role === "ADMIN" || me.role === "OPERATOR";
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [team, setTeam] = useState<TeamMember[]>([]);
  const [error, setError] = useState("");
  const [target, setTarget] = useState<Stage | "">("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api<LeadDetail>(`/leads/${id}/`)
      .then((d) => alive && setLead(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [id]);

  useEffect(() => {
    if (!isStaff) return;
    api<TeamMember[]>("/leads/team/")
      .then(setTeam)
      .catch(() => undefined);
  }, [isStaff]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function run(path: string, body: unknown) {
    setBusy(true);
    setError("");
    try {
      setLead(await api<LeadDetail>(path, { method: "POST", body }));
      onChanged();
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function moveStage(e: FormEvent) {
    e.preventDefault();
    if (!target) return;
    if (await run(`/leads/${id}/stage/`, { stage: target, note: reason })) {
      setTarget("");
      setReason("");
    }
  }

  async function addNote(e: FormEvent) {
    e.preventDefault();
    if (await run(`/leads/${id}/notes/`, { body: note })) setNote("");
  }

  const targets = (me.role === "LAWYER" ? LAWYER_TARGETS : STAFF_TARGETS).filter((s) => s !== lead?.stage);
  const needsReason = target !== "" && NEEDS_REASON.includes(target);

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/30" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={lead ? `Lead ${lead.full_name}` : "Lead"}
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-[440px] max-w-full flex-col overflow-y-auto bg-white shadow-2xl"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line bg-white px-6 py-5">
          <div>
            <h2 className="text-[22px] font-extrabold tracking-tight">{lead?.full_name ?? "Carregando…"}</h2>
            {lead && <p className="mt-1 text-[13px] text-muted">{labels[lead.stage] ?? lead.stage} · pedido em {dateTime(lead.created_at)}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Fechar" className="min-h-11 min-w-11 rounded-lg text-2xl leading-none text-muted hover:bg-soft">
            ×
          </button>
        </div>

        {error && <p role="alert" className="mx-6 mt-4 rounded-xl bg-[#FBEDE7] px-4 py-3 text-sm font-semibold text-[#9A3412]">{error}</p>}

        {lead && (
          <div className="grid gap-6 px-6 py-5">
            <Section title="Contato">
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                <dt className="text-muted">E-mail</dt>
                <dd className="break-all font-medium">{lead.email}</dd>
                <dt className="text-muted">Celular</dt>
                <dd className="font-medium">{lead.phone ? formatPhone(lead.phone) : "Não informado"}</dd>
                <dt className="text-muted">Estado</dt>
                <dd className="font-medium">{lead.uf}</dd>
                <dt className="text-muted">Vínculos</dt>
                <dd className="font-medium">{incomeLabel[lead.income_sources]}</dd>
                <dt className="text-muted">Origem</dt>
                <dd className="font-medium">
                  {lead.attribution?.utm_source || lead.attribution?.referrer_host || "Acesso direto"}
                  {lead.attribution?.utm_campaign && (
                    <span className="ml-1.5">
                      <Tag tone={lead.campaign_approved ? "ok" : "no"}>
                        {lead.attribution.utm_campaign}
                        {lead.campaign_approved ? "" : " · campanha não aprovada"}
                      </Tag>
                    </span>
                  )}
                </dd>
              </dl>
            </Section>

            <Section title="Autorizações do médico">
              <ul className="grid gap-2 text-sm">
                {lead.consents.length === 0 && <li className="text-muted">Nenhuma registrada.</li>}
                {lead.consents.map((c) => (
                  <li key={`${c.purpose}/${c.channel}`} className="flex items-center justify-between gap-3">
                    <span>{consentLabel[`${c.purpose}/${c.channel}`] ?? `${c.purpose}/${c.channel}`}</span>
                    <Tag tone={c.granted ? "ok" : "no"}>{c.granted ? `Autorizado (texto v${c.text_version})` : "Revogado"}</Tag>
                  </li>
                ))}
              </ul>
              {!lead.whatsapp_authorized && (
                <p className="mt-3 rounded-lg bg-[#FBEDE7] px-3 py-2 text-[13px] text-[#8A3414]">
                  Mensagens por WhatsApp estão bloqueadas para este médico.
                </p>
              )}
            </Section>

            <Section title="Questionário preliminar">
              <Questionnaire leadId={lead.id} canEdit={isStaff} onSaved={onChanged} />
            </Section>

            <Section title="Documentos">
              <DocumentsPanel leadId={lead.id} canRequest={isStaff} />
            </Section>

            <Section title="Mensagens">
              <Messages leadId={lead.id} canSend={isStaff} />
            </Section>

            <CaseSummary leadId={lead.id} />

            {isStaff && (
              <Section title="Responsável">
                <label htmlFor="ld-owner" className="sr-only">Responsável</label>
                <select
                  id="ld-owner"
                  value={lead.owner_id ?? ""}
                  disabled={busy}
                  onChange={(e) => void run(`/leads/${id}/owner/`, { owner_id: e.target.value || null })}
                  className="min-h-11 w-full rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm"
                >
                  <option value="">Sem responsável</option>
                  {team.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                      {m.id === me.user.id ? " (você)" : ""}
                    </option>
                  ))}
                </select>
              </Section>
            )}

            {targets.length > 0 && (
              <Section title="Mover etapa">
                <form onSubmit={moveStage} className="grid gap-2.5">
                  <label htmlFor="ld-stage" className="sr-only">Nova etapa</label>
                  <select
                    id="ld-stage"
                    value={target}
                    onChange={(e) => setTarget(e.target.value as Stage | "")}
                    className="min-h-11 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm"
                  >
                    <option value="">Escolha a nova etapa</option>
                    {targets.map((s) => (
                      <option key={s} value={s}>
                        {labels[s] ?? s}
                      </option>
                    ))}
                  </select>
                  {needsReason && (
                    <>
                      <label htmlFor="ld-reason" className="text-[13px] font-semibold">Motivo (obrigatório)</label>
                      <textarea
                        id="ld-reason"
                        required
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        rows={3}
                        className="rounded-xl border-[1.5px] border-[#CBD7D3] p-3 text-sm"
                      />
                    </>
                  )}
                  {target === "FORWARDED" && (
                    <p className="text-[13px] text-muted">Só é possível encaminhar com a autorização de encaminhamento em vigor.</p>
                  )}
                  <button
                    type="submit"
                    disabled={!target || busy}
                    className="min-h-11 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white disabled:opacity-50"
                  >
                    Mover
                  </button>
                </form>
              </Section>
            )}

            <Section title="Histórico">
              <form onSubmit={addNote} className="mb-4 grid gap-2">
                <label htmlFor="ld-note" className="sr-only">Nova nota</label>
                <textarea
                  id="ld-note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  rows={2}
                  placeholder="Escreva uma nota sobre o atendimento"
                  className="rounded-xl border-[1.5px] border-[#CBD7D3] p-3 text-sm"
                />
                <button
                  type="submit"
                  disabled={!note.trim() || busy}
                  className="justify-self-start rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  Adicionar nota
                </button>
              </form>
              <ol className="grid gap-3.5 border-l-2 border-line pl-4">
                {lead.activities.map((a) => (
                  <li key={a.id} className="text-sm">
                    <p className="font-semibold">{describe(a.kind, a.kind_label, a.details, labels)}</p>
                    {a.note && <p className="mt-1 whitespace-pre-line rounded-lg bg-soft px-3 py-2 text-[13.5px]">{a.note}</p>}
                    <p className="mt-0.5 text-xs text-muted">
                      {dateTime(a.occurred_at)}
                      {a.actor_name ? ` · ${a.actor_name}` : a.kind === "CREATED" || a.kind === "RESUBMITTED" ? " · pelo site" : ""}
                    </p>
                  </li>
                ))}
              </ol>
            </Section>
          </div>
        )}
      </aside>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-2.5 text-[13px] font-semibold text-muted">{title}</h3>
      {children}
    </section>
  );
}

function describe(kind: string, label: string, details: Record<string, unknown>, labels: Record<Stage, string>): string {
  if (kind === "STAGE_CHANGED") {
    const to = details.to as Stage | undefined;
    return to ? `Movido para “${labels[to] ?? to}”` : label;
  }
  return label;
}

function formatPhone(digits: string): string {
  const d = digits.startsWith("55") ? digits.slice(2) : digits;
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return digits;
}
