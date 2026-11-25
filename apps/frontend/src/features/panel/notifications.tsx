"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { timeAgo } from "@/features/crm/time";

interface Item {
  id: string;
  kind_label: string;
  created_at: string;
  read: boolean;
}

/** Sino de avisos da equipe: atualiza a cada 60 s; abrir marca tudo como lido. */
export function Notifications() {
  const [data, setData] = useState<{ unread: number; items: Item[] } | null>(null);
  const [open, setOpen] = useState(false);
  const [tick, setTick] = useState(0);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    api<{ unread: number; items: Item[] }>("/notifications/")
      .then((d) => alive && setData(d))
      .catch(() => undefined);
    const t = setTimeout(() => setTick((v) => v + 1), 60_000);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [tick]);

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (next && data && data.unread > 0) {
      await api("/notifications/read-all/", { method: "POST" }).catch(() => undefined);
      setData({ unread: 0, items: data.items });
    }
  }

  return (
    <div className="relative" ref={panel}>
      <button
        type="button"
        onClick={() => void toggle()}
        aria-expanded={open}
        aria-label={`Avisos${data?.unread ? `, ${data.unread} novos` : ""}`}
        className="relative flex min-h-11 w-full items-center gap-2.5 rounded-lg px-3 text-[14.5px] font-medium hover:bg-white/10 hover:text-white"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        Avisos
        {!!data?.unread && (
          <span className="ml-auto rounded-full bg-[#F2A541] px-2 py-0.5 text-xs font-bold text-ink">{data.unread}</span>
        )}
      </button>
      {open && (
        <div className="absolute left-0 top-12 z-50 w-80 max-w-[85vw] rounded-xl border border-line bg-white p-2 text-ink shadow-2xl">
          {!data || data.items.length === 0 ? (
            <p className="p-3 text-sm text-muted">Nenhum aviso.</p>
          ) : (
            <ul className="grid">
              {data.items.map((n) => (
                <li key={n.id} className="flex justify-between gap-3 rounded-lg px-3 py-2.5 text-sm hover:bg-soft">
                  <span className={n.read ? "" : "font-semibold"}>{n.kind_label}</span>
                  <span className="whitespace-nowrap text-xs text-muted">{timeAgo(n.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
