"use client";

import { useEffect, useState } from "react";
import { ApiError, api, errorMessage } from "@/lib/api";
import { dateTime } from "./time";

interface Message {
  id: string;
  channel: "EMAIL" | "WHATSAPP";
  template_label: string;
  status: "QUEUED" | "SENT" | "DELIVERED" | "READ" | "FAILED" | "CANCELLED";
  status_label: string;
  created_at: string;
}

const TONE: Record<Message["status"], string> = {
  QUEUED: "bg-brand-50 text-brand-800",
  SENT: "bg-brand-50 text-brand-800",
  DELIVERED: "bg-[#E3F3EC] text-ok",
  READ: "bg-[#E3F3EC] text-ok",
  FAILED: "bg-[#FBEDE7] text-[#9A3412]",
  CANCELLED: "bg-soft text-muted",
};

/** Mensagens ao médico: só pelos canais que ele autorizou (o servidor bloqueia o resto). */
export function Messages({ leadId, canSend }: { leadId: string; canSend: boolean }) {
  const [list, setList] = useState<Message[] | null>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    api<Message[]>(`/communications/?lead_id=${leadId}`)
      .then((d) => alive && setList(d))
      .catch(() => alive && setList([]));
    return () => {
      alive = false;
    };
  }, [leadId, version]);

  async function sendDocumentLink(channel: "EMAIL" | "WHATSAPP") {
    setBusy(true);
    setNotice(null);
    try {
      await api("/communications/", { method: "POST", body: { lead_id: leadId, channel, template: "document_link" } });
      setNotice({ tone: "ok", text: `Link de documentos enviado por ${channel === "EMAIL" ? "e-mail" : "WhatsApp"}.` });
      setVersion((v) => v + 1);
    } catch (err) {
      const reason = err instanceof ApiError && typeof err.body.reason === "string" ? err.body.reason : errorMessage(err);
      setNotice({ tone: "error", text: `Não enviado: ${reason}` });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-3">
      {!list ? (
        <p className="text-sm text-muted">Carregando…</p>
      ) : list.length === 0 ? (
        <p className="text-sm text-muted">Nenhuma mensagem enviada.</p>
      ) : (
        <ul className="grid gap-1.5">
          {list.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-3 text-sm">
              <span>
                <b>{m.channel === "EMAIL" ? "E-mail" : "WhatsApp"}</b> · {m.template_label}
                <span className="block text-xs text-muted">{dateTime(m.created_at)}</span>
              </span>
              <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${TONE[m.status]}`}>{m.status_label}</span>
            </li>
          ))}
        </ul>
      )}
      {canSend && (
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => void sendDocumentLink("EMAIL")} className="rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold disabled:opacity-50">
            Enviar link de documentos por e-mail
          </button>
          <button type="button" disabled={busy} onClick={() => void sendDocumentLink("WHATSAPP")} className="rounded-full border-[1.5px] border-[#CBD7D3] px-4 py-2 text-sm font-semibold disabled:opacity-50">
            Por WhatsApp
          </button>
        </div>
      )}
      {notice && (
        <p role={notice.tone === "error" ? "alert" : "status"} className={`rounded-lg px-3 py-2 text-[13px] font-semibold ${notice.tone === "error" ? "bg-[#FBEDE7] text-[#9A3412]" : "bg-[#E3F3EC] text-ok"}`}>
          {notice.text}
        </p>
      )}
    </div>
  );
}
