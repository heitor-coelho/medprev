"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { Notice, PageHeader } from "@/features/legal/ui";

interface LawFirm {
  name: string;
  whatsapp_number: string;
  notification_emails: string[];
}

const field =
  "min-h-11 w-full rounded-xl border-[1.5px] border-[#C5D2E0] bg-white px-3.5 text-base focus:border-brand-700 focus:outline-3 focus:outline-brand-700/20";

/** Para onde o médico vai (WhatsApp) e quem recebe o aviso de cada pedido (e-mail). */
export function LawFirmSettings() {
  const [data, setData] = useState<LawFirm | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api<LawFirm>("/organizations/law-firm/")
      .then(setData)
      .catch((err: unknown) => setError(errorMessage(err)));
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    const body = {
      name: String(f.get("name") ?? "").trim(),
      whatsapp_number: String(f.get("whatsapp_number") ?? "").replace(/\D/g, ""),
      notification_emails: String(f.get("emails") ?? "")
        .split(/[\s,;]+/)
        .filter(Boolean),
    };
    setSaving(true);
    setSaved(false);
    setError("");
    try {
      setData(await api<LawFirm>("/organizations/law-firm/", { method: "PUT", body }));
      setSaved(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="px-7 py-6 max-sm:px-4">
      <PageHeader
        title="Atendimento"
        lead="Quem atende os médicos. O médico é levado a este WhatsApp com o protocolo, e cada pedido chega por e-mail a estes endereços."
      />
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">Dados salvos. O próximo pedido já usa estes contatos.</Notice>}
      {!data ? (
        <p className="text-muted">Carregando…</p>
      ) : (
        <form onSubmit={onSubmit} className="grid max-w-[560px] gap-5 rounded-2xl border border-line bg-white p-6">
          {!data.whatsapp_number && (
            <Notice tone="warn">Enquanto isto estiver vazio, o formulário do site fica indisponível.</Notice>
          )}
          <label className="grid gap-1.5 text-sm font-semibold">
            Nome de quem atende
            <input name="name" required maxLength={200} defaultValue={data.name} className={field} />
          </label>
          <label className="grid gap-1.5 text-sm font-semibold">
            WhatsApp do atendimento
            <input
              name="whatsapp_number"
              required
              inputMode="numeric"
              placeholder="5584999999999"
              defaultValue={data.whatsapp_number}
              className={`${field} font-mono`}
            />
            <span className="text-xs font-normal text-muted">Com 55 e DDD, só números.</span>
          </label>
          <label className="grid gap-1.5 text-sm font-semibold">
            E-mails que recebem os pedidos
            <textarea
              name="emails"
              required
              rows={3}
              defaultValue={data.notification_emails.join("\n")}
              className={`${field} py-2.5`}
            />
            <span className="text-xs font-normal text-muted">Um por linha, até 5.</span>
          </label>
          <button
            type="submit"
            disabled={saving}
            className="min-h-11 justify-self-start rounded-full bg-brand-700 px-6 font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
          >
            {saving ? "Salvando…" : "Salvar"}
          </button>
        </form>
      )}
    </div>
  );
}
