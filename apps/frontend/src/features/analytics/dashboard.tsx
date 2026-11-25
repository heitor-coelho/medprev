"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { Notice, PageHeader } from "@/features/legal/ui";

interface Overview {
  visits: number;
  leads: number;
  visit_to_lead: number | null;
  forwarded: number;
  hired: number;
  spend: string;
  cost_per_lead: string | null;
  series: { day: string; visits: number; leads: number }[];
}
interface Acquisition {
  sources: { source: string; visits: number; leads: number; conversion: number | null }[];
  campaigns: { campaign_id: string; name: string; utm_campaign: string; leads: number; spend: string | null; cost_per_lead: string | null }[];
  by_uf: { uf: string; leads: number }[];
}
interface Conversion {
  funnel: { stage: string; label: string; count: number; share: number | null }[];
  median_days: { stage: string; label: string; days: number | null }[];
}

const PERIODS = [
  [7, "7 dias"],
  [30, "30 dias"],
  [90, "90 dias"],
  [365, "12 meses"],
] as const;
const BLUE = "#0F4C81";

const brl = (v: string | number | null) =>
  v === null ? "—" : Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const num = (v: number) => v.toLocaleString("pt-BR");
const shortDay = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });

export function Dashboard() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<{ o: Overview; a: Acquisition; c: Conversion } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    Promise.all([
      api<Overview>(`/analytics/overview/?days=${days}`),
      api<Acquisition>(`/analytics/acquisition/?days=${days}`),
      api<Conversion>(`/analytics/conversion/?days=${days}`),
    ])
      .then(([o, a, c]) => alive && setData({ o, a, c }))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [days]);

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Indicadores"
        lead="Números agregados da captação. Visitas são contadas sem cookie e sem identificar ninguém."
        action={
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
        }
      />
      {error && <Notice tone="error">{error}</Notice>}
      {!data ? (
        <p className="text-muted">Carregando…</p>
      ) : (
        <div className="grid gap-5">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            <Kpi label="Leads" value={num(data.o.leads)} />
            <Kpi label="Encaminhados ao escritório" value={num(data.o.forwarded)} />
            <Kpi label="Visitas ao site" value={num(data.o.visits)} />
            <Kpi label="Conversão visita → lead" value={data.o.visit_to_lead === null ? "—" : `${String(data.o.visit_to_lead).replace(".", ",")}%`} />
            <Kpi label="Custo por lead" value={brl(data.o.cost_per_lead)} hint={Number(data.o.spend) > 0 ? `${brl(data.o.spend)} investidos` : "Lance o investimento nas campanhas"} />
          </div>

          <Card title="Leads por dia">
            <DayBars series={data.o.series.map((s) => ({ day: s.day, value: s.leads }))} unit="lead" />
          </Card>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card title="Leads por campanha">
              {data.a.campaigns.length === 0 ? (
                <Empty>Nenhum lead de campanha aprovada no período.</Empty>
              ) : (
                <Table
                  head={["Campanha", "Leads", "Investido", "Custo por lead"]}
                  rows={data.a.campaigns.map((c) => [c.name, num(c.leads), brl(c.spend), brl(c.cost_per_lead)])}
                />
              )}
            </Card>
            <Card title="Leads por estado">
              {data.a.by_uf.length === 0 ? <Empty>Sem leads no período.</Empty> : <HBars rows={data.a.by_uf.map((r) => ({ label: r.uf, value: r.leads }))} />}
            </Card>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card title="Origem dos visitantes">
              {data.a.sources.length === 0 ? (
                <Empty>Sem visitas no período.</Empty>
              ) : (
                <Table
                  head={["Origem", "Visitas", "Leads", "Conversão"]}
                  rows={data.a.sources.map((s) => [s.source, num(s.visits), num(s.leads), s.conversion === null ? "—" : `${String(s.conversion).replace(".", ",")}%`])}
                />
              )}
            </Card>
            <Card title="Visitas por dia">
              <DayBars series={data.o.series.map((s) => ({ day: s.day, value: s.visits }))} unit="visita" compact />
            </Card>
          </div>

          <Card title="Funil dos leads do período">
            <HBars rows={data.c.funnel.map((f) => ({ label: f.label, value: f.count, note: f.share === null ? "" : `${String(f.share).replace(".", ",")}%` }))} wide />
          </Card>
        </div>
      )}
    </div>
  );
}

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-[32px] font-extrabold tabular-nums tracking-tight">{value}</p>
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-white p-5" aria-label={title}>
      <h2 className="mb-4 text-lg font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted">{children}</p>;
}

/** Barras por dia: uma série, uma cor, valor exato ao passar o mouse. */
function DayBars({ series, unit, compact }: { series: { day: string; value: number }[]; unit: string; compact?: boolean }) {
  const W = compact ? 560 : 1000;
  const H = 180;
  const max = Math.max(1, ...series.map((s) => s.value));
  const step = W / series.length;
  const bar = Math.max(2, step - 2);
  const ticks = [series[0], series[Math.floor(series.length / 2)], series[series.length - 1]].filter(Boolean);
  const total = series.reduce((n, s) => n + s.value, 0);
  return (
    <div>
      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H + 24}`} className={`h-[220px] w-full ${compact ? "min-w-[320px]" : "min-w-[520px]"}`} role="img" aria-label={`${total} ${unit}s no período, por dia`}>
          <line x1="0" x2={W} y1={H} y2={H} stroke="#D3DEE9" strokeWidth="1" />
          {series.map((s, i) => {
            const h = (s.value / max) * (H - 8);
            return (
              <g key={s.day}>
                <rect x={i * step} y={0} width={step} height={H} fill="transparent">
                  <title>{`${shortDay(s.day)}: ${s.value} ${unit}${s.value === 1 ? "" : "s"}`}</title>
                </rect>
                {s.value > 0 && (
                  <rect x={i * step + 1} y={H - h} width={bar} height={h} rx={Math.min(4, bar / 2)} fill={BLUE} pointerEvents="none" />
                )}
              </g>
            );
          })}
          {ticks.map((t) => {
            const i = series.indexOf(t);
            return (
              <text key={t.day} x={i * step + step / 2} y={H + 18} fontSize="14" fill="#4A5A6E" textAnchor="middle">
                {shortDay(t.day)}
              </text>
            );
          })}
          <text x="0" y="14" fontSize="13" fill="#4A5A6E">{`máx. ${max}`}</text>
        </svg>
      </div>
      <p className="mt-1 text-xs text-muted">Total no período: {total.toLocaleString("pt-BR")}. Passe o mouse para ver o dia.</p>
    </div>
  );
}

function HBars({ rows, wide }: { rows: { label: string; value: number; note?: string }[]; wide?: boolean }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid gap-2">
      {rows.map((r) => (
        <li key={r.label} className={`grid items-center gap-3 text-sm ${wide ? "grid-cols-[220px_1fr_80px]" : "grid-cols-[56px_1fr_48px]"} max-sm:grid-cols-[110px_1fr_56px]`}>
          <span className="truncate">{r.label}</span>
          <span className="h-3 rounded-full bg-soft" title={`${r.label}: ${r.value}`}>
            <span className="block h-3 rounded-full" style={{ width: `${(r.value / max) * 100}%`, background: BLUE, minWidth: r.value ? 4 : 0 }} />
          </span>
          <span className="text-right tabular-nums">
            {r.value.toLocaleString("pt-BR")}
            {r.note && <span className="ml-1 text-xs text-muted">{r.note}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left text-muted">
            {head.map((h, i) => (
              <th key={h} className={`py-2 font-semibold ${i > 0 ? "text-right" : ""}`}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={String(r[0])} className="border-b border-line last:border-0">
              {r.map((c, i) => (
                <td key={i} className={`py-2 tabular-nums ${i > 0 ? "text-right" : ""}`}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
