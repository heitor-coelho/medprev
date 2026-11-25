"use client";

import { useEffect, useState } from "react";

type Outcome = "hired" | "not_followed";
const LABEL: Record<Outcome, string> = { hired: "Contratou", not_followed: "Não seguiu" };

/** Lê o resultado escolhido no e-mail (o token está no #, não vai para logs de servidor). */
function readToken(): { token: string; outcome: Outcome | null } {
  const token = window.location.hash.slice(1);
  try {
    const raw = token.split(":")[0];
    const json = JSON.parse(atob(raw.replace(/-/g, "+").replace(/_/g, "/"))) as { o?: string };
    const outcome = json.o === "hired" || json.o === "not_followed" ? json.o : null;
    return { token, outcome };
  } catch {
    return { token, outcome: null };
  }
}

/**
 * Retorno de um clique do escritório. Pede confirmação antes de gravar para que
 * verificadores automáticos de links no e-mail não registrem nada sozinhos.
 */
export function OutcomeConfirm() {
  const [state, setState] = useState<{ token: string; outcome: Outcome | null } | null>(null);
  const [status, setStatus] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  useEffect(() => {
    // O hash só existe no navegador; lido uma vez ao abrir a página.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState(readToken());
  }, []);

  async function confirm() {
    if (!state?.token) return;
    setStatus("sending");
    try {
      const res = await fetch("/api/v1/leads/outcome/", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ token: state.token }),
      });
      const data = (await res.json().catch(() => ({}))) as { protocol?: string; detail?: string };
      if (res.ok) {
        setMessage(`Registrado para o protocolo ${data.protocol ?? ""}. Obrigado.`);
        setStatus("done");
      } else {
        setMessage(data.detail ?? "Não foi possível registrar.");
        setStatus("error");
      }
    } catch {
      setMessage("Sem conexão. Tente de novo.");
      setStatus("error");
    }
  }

  if (!state) return <p className="text-muted">Carregando…</p>;
  if (!state.outcome) {
    return <p className="text-muted">Link inválido ou incompleto. Abra de novo pelo e-mail.</p>;
  }
  if (status === "done") {
    return (
      <p role="status" className="rounded-xl bg-[#E3F3EC] px-4 py-3 font-semibold text-ok">
        {message}
      </p>
    );
  }
  return (
    <div className="grid gap-4">
      <p className="text-lg">
        Confirmar o resultado: <strong>{LABEL[state.outcome]}</strong>
      </p>
      {status === "error" && (
        <p role="alert" className="rounded-xl bg-[#FBEDE7] px-4 py-3 font-semibold text-[#9A3412]">
          {message}
        </p>
      )}
      <button
        type="button"
        onClick={() => void confirm()}
        disabled={status === "sending"}
        className="inline-flex min-h-[52px] items-center justify-center justify-self-start rounded-full bg-brand-700 px-[26px] font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
      >
        {status === "sending" ? "Registrando…" : "Confirmar"}
      </button>
      <p className="text-sm text-muted">
        Só um número agregado volta para nós. Nenhum dado do atendimento é enviado.
      </p>
    </div>
  );
}
