"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";

export type Answer = "YES" | "NO" | "UNSURE";
export interface Assessment {
  id: string;
  version: number;
  multiple_jobs: Answer;
  different_establishments: Answer;
  individual_contributor: Answer;
  period: "LAST_5_YEARS" | "CUSTOM";
  period_from_year: number | null;
  period_to_year: number | null;
  has_cnis_access: Answer;
  wants_law_firm_review: boolean;
  created_at: string;
}

export const QUESTIONS: { key: keyof Assessment; label: string }[] = [
  { key: "multiple_jobs", label: "Tem mais de um vínculo?" },
  { key: "different_establishments", label: "Trabalha ou trabalhou em estabelecimentos diferentes?" },
  { key: "individual_contributor", label: "Contribui como contribuinte individual (autônomo/PJ)?" },
  { key: "has_cnis_access", label: "Tem acesso ao CNIS (Meu INSS)?" },
];

export const answerLabel: Record<Answer, string> = { YES: "Sim", NO: "Não", UNSURE: "Não sabe" };

export function periodLabel(a: Pick<Assessment, "period" | "period_from_year" | "period_to_year">) {
  return a.period === "LAST_5_YEARS" ? "Últimos 5 anos" : `${a.period_from_year} a ${a.period_to_year}`;
}

/** Respostas do questionário (somente leitura). */
export function AssessmentAnswers({ a }: { a: Assessment }) {
  return (
    <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 text-sm">
      {QUESTIONS.map((q) => (
        <div key={q.key} className="contents">
          <dt className="text-muted">{q.label}</dt>
          <dd className="font-medium">{answerLabel[a[q.key] as Answer]}</dd>
        </div>
      ))}
      <dt className="text-muted">Período a verificar</dt>
      <dd className="font-medium">{periodLabel(a)}</dd>
      <dt className="text-muted">Quer a avaliação do escritório?</dt>
      <dd className="font-medium">{a.wants_law_firm_review ? "Sim" : "Não"}</dd>
    </dl>
  );
}

export function Questionnaire({ leadId, canEdit, onSaved }: { leadId: string; canEdit: boolean; onSaved: () => void }) {
  const [current, setCurrent] = useState<Assessment | null | undefined>(undefined);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [period, setPeriod] = useState<"LAST_5_YEARS" | "CUSTOM">("LAST_5_YEARS");

  useEffect(() => {
    let alive = true;
    api<Assessment[]>(`/assessments/?lead_id=${leadId}`)
      .then((list) => alive && setCurrent(list[0] ?? null))
      .catch(() => alive && setCurrent(null));
    return () => {
      alive = false;
    };
  }, [leadId]);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body: Record<string, unknown> = { lead_id: leadId, period };
    for (const q of QUESTIONS) body[q.key] = f.get(q.key);
    body.wants_law_firm_review = f.get("wants_law_firm_review") === "yes";
    if (period === "CUSTOM") {
      body.period_from_year = Number(f.get("period_from_year"));
      body.period_to_year = Number(f.get("period_to_year"));
    }
    setError("");
    try {
      setCurrent(await api<Assessment>("/assessments/", { method: "POST", body }));
      setEditing(false);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (current === undefined) return <p className="text-sm text-muted">Carregando…</p>;

  if (!editing) {
    return (
      <div className="grid gap-3">
        {current ? (
          <>
            <AssessmentAnswers a={current} />
            <p className="text-xs text-muted">Versão {current.version}. O questionário organiza as respostas; quem avalia o direito é o escritório.</p>
          </>
        ) : (
          <p className="text-sm text-muted">Ainda não preenchido. É necessário para a pré-qualificação e o encaminhamento.</p>
        )}
        {canEdit && (
          <button
            type="button"
            onClick={() => {
              setPeriod(current?.period ?? "LAST_5_YEARS");
              setEditing(true);
            }}
            className="justify-self-start rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold"
          >
            {current ? "Corrigir respostas" : "Preencher questionário"}
          </button>
        )}
      </div>
    );
  }

  return (
    <form onSubmit={save} className="grid gap-4 text-sm">
      {QUESTIONS.map((q) => (
        <fieldset key={q.key} className="grid gap-1.5">
          <legend className="mb-1 font-semibold">{q.label}</legend>
          <div className="flex flex-wrap gap-2">
            {(["YES", "NO", "UNSURE"] as Answer[]).map((v) => (
              <label key={v} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border-[1.5px] border-[#CBD7D3] px-3 has-[:checked]:border-brand-700 has-[:checked]:bg-brand-50">
                <input type="radio" name={q.key} value={v} required defaultChecked={current?.[q.key] === v} className="accent-brand-700" />
                {answerLabel[v]}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <fieldset className="grid gap-1.5">
        <legend className="mb-1 font-semibold">Qual período quer verificar?</legend>
        <div className="flex flex-wrap gap-2">
          {(["LAST_5_YEARS", "CUSTOM"] as const).map((v) => (
            <label key={v} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border-[1.5px] border-[#CBD7D3] px-3 has-[:checked]:border-brand-700 has-[:checked]:bg-brand-50">
              <input type="radio" name="period" value={v} checked={period === v} onChange={() => setPeriod(v)} className="accent-brand-700" />
              {v === "LAST_5_YEARS" ? "Últimos 5 anos" : "Período específico"}
            </label>
          ))}
        </div>
        {period === "CUSTOM" && (
          <div className="mt-1 flex items-center gap-2">
            <label htmlFor="q-from" className="sr-only">Ano inicial</label>
            <input id="q-from" name="period_from_year" type="number" min={1970} max={2100} required defaultValue={current?.period_from_year ?? ""} placeholder="De (ano)" className="min-h-10 w-28 rounded-lg border-[1.5px] border-[#CBD7D3] px-3" />
            <span>a</span>
            <label htmlFor="q-to" className="sr-only">Ano final</label>
            <input id="q-to" name="period_to_year" type="number" min={1970} max={2100} required defaultValue={current?.period_to_year ?? ""} placeholder="Até (ano)" className="min-h-10 w-28 rounded-lg border-[1.5px] border-[#CBD7D3] px-3" />
          </div>
        )}
      </fieldset>
      <fieldset className="grid gap-1.5">
        <legend className="mb-1 font-semibold">O médico quer a avaliação do escritório?</legend>
        <div className="flex gap-2">
          {[
            ["yes", "Sim"],
            ["no", "Não"],
          ].map(([v, l]) => (
            <label key={v} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border-[1.5px] border-[#CBD7D3] px-3 has-[:checked]:border-brand-700 has-[:checked]:bg-brand-50">
              <input
                type="radio"
                name="wants_law_firm_review"
                value={v}
                required
                defaultChecked={current ? (current.wants_law_firm_review ? v === "yes" : v === "no") : false}
                className="accent-brand-700"
              />
              {l}
            </label>
          ))}
        </div>
      </fieldset>
      {error && <p role="alert" className="rounded-lg bg-[#FBEDE7] px-3 py-2 font-semibold text-[#9A3412]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className="min-h-11 rounded-full bg-brand-700 px-5 font-semibold text-white">Salvar respostas</button>
        <button type="button" onClick={() => setEditing(false)} className="min-h-11 rounded-full px-4 font-semibold text-muted">Cancelar</button>
      </div>
    </form>
  );
}
