"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/features/crm/time";

interface Doc {
  id: string;
  kind_label: string;
  status: "UPLOADED" | "CLEAN" | "INFECTED" | "REJECTED";
  status_label: string;
  channel: "LINK" | "PANEL";
  original_name: string;
  size: number;
  rejection_reason: string;
  created_at: string;
}

const TONE: Record<Doc["status"], string> = {
  UPLOADED: "bg-brand-50 text-brand-800",
  CLEAN: "bg-[#E3F3EC] text-ok",
  INFECTED: "bg-[#FBEDE7] text-[#9A3412]",
  REJECTED: "bg-[#FBEDE7] text-[#9A3412]",
};

function size(bytes: number) {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB` : `${Math.ceil(bytes / 1024)} KB`;
}

/** Documentos do lead: status da verificação, link de envio e download temporário. */
export function DocumentsPanel({ leadId, canRequest }: { leadId: string; canRequest: boolean }) {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [link, setLink] = useState<{ url: string; expires_at: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    api<Doc[]>(`/documents/?lead_id=${leadId}`)
      .then((d) => alive && setDocs(d))
      .catch((err: unknown) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [leadId, version]);

  const checking = docs?.some((d) => d.status === "UPLOADED");
  useEffect(() => {
    if (!checking) return;
    const t = setTimeout(() => setVersion((v) => v + 1), 5000);
    return () => clearTimeout(t);
  }, [checking, docs]);

  async function createLink() {
    setError("");
    try {
      const res = await api<{ path: string; expires_at: string }>("/documents/upload-links/", {
        method: "POST",
        body: { lead_id: leadId },
      });
      setLink({ url: `${window.location.origin}${res.path}`, expires_at: res.expires_at });
      setCopied(false);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function download(id: string) {
    setError("");
    try {
      const res = await api<{ url: string }>(`/documents/${id}/download/`, { method: "POST" });
      // Link vale 60 s: abre na hora, sem guardar.
      window.location.assign(res.url);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <div className="grid gap-3">
      {!docs ? (
        <p className="text-sm text-muted">Carregando…</p>
      ) : docs.length === 0 ? (
        <p className="text-sm text-muted">Nenhum documento enviado.</p>
      ) : (
        <ul className="grid gap-2">
          {docs.map((d) => (
            <li key={d.id} className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2.5 text-sm">
              <div className="min-w-0">
                <b className="block">{d.kind_label}</b>
                <span className="block truncate text-xs text-muted">
                  {d.original_name} · {size(d.size)} · {dateTime(d.created_at)} · {d.channel === "LINK" ? "pelo médico" : "pela equipe"}
                </span>
                {d.rejection_reason && <span className="block text-xs text-[#9A3412]">{d.rejection_reason}</span>}
              </div>
              {d.status === "CLEAN" ? (
                <button type="button" onClick={() => void download(d.id)} className="min-h-10 whitespace-nowrap rounded-full border-[1.5px] border-[#CBD7D3] px-3 text-xs font-semibold hover:border-ink">
                  Baixar
                </button>
              ) : (
                <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${TONE[d.status]}`}>{d.status_label}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      {canRequest && (
        <div className="grid gap-2">
          <button type="button" onClick={() => void createLink()} className="justify-self-start rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold">
            Gerar link de envio para o médico
          </button>
          {link && (
            <div className="grid gap-1.5 rounded-xl bg-soft p-3 text-[13px]">
              <span>Envie este link ao médico por um canal que ele autorizou. Vale até {dateTime(link.expires_at)}.</span>
              <div className="flex gap-2">
                <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap rounded-lg bg-white px-2 py-1.5">{link.url}</code>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(link.url).then(() => setCopied(true)).catch(() => undefined);
                  }}
                  className="rounded-lg border-[1.5px] border-[#CBD7D3] bg-white px-2.5 text-xs font-semibold"
                >
                  {copied ? "Copiado" : "Copiar"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
      {error && <p role="alert" className="rounded-lg bg-[#FBEDE7] px-3 py-2 text-[13px] font-semibold text-[#9A3412]">{error}</p>}
    </div>
  );
}
