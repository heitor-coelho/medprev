"use client";

import { useEffect, useMemo, useState, type DragEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { type BoardColumn, type LeadCard, type Stage, NEEDS_REASON, incomeLabel } from "@/types/crm";
import { useMe } from "@/features/panel/panel-shell";
import { LeadDrawer } from "./lead-drawer";
import { timeAgo } from "./time";

type OwnerFilter = "" | "me" | "none";

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");

function boardQuery(q: string, owner: OwnerFilter, uf: string): string {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (owner) params.set("owner", owner);
  if (uf) params.set("uf", uf);
  const s = params.toString();
  return `/leads/board/${s ? `?${s}` : ""}`;
}

export function LeadsBoard() {
  const me = useMe();
  const isStaff = me.role === "ADMIN" || me.role === "OPERATOR";
  const [columns, setColumns] = useState<BoardColumn[] | null>(null);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [owner, setOwner] = useState<OwnerFilter>("");
  const [uf, setUf] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [toast, setToast] = useState("");
  const [dragging, setDragging] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  // Busca com pequena espera para não chamar a API a cada tecla.
  useEffect(() => {
    const t = setTimeout(() => setSearch(q), 300);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    let alive = true;
    api<BoardColumn[]>(boardQuery(search, owner, uf))
      .then((data) => alive && setColumns(data))
      .catch((err: unknown) => alive && setToast(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [search, owner, uf, version]);

  const labels = useMemo(
    () => Object.fromEntries((columns ?? []).map((c) => [c.stage, c.stage_label])) as Record<Stage, string>,
    [columns],
  );
  const total = columns?.reduce((n, c) => n + c.count, 0) ?? 0;

  function refresh() {
    setVersion((v) => v + 1);
  }

  async function drop(stage: Stage, event: DragEvent<HTMLElement>) {
    event.preventDefault();
    const id = event.dataTransfer.getData("text/plain");
    setDragging(null);
    const card = columns?.flatMap((c) => c.leads).find((l) => l.id === id);
    if (!card || card.stage === stage) return;
    if (NEEDS_REASON.includes(stage)) {
      setSelected(id);
      setToast(`Para mover para “${labels[stage]}”, registre o motivo na ficha do lead.`);
      return;
    }
    try {
      await api(`/leads/${id}/stage/`, { method: "POST", body: { stage } });
      setToast("");
      refresh();
    } catch (err) {
      setToast(errorMessage(err));
    }
  }

  return (
    <div className="flex h-full min-h-[calc(100vh-0px)] flex-col">
      <header className="flex flex-wrap items-end justify-between gap-4 px-7 pb-4 pt-6 max-sm:px-4">
        <div>
          <h1 className="text-[30px] font-extrabold leading-none tracking-tight">Leads</h1>
          <p className="mt-1.5 text-sm text-muted">
            {me.role === "LAWYER"
              ? "Casos encaminhados ao escritório com autorização do médico."
              : "Médicos que pediram informações pelo site. Lead só entra pelo formulário do próprio médico."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="lb-q" className="sr-only">Buscar lead</label>
          <input
            id="lb-q"
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Nome ou e-mail completo"
            className="min-h-11 w-60 max-w-full rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-[14.5px]"
          />
          {isStaff && (
            <div role="group" aria-label="Responsável" className="flex gap-1">
              {([
                ["", "Todos"],
                ["me", "Meus"],
                ["none", "Sem responsável"],
              ] as [OwnerFilter, string][]).map(([value, label]) => (
                <button
                  key={value || "all"}
                  type="button"
                  aria-pressed={owner === value}
                  onClick={() => setOwner(value)}
                  className="min-h-11 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm font-medium aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white"
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          <label htmlFor="lb-uf" className="sr-only">Estado</label>
          <select
            id="lb-uf"
            value={uf}
            onChange={(e) => setUf(e.target.value)}
            className="min-h-11 rounded-xl border-[1.5px] border-[#CBD7D3] bg-white px-3 text-sm"
          >
            <option value="">Todos os estados</option>
            {UFS.map((u) => (
              <option key={u}>{u}</option>
            ))}
          </select>
        </div>
      </header>

      {toast && (
        <div role="alert" className="mx-7 mb-3 flex items-start justify-between gap-3 rounded-xl bg-[#FBEDE7] px-4 py-3 text-sm font-semibold text-[#9A3412] max-sm:mx-4">
          {toast}
          <button type="button" onClick={() => setToast("")} aria-label="Fechar aviso" className="font-bold">
            ×
          </button>
        </div>
      )}

      {!columns ? (
        <p className="px-7 text-muted">Carregando…</p>
      ) : (
        <>
          <p className="px-7 pb-2 text-[13px] text-muted max-sm:px-4" aria-live="polite">
            {total} {total === 1 ? "lead" : "leads"}
            {isStaff ? " · arraste um card para mudar a etapa" : ""}
          </p>
          <div className="flex-1 overflow-x-auto px-7 pb-6 max-sm:px-4" tabIndex={0} aria-label="Etapas do atendimento">
            <div className="grid auto-cols-[264px] grid-flow-col gap-3">
              {columns.map((col) => (
                <section
                  key={col.stage}
                  aria-label={col.stage_label}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => void drop(col.stage, e)}
                  className={`flex min-h-[520px] flex-col gap-2 rounded-2xl p-2.5 ${dragging ? "bg-[#E2EAF2]" : "bg-[#E9EEF3]"}`}
                >
                  <h2 className="mx-1.5 mb-1 mt-1 flex justify-between text-[13.5px] font-semibold">
                    {col.stage_label}
                    <span className="font-medium tabular-nums text-muted">{col.count}</span>
                  </h2>
                  {col.leads.map((lead) => (
                    <Card
                      key={lead.id}
                      lead={lead}
                      selected={selected === lead.id}
                      draggable={isStaff}
                      onOpen={() => setSelected(lead.id)}
                      onDragStart={() => setDragging(lead.id)}
                      onDragEnd={() => setDragging(null)}
                    />
                  ))}
                  {col.count > col.leads.length && (
                    <p className="px-2 text-xs text-muted">
                      Mostrando {col.leads.length} de {col.count}. Use a busca ou os filtros.
                    </p>
                  )}
                </section>
              ))}
            </div>
          </div>
        </>
      )}

      {selected && (
        <LeadDrawer
          id={selected}
          labels={labels}
          onClose={() => setSelected(null)}
          onChanged={refresh}
        />
      )}
    </div>
  );
}

function Card({
  lead,
  selected,
  draggable,
  onOpen,
  onDragStart,
  onDragEnd,
}: {
  lead: LeadCard;
  selected: boolean;
  draggable: boolean;
  onOpen: () => void;
  onDragStart: () => void;
  onDragEnd: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onOpen}
      draggable={draggable}
      onDragStart={(e) => {
        e.dataTransfer.setData("text/plain", lead.id);
        e.dataTransfer.effectAllowed = "move";
        onDragStart();
      }}
      onDragEnd={onDragEnd}
      aria-pressed={selected}
      className="grid w-full gap-2 rounded-xl border-[1.5px] border-transparent bg-white p-3 text-left hover:border-[#B7C9D9] aria-pressed:border-brand-700 aria-pressed:shadow-[0_0_0_3px_rgba(15,76,129,.14)]"
    >
      <span className="flex justify-between gap-2 text-[14.5px] font-semibold">
        {lead.full_name}
        <span className="whitespace-nowrap text-xs font-medium tabular-nums text-muted">{timeAgo(lead.last_submitted_at)}</span>
      </span>
      <span className="flex flex-wrap gap-1.5">
        <Tag>{lead.uf}</Tag>
        <Tag>{incomeLabel[lead.income_sources]}</Tag>
        {lead.whatsapp_authorized ? <Tag tone="ok">WhatsApp autorizado</Tag> : <Tag tone="no">Sem WhatsApp</Tag>}
        {lead.submissions > 1 && <Tag>{lead.submissions} envios</Tag>}
      </span>
      <span className="flex justify-between gap-2 text-xs text-muted">
        <span>{lead.utm_source || "Acesso direto"}</span>
        <span>{lead.owner_name ?? "Sem responsável"}</span>
      </span>
    </button>
  );
}

export function Tag({ tone, children }: { tone?: "ok" | "no" | "info"; children: React.ReactNode }) {
  const styles = {
    ok: "bg-[#DDEFE9] text-[#0A5A4E]",
    no: "bg-[#F3E6E0] text-[#8A3414]",
    info: "bg-brand-50 text-brand-800",
    base: "bg-[#EEF2F6] text-[#33455A]",
  };
  return <span className={`rounded-md px-1.5 py-1 text-xs leading-none ${styles[tone ?? "base"]}`}>{children}</span>;
}
