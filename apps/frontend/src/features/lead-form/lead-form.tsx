"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Script from "next/script";
import { captureAttribution, type Attribution } from "./attribution";

// Cloudflare Turnstile (produção). Sem a chave, o widget não aparece e o backend não exige.
const TURNSTILE_SITE_KEY = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";
declare global {
  interface Window {
    turnstile?: { reset: () => void };
  }
}

type ConsentText = { id: string; version: number; body: string };
type FormDefinition = {
  available: boolean;
  form_token: string | null;
  required_texts: ConsentText[];
  whatsapp: ConsentText | null;
  educational: ConsentText | null;
  mode: "auto" | "assisted";
  preview?: boolean;
};
type Received = { status: string; protocol: string | null; whatsapp_url: string | null };

const UFS =
  "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");
const INCOME = [
  { value: "1", label: "1" },
  { value: "2", label: "2" },
  { value: "3+", label: "3 ou mais" },
  { value: "?", label: "Não sei" },
];

type Status = "loading" | "unavailable" | "ready" | "sending" | "sent";

async function fetchForm(): Promise<FormDefinition | null> {
  try {
    const res = await fetch("/api/v1/leads/form/", { cache: "no-store" });
    return (await res.json()) as FormDefinition;
  } catch {
    return null;
  }
}

const field =
  "min-h-[50px] w-full rounded-xl border-[1.5px] border-[#C5D2E0] bg-white px-3.5 text-base text-ink focus:border-brand-700 focus:outline-3 focus:outline-brand-700/20";

export function LeadForm() {
  const [form, setForm] = useState<FormDefinition | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [error, setError] = useState("");
  const [received, setReceived] = useState<Received | null>(null);
  const attribution = useRef<Attribution>({});
  // Mesma chave enquanto o médico reenvia o mesmo conteúdo (clique duplo, rede instável).
  const idempotency = useRef<{ key: string; body: string } | null>(null);

  function apply(data: FormDefinition | null) {
    setForm(data);
    setStatus(data?.available ? "ready" : "unavailable");
  }

  function load() {
    setStatus("loading");
    void fetchForm().then(apply);
  }

  useEffect(() => {
    attribution.current = captureAttribution();
    // O estado só muda quando a resposta chega (callback assíncrono).
    void fetchForm().then(apply);
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form?.form_token) return;
    const data = new FormData(event.currentTarget);
    const whatsapp = data.get("whatsapp") === "on";
    const educational = data.get("educational") === "on";
    const shown = [
      ...form.required_texts.map((t) => t.id),
      ...(form.whatsapp ? [form.whatsapp.id] : []),
      ...(form.educational ? [form.educational.id] : []),
    ];
    const payload = {
      full_name: String(data.get("full_name") ?? ""),
      email: String(data.get("email") ?? ""),
      phone: String(data.get("phone") ?? ""),
      uf: String(data.get("uf") ?? ""),
      income_sources: String(data.get("income_sources") ?? "?"),
      accept_required: data.get("accept_required") === "on",
      whatsapp,
      educational,
      shown_text_ids: shown,
      attribution: attribution.current,
      form_token: form.form_token,
      website: String(data.get("website") ?? ""),
      turnstile_token: String(data.get("cf-turnstile-response") ?? ""),
    };
    if (form.mode === "auto" && !payload.phone.trim()) {
      setError("Informe o seu WhatsApp.");
      return;
    }
    if (educational && !payload.email.trim()) {
      setError("Informe o e-mail para receber os conteúdos educativos.");
      return;
    }
    if (whatsapp && !payload.phone.trim()) {
      setError("Informe o celular para receber mensagens pelo WhatsApp.");
      return;
    }
    const body = JSON.stringify(payload);
    if (idempotency.current?.body !== body) {
      idempotency.current = { key: crypto.randomUUID(), body };
    }
    setStatus("sending");
    setError("");
    try {
      const res = await fetch("/api/v1/leads/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "Idempotency-Key": idempotency.current.key,
        },
        body,
      });
      if (res.ok) {
        setReceived((await res.json().catch(() => null)) as Received | null);
        setStatus("sent");
        return;
      }
      const detail = ((await res.json().catch(() => ({}))) as { detail?: unknown }).detail;
      window.turnstile?.reset(); // o token só vale uma vez
      setStatus("ready");
      if (res.status === 409) {
        setError(typeof detail === "string" ? detail : "Os textos mudaram. Confira e envie de novo.");
        load();
      } else if (res.status === 429) {
        setError("Muitos envios em pouco tempo. Aguarde alguns minutos e tente de novo.");
      } else {
        setError(
          typeof detail === "string" ? detail : "Confira os campos destacados e envie de novo.",
        );
      }
    } catch {
      setStatus("ready");
      setError("Sem conexão. Confira a internet e envie de novo.");
    }
  }

  const card = "grid gap-[18px] rounded-[22px] bg-white p-6 text-ink sm:p-[34px]";

  if (status === "sent" && received?.protocol && received.whatsapp_url) {
    return <GoToWhatsApp protocol={received.protocol} url={received.whatsapp_url} className={card} />;
  }

  if (status === "sent") {
    return (
      <div className={card} role="status">
        <span className="flex size-[52px] items-center justify-center rounded-full bg-[#E3F3EC] text-ok">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M5 12l5 5 9-10" />
          </svg>
        </span>
        <h3 className="text-2xl font-bold">Solicitação enviada</h3>
        <p className="text-muted">
          Vamos falar com você pelo canal que você autorizou. Enquanto isso, já pode baixar o seu
          CNIS seguindo os 5 passos acima.
        </p>
      </div>
    );
  }

  if (status === "loading") {
    return <div className={`${card} min-h-[420px] place-content-center text-center text-muted`}>Carregando formulário…</div>;
  }

  if (status === "unavailable" || !form) {
    return (
      <div className={card}>
        <h3 className="text-xl font-bold">Formulário temporariamente indisponível</h3>
        <p className="text-muted">
          Estamos atualizando os termos de autorização. Volte em alguns minutos.
        </p>
        <button type="button" onClick={load} className="justify-self-start font-semibold text-brand-700 underline">
          Tentar de novo
        </button>
      </div>
    );
  }

  const auto = form.mode === "auto";

  return (
    <form onSubmit={onSubmit} className={card} noValidate={false}>
      {form.preview && (
        <p className="rounded-xl bg-[#FFF5DE] px-4 py-3 text-[13.5px] font-semibold text-[#7A4D00]">
          Prévia de desenvolvimento: textos de autorização em rascunho, ainda não aprovados pelo advogado.
        </p>
      )}
      <Field id="lf-nome" label="Nome completo">
        <input id="lf-nome" name="full_name" type="text" autoComplete="name" required minLength={3} maxLength={150} className={field} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="lf-cel" label={auto ? "WhatsApp" : "Celular"}>
          <input id="lf-cel" name="phone" type="tel" autoComplete="tel" inputMode="tel" placeholder="(00) 00000-0000" required={auto} className={field} />
        </Field>
        <Field id="lf-email" label={auto ? "E-mail (opcional)" : "E-mail"}>
          <input id="lf-email" name="email" type="email" autoComplete="email" required={!auto} className={field} />
        </Field>
      </div>
      <div className={auto ? "grid gap-4" : "grid gap-4 sm:grid-cols-2"}>
        <Field id="lf-uf" label="Estado onde atua">
          <select id="lf-uf" name="uf" required defaultValue="" className={field}>
            <option value="" disabled>
              Selecione
            </option>
            {UFS.map((uf) => (
              <option key={uf}>{uf}</option>
            ))}
          </select>
        </Field>
        {!auto && (
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-[14.5px] font-semibold">Quantas fontes de renda?</legend>
          <div className="flex flex-wrap gap-2">
            {INCOME.map((o) => (
              <label key={o.value} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border-[1.5px] border-[#C5D2E0] px-3.5 text-[15px] has-[:checked]:border-brand-700 has-[:checked]:bg-brand-50">
                <input type="radio" name="income_sources" value={o.value} required className="accent-brand-700" />
                {o.label}
              </label>
            ))}
          </div>
        </fieldset>
        )}
      </div>

      {/* Armadilha para robôs: invisível para pessoas e leitores de tela. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label htmlFor="lf-website">Site</label>
        <input id="lf-website" name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>

      <div className="grid gap-3 border-t border-line pt-[18px]">
        <Consent id="lf-req" name="accept_required" required>
          {form.required_texts.map((t) => t.body).join(" ")} <strong className="text-ink">Obrigatório.</strong>
        </Consent>
        {form.whatsapp && (
          <Consent id="lf-wa" name="whatsapp" highlight>
            <strong className="text-ink">WhatsApp:</strong> {form.whatsapp.body}
          </Consent>
        )}
        {form.educational && (
          <Consent id="lf-edu" name="educational">
            {form.educational.body}
            {auto && <> <span className="text-[13px]">(Opcional; precisa do e-mail.)</span></>}
          </Consent>
        )}
        <p className="text-[13px] text-muted">
          Detalhes na <a href="/privacidade" className="text-brand-700 underline">Política de Privacidade</a>.
          Nenhuma caixa vem marcada, e o conteúdo do site não depende de nenhuma autorização.
        </p>
      </div>

      {TURNSTILE_SITE_KEY && (
        <>
          <Script src="https://challenges.cloudflare.com/turnstile/v0/api.js" strategy="afterInteractive" />
          <div className="cf-turnstile" data-sitekey={TURNSTILE_SITE_KEY} data-language="pt-br" data-size="flexible" />
        </>
      )}

      {error && (
        <p role="alert" className="rounded-xl bg-[#FBEDE7] px-4 py-3 text-[14.5px] font-semibold text-[#9A3412]">
          {error}
        </p>
      )}

      <button
        type="submit"
        disabled={status === "sending"}
        className="inline-flex min-h-[52px] items-center justify-center rounded-full bg-brand-700 px-[26px] font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
      >
        {status === "sending" ? "Enviando…" : auto ? "Enviar e falar com o escritório" : "Enviar solicitação"}
      </button>
    </form>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-[7px]">
      <label htmlFor={id} className="text-[14.5px] font-semibold">
        {label}
      </label>
      {children}
    </div>
  );
}

function Consent({
  id,
  name,
  required,
  highlight,
  children,
}: {
  id: string;
  name: string;
  required?: boolean;
  highlight?: boolean;
  children: React.ReactNode;
}) {
  return (
    <label
      htmlFor={id}
      className={`flex cursor-pointer items-start gap-3 text-[14.5px] leading-normal text-muted ${highlight ? "rounded-xl bg-brand-50 p-3.5" : ""}`}
    >
      <input id={id} name={name} type="checkbox" required={required} className="mt-0.5 size-5 flex-none accent-brand-700" />
      <span>{children}</span>
    </label>
  );
}

/** Depois do envio (modo automático): mostra o protocolo e leva ao WhatsApp do escritório. */
function GoToWhatsApp({ protocol, url, className }: { protocol: string; url: string; className: string }) {
  const [seconds, setSeconds] = useState(2);

  useEffect(() => {
    if (seconds <= 0) {
      window.location.assign(url);
      return;
    }
    const timer = window.setTimeout(() => setSeconds((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [seconds, url]);

  return (
    <div className={className} role="status">
      <span className="flex size-[52px] items-center justify-center rounded-full bg-[#E3F3EC] text-ok">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M5 12l5 5 9-10" />
        </svg>
      </span>
      <h3 className="text-2xl font-bold">Pedido registrado</h3>
      <div className="rounded-2xl bg-brand-50 px-5 py-4">
        <p className="text-sm text-muted">Seu protocolo</p>
        <p className="font-mono text-[28px] font-bold tracking-[0.08em] text-ink">{protocol}</p>
      </div>
      <p className="text-muted">
        Agora é só falar com o escritório parceiro no WhatsApp. A mensagem já vai pronta com o
        protocolo; é só tocar em enviar.
      </p>
      <a
        href={url}
        rel="noopener"
        className="inline-flex min-h-[52px] items-center justify-center gap-2 rounded-full bg-[#1F8F4E] px-[26px] font-semibold text-white hover:bg-[#187A42]"
      >
        Abrir o WhatsApp
      </a>
      <p className="text-center text-sm text-muted" aria-live="polite">
        {seconds > 0 ? `Abrindo em ${seconds}…` : "Se não abriu, toque no botão acima."}
      </p>
    </div>
  );
}
