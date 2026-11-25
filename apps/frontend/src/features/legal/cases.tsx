"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { useMe } from "@/features/panel/panel-shell";
import { AssessmentAnswers, type Assessment } from "@/features/crm/questionnaire";
import { dateTime } from "@/features/crm/time";
import { DocumentsPanel } from "@/features/documents/documents-panel";
import { Notice, PageHeader } from "./ui";

interface CaseRow {
  id: string;
  lead_id: string;
  lead_name: string;
  lead_uf: string;
  lead_stage: string;
  status: "OPEN" | "IN_REVIEW" | "AWAITING_DOCUMENTS" | "CONCLUDED";
  status_label: string;
  outcome: "" | "VIABLE" | "NOT_VIABLE";
  hired: boolean;
  opened_at: string;
}
interface Decision {
  id: string;
  kind: string;
  kind_label: string;
  lawyer_name: string | null;
  outcome: string;
  documents: string[];
  reasoning: string;
  occurred_at: string;
}
interface CaseDetail extends CaseRow {
  assessment: Assessment | null;
  decisions: Decision[];
}

const TONE: Record<CaseRow["status"], string> = {
  OPEN: "bg-[#FFF5DE] text-[#7A4D00]",
  IN_REVIEW: "bg-brand-50 text-brand-800",
  AWAITING_DOCUMENTS: "bg-[#F3E6E0] text-[#8A3414]",
  CONCLUDED: "bg-[#E3F3EC] text-ok",
};

export function Cases() {
  const [rows, setRows] = useState<CaseRow[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    api<CaseRow[]>("/legal-cases/")
      .then((d) => {
        if (!alive) return;
        setRows(d);
        setSelected((s) => s ?? d[0]?.id ?? null);
      })
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [version]);

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Casos do escritório"
        lead="Leads encaminhados com autorização do médico. A análise, os pedidos de documentos e a conclusão são decisões do advogado e ficam registrados."
      />
      {error && <Notice tone="error">{error}</Notice>}
      {!rows ? (
        <p className="text-muted">Carregando…</p>
      ) : rows.length === 0 ? (
        <p className="rounded-2xl bg-white p-6 text-muted">Nenhum caso encaminhado no momento.</p>
      ) : (
        <div className="grid items-start gap-5 lg:grid-cols-[340px_minmax(0,1fr)]">
          <ul className="grid gap-2">
            {rows.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  aria-pressed={selected === c.id}
                  onClick={() => setSelected(c.id)}
                  className="grid w-full gap-1.5 rounded-xl border-[1.5px] border-transparent bg-white p-3.5 text-left hover:border-[#B7C9D9] aria-pressed:border-brand-700"
                >
                  <span className="flex justify-between gap-2 font-semibold">
                    {c.lead_name}
                    <span className="text-xs font-medium text-muted">{c.lead_uf}</span>
                  </span>
                  <span className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`rounded-full px-2 py-0.5 font-semibold ${TONE[c.status]}`}>{c.status_label}</span>
                    <span className="text-muted">desde {dateTime(c.opened_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {selected && <CasePanel key={selected} id={selected} onChanged={() => setVersion((v) => v + 1)} />}
        </div>
      )}
    </div>
  );
}

function CasePanel({ id, onChanged }: { id: string; onChanged: () => void }) {
  const me = useMe();
  const isLawyer = me.role === "LAWYER";
  const [c, setC] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");
  const [docs, setDocs] = useState("");
  const [message, setMessage] = useState("");
  const [outcome, setOutcome] = useState<"VIABLE" | "NOT_VIABLE" | "">("");
  const [reasoning, setReasoning] = useState("");

  useEffect(() => {
    let alive = true;
    api<CaseDetail>(`/legal-cases/${id}/`)
      .then((d) => alive && setC(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [id]);

  async function act(path: string, body?: unknown) {
    setError("");
    try {
      setC(await api<CaseDetail>(`/legal-cases/${id}/${path}/`, { method: "POST", body }));
      onChanged();
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    }
  }

  async function requestDocs(e: FormEvent) {
    e.preventDefault();
    const documents = docs.split("\n").map((d) => d.trim()).filter(Boolean);
    if (await act("request-documents", { documents, message })) {
      setDocs("");
      setMessage("");
    }
  }

  async function conclude(e: FormEvent) {
    e.preventDefault();
    if (await act("conclude", { outcome, reasoning })) setReasoning("");
  }

  if (!c) return <div className="rounded-2xl bg-white p-6 text-muted">{error || "Carregando…"}</div>;
  const open = c.status !== "CONCLUDED";

  return (
    <article className="grid gap-5 rounded-2xl border border-line bg-white p-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight">{c.lead_name}</h2>
          <p className="text-sm text-muted">{c.lead_uf} · {c.status_label}{c.outcome === "VIABLE" ? " · há fundamento" : c.outcome === "NOT_VIABLE" ? " · sem viabilidade" : ""}{c.hired ? " · contratado" : ""}</p>
        </div>
        {isLawyer && c.status === "OPEN" && (
          <button type="button" onClick={() => void act("start")} className="min-h-11 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white">
            Iniciar análise
          </button>
        )}
      </header>

      {error && <Notice tone="error">{error}</Notice>}

      <section>
        <h3 className="mb-2 text-[13px] font-semibold text-muted">Questionário preliminar</h3>
        {c.assessment ? <AssessmentAnswers a={c.assessment} /> : <p className="text-sm text-muted">Não preenchido.</p>}
      </section>

      <section>
        <h3 className="mb-2 text-[13px] font-semibold text-muted">Documentos</h3>
        <DocumentsPanel leadId={c.lead_id} canRequest={false} />
      </section>

      {isLawyer && open && (
        <div className="grid gap-5 md:grid-cols-2">
          <form onSubmit={requestDocs} className="grid content-start gap-2 rounded-xl bg-soft p-4">
            <h3 className="font-bold">Pedir documentos</h3>
            <label htmlFor="cd-docs" className="text-[13px] font-semibold">Um documento por linha</label>
            <textarea id="cd-docs" required value={docs} onChange={(e) => setDocs(e.target.value)} rows={3} placeholder={"Contracheques de 2023\nDeclaração do hospital"} className="rounded-xl border-[1.5px] border-[#CBD7D3] bg-white p-3 text-sm" />
            <label htmlFor="cd-msg" className="text-[13px] font-semibold">Orientação para a equipe (opcional)</label>
            <textarea id="cd-msg" value={message} onChange={(e) => setMessage(e.target.value)} rows={2} className="rounded-xl border-[1.5px] border-[#CBD7D3] bg-white p-3 text-sm" />
            <button type="submit" className="justify-self-start min-h-10 rounded-full border-[1.5px] border-ink bg-white px-4 text-sm font-semibold">Registrar pedido</button>
          </form>

          <form onSubmit={conclude} className="grid content-start gap-2 rounded-xl bg-soft p-4">
            <h3 className="font-bold">Concluir análise</h3>
            <fieldset className="grid gap-1.5">
              <legend className="sr-only">Conclusão</legend>
              {([
                ["VIABLE", "Há fundamento para seguir"],
                ["NOT_VIABLE", "Sem viabilidade identificada"],
              ] as const).map(([v, l]) => (
                <label key={v} className="flex items-center gap-2 text-sm">
                  <input type="radio" name="outcome" value={v} required checked={outcome === v} onChange={() => setOutcome(v)} className="accent-brand-700" />
                  {l}
                </label>
              ))}
            </fieldset>
            <label htmlFor="cd-why" className="text-[13px] font-semibold">Justificativa (obrigatória)</label>
            <textarea id="cd-why" required minLength={20} value={reasoning} onChange={(e) => setReasoning(e.target.value)} rows={3} className="rounded-xl border-[1.5px] border-[#CBD7D3] bg-white p-3 text-sm" />
            <button type="submit" disabled={!outcome} className="justify-self-start min-h-10 rounded-full bg-brand-700 px-4 text-sm font-semibold text-white disabled:opacity-50">
              Registrar conclusão
            </button>
          </form>
        </div>
      )}

      {isLawyer && c.outcome === "VIABLE" && !c.hired && (
        <button type="button" onClick={() => void act("hired")} className="justify-self-start min-h-11 rounded-full bg-ok px-5 text-sm font-semibold text-white">
          Registrar contratação formalizada
        </button>
      )}

      <section>
        <h3 className="mb-2.5 text-[13px] font-semibold text-muted">Registro do caso</h3>
        <ol className="grid gap-3 border-l-2 border-line pl-4">
          {c.decisions.map((d) => (
            <li key={d.id} className="text-sm">
              <p className="font-semibold">{d.kind_label}</p>
              {d.documents.length > 0 && (
                <ul className="ml-4 mt-1 list-disc">
                  {d.documents.map((x) => <li key={x}>{x}</li>)}
                </ul>
              )}
              {d.reasoning && <p className="mt-1 whitespace-pre-line rounded-lg bg-soft px-3 py-2">{d.reasoning}</p>}
              <p className="mt-0.5 text-xs text-muted">{dateTime(d.occurred_at)}{d.lawyer_name ? ` · ${d.lawyer_name}` : ""}</p>
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}
