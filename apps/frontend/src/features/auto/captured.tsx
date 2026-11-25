"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { Notice, PageHeader } from "@/features/legal/ui";

interface Row {
  id: string;
  protocol: string;
  full_name: string;
  uf: string;
  campaign: string;
  utm_source: string;
  created_at: string;
  stage: string;
  stage_label: string;
  whatsapp: string;
}

const PERIODS = [
  [7, "7 dias"],
  [30, "30 dias"],
  [90, "90 dias"],
  [365, "12 meses"],
] as const;
const STAGES = [
  ["", "Todas as situações"],
  ["FORWARDED", "Enviado ao consultor"],
  ["HIRED", "Contratou"],
  ["CLOSED", "Não seguiu"],
  ["NEW", "Sem autorização de envio"],
] as const;
const TONE: Record<string, string> = {
  FORWARDED: "bg-brand-50 text-brand-800",
  HIRED: "bg-[#E3F3EC] text-ok",
  CLOSED: "bg-[#EEF1F4] text-muted",
  NEW: "bg-[#FFF5DE] text-[#7A4D00]",
};

const when = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

/** Médicos captados no modo automático. Exporta CSV sem nome, telefone ou e-mail. */
/** Primeira mensagem quando o médico não chegou a mandar a dele pelo site. */
function firstMessage(fullName: string, protocol: string) {
  const first = fullName.trim().split(/s+/).find((w) => !/^(dra?|dr).?$/i.test(w)) ?? "";
  return (
    `Olá, ${first}! Aqui é do TetoMed. Recebemos o seu pedido pelo site (protocolo ${protocol}) ` +
    "sobre as contribuições ao INSS acima do teto. Sou o consultor que vai acompanhar você. " +
    "Posso te fazer algumas perguntas rápidas por aqui?"
  );
}

export function Captured() {
  const [days, setDays] = useState(30);
  const [stage, setStage] = useState("");
  const [data, setData] = useState<{ total: number; results: Row[] } | null>(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const query = `days=${days}${stage ? `&stage=${stage}` : ""}`;

  useEffect(() => {
    let alive = true;
    api<{ total: number; results: Row[] }>(`/leads/captured/?${query}`)
      .then((d) => alive && setData(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [query]);

  async function exportCsv() {
    setExporting(true);
    try {
      const res = await fetch(`/api/v1/leads/captured.csv?${query}`, { credentials: "same-origin" });
      if (!res.ok) throw new Error(String(res.status));
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `captados-${new Date().toISOString().slice(0, 10)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setError("Não foi possível exportar. Tente de novo.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Captados"
        lead="Médicos que pediram contato pelo site. Cada pedido chega por e-mail; se o médico não mandou a mensagem, chame pelo botão do WhatsApp."
        action={
          <button
            type="button"
            onClick={() => void exportCsv()}
            disabled={exporting}
            className="min-h-10 rounded-xl border-[1.5px] border-ink px-4 text-sm font-semibold hover:bg-ink hover:text-white disabled:opacity-60"
          >
            {exporting ? "Exportando…" : "Exportar CSV"}
          </button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div role="group" aria-label="Período" className="flex gap-1">
          {PERIODS.map(([d, label]) => (
            <button
              key={d}
              type="button"
              aria-pressed={days === d}
              onClick={() => setDays(d)}
              className="min-h-10 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm font-medium aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
            >
              {label}
            </button>
          ))}
        </div>
        <label className="sr-only" htmlFor="cap-stage">
          Situação
        </label>
        <select
          id="cap-stage"
          value={stage}
          onChange={(e) => setStage(e.target.value)}
          className="min-h-10 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm"
        >
          {STAGES.map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <p className="mb-4 text-xs text-muted">O CSV sai sem nome, telefone e e-mail, e cada exportação fica registrada na auditoria.</p>
      {error && <Notice tone="error">{error}</Notice>}
      {!data ? (
        <p className="text-muted">Carregando…</p>
      ) : data.results.length === 0 ? (
        <p className="rounded-2xl border border-line bg-white p-6 text-muted">Nenhum médico captado no período.</p>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-line bg-white">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                {["Protocolo", "Nome", "UF", "Campanha / origem", "Data", "Situação", ""].map((h) => (
                  <th key={h} className="px-4 py-3 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.results.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-3 font-mono font-semibold">{r.protocol || "—"}</td>
                  <td className="px-4 py-3">{r.full_name}</td>
                  <td className="px-4 py-3">{r.uf}</td>
                  <td className="px-4 py-3">{r.campaign || r.utm_source || "Direto"}</td>
                  <td className="px-4 py-3 tabular-nums">{when(r.created_at)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${TONE[r.stage] ?? "bg-soft"}`}>{r.stage_label}</span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    {r.whatsapp && (
                      <a
                        href={`https://wa.me/${r.whatsapp}?text=${encodeURIComponent(firstMessage(r.full_name, r.protocol))}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-9 items-center whitespace-nowrap rounded-full bg-[#1F8F4E] px-3.5 text-xs font-semibold text-white hover:bg-[#187A42]"
                      >
                        Chamar no WhatsApp
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.total > data.results.length && (
            <p className="px-4 py-3 text-xs text-muted">
              Mostrando {data.results.length} de {data.total}. Use o CSV para ver todos.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
