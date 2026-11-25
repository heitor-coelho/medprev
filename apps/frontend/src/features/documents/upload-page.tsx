"use client";

import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";

interface PublicDoc {
  id: string;
  kind_label: string;
  status: "UPLOADED" | "CLEAN" | "INFECTED" | "REJECTED" | "PENDING_UPLOAD";
  status_label: string;
  original_name: string;
  rejection_reason: string;
  created_at: string;
}
interface LinkInfo {
  greeting_name: string;
  kinds: { value: string; label: string }[];
  max_mb: number;
  documents: PublicDoc[];
}
interface Ticket {
  document_id: string;
  upload_url: string;
  content_type: string;
}

const ACCEPT = "application/pdf,image/jpeg,image/png";

// O token vem depois do "#": nunca é enviado ao servidor do site nem aparece em logs.
function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readToken = () => window.location.hash.slice(1);
const serverToken = () => null;

async function getLink(token: string): Promise<LinkInfo> {
  const res = await fetch(`/api/v1/documents/link/${encodeURIComponent(token)}/`, { cache: "no-store" });
  if (!res.ok) throw new Error("link");
  return (await res.json()) as LinkInfo;
}

/** PUT direto no armazenamento, com progresso (fetch ainda não informa progresso de envio). */
function putFile(url: string, file: File, contentType: string, onProgress: (p: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", contentType);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error(String(xhr.status))));
    xhr.onerror = () => reject(new Error("rede"));
    xhr.send(file);
  });
}

export function UploadPage() {
  const token = useSyncExternalStore(subscribe, readToken, serverToken);
  const [info, setInfo] = useState<LinkInfo | null>(null);
  const [failed, setFailed] = useState(false);
  const [kind, setKind] = useState("CNIS");
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!token) return;
    let alive = true;
    getLink(token)
      .then((d) => alive && setInfo(d))
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, [token, version]);

  // Enquanto houver documento em verificação, consulta de novo a cada 4 s.
  const checking = info?.documents.some((d) => d.status === "UPLOADED");
  useEffect(() => {
    if (!checking) return;
    const t = setTimeout(() => setVersion((v) => v + 1), 4000);
    return () => clearTimeout(t);
  }, [checking, info]);

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!file || !token || !info) return;
    setError("");
    if (!ACCEPT.split(",").includes(file.type)) {
      setError("Envie o arquivo em PDF, JPG ou PNG.");
      return;
    }
    if (file.size > info.max_mb * 1024 * 1024) {
      setError(`O arquivo deve ter até ${info.max_mb} MB.`);
      return;
    }
    const base = `/api/v1/documents/link/${encodeURIComponent(token)}`;
    try {
      setProgress(0);
      const start = await fetch(`${base}/upload/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, file_name: file.name, content_type: file.type, size: file.size }),
      });
      const ticket = (await start.json()) as Ticket & { detail?: string };
      if (!start.ok) throw new Error(ticket.detail ?? "Não foi possível iniciar o envio.");
      await putFile(ticket.upload_url, file, ticket.content_type, setProgress);
      const done = await fetch(`${base}/${ticket.document_id}/complete/`, { method: "POST" });
      if (!done.ok) {
        const body = (await done.json().catch(() => ({}))) as { detail?: string };
        throw new Error(body.detail ?? "O envio não foi concluído. Tente de novo.");
      }
      setFile(null);
      (e.target as HTMLFormElement).reset();
      setVersion((v) => v + 1);
    } catch (err) {
      setError(err instanceof Error && err.message.length > 3 ? err.message : "Falha no envio. Confira a internet e tente de novo.");
    } finally {
      setProgress(null);
    }
  }

  if (token === "") return <Message>Abra esta página pelo link que você recebeu da nossa equipe.</Message>;
  if (failed) return <Message>Este link é inválido ou expirou. Peça um novo à nossa equipe.</Message>;
  if (!info) return <p className="text-muted">Carregando…</p>;

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-[clamp(30px,4vw,42px)] font-extrabold leading-tight tracking-tight">
          {info.greeting_name ? `${info.greeting_name}, envie seus documentos aqui.` : "Envie seus documentos aqui."}
        </h1>
        <p className="mt-2 text-muted">
          O arquivo vai direto para um armazenamento protegido e só fica disponível para o escritório
          depois da verificação de segurança.
        </p>
      </div>

      <form onSubmit={send} className="grid gap-4 rounded-[22px] border border-line bg-white p-6">
        <div className="grid gap-1.5">
          <label htmlFor="up-kind" className="text-sm font-semibold">Qual documento?</label>
          <select id="up-kind" value={kind} onChange={(e) => setKind(e.target.value)} className="min-h-12 rounded-xl border-[1.5px] border-[#C5D2E0] bg-white px-3">
            {info.kinds.map((k) => (
              <option key={k.value} value={k.value}>{k.label}</option>
            ))}
          </select>
        </div>
        <label
          htmlFor="up-file"
          className="grid cursor-pointer justify-items-center gap-2 rounded-2xl border-2 border-dashed border-[#A9BDCF] bg-soft px-5 py-8 text-center hover:border-brand-700 focus-within:outline-3 focus-within:outline-[#F2A541]"
        >
          <span className="flex size-14 items-center justify-center rounded-2xl bg-brand-700 text-white">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5" /><path d="M5 20h14" /></svg>
          </span>
          <b>{file ? file.name : "Escolher arquivo"}</b>
          <span className="text-sm text-muted">PDF, JPG ou PNG, até {info.max_mb} MB. Para o CNIS, envie o PDF completo.</span>
          <input id="up-file" type="file" accept={ACCEPT} className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        {progress !== null && (
          <div className="grid gap-1" role="status">
            <div className="h-2 overflow-hidden rounded-full bg-line">
              <div className="h-full bg-brand-700 transition-[width]" style={{ width: `${progress}%` }} />
            </div>
            <span className="text-xs text-muted">Enviando… {progress}%</span>
          </div>
        )}
        {error && <p role="alert" className="rounded-xl bg-[#FBEDE7] px-4 py-3 text-sm font-semibold text-[#9A3412]">{error}</p>}
        <button type="submit" disabled={!file || progress !== null} className="min-h-12 rounded-full bg-brand-700 px-6 font-semibold text-white disabled:opacity-50">
          Enviar documento
        </button>
      </form>

      {info.documents.length > 0 && (
        <section aria-labelledby="up-sent">
          <h2 id="up-sent" className="mb-3 text-lg font-bold">Enviados</h2>
          <ul className="grid gap-2">
            {info.documents.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-white px-4 py-3">
                <div className="min-w-0">
                  <b className="block">{d.kind_label}</b>
                  <span className="block truncate text-sm text-muted">{d.original_name}</span>
                  {d.rejection_reason && <span className="block text-sm text-[#9A3412]">{d.rejection_reason} Envie outro arquivo.</span>}
                </div>
                <span className={`rounded-full px-3 py-1 text-xs font-semibold ${d.status === "CLEAN" ? "bg-[#E3F3EC] text-ok" : d.status === "UPLOADED" ? "bg-brand-50 text-brand-800" : "bg-[#FBEDE7] text-[#9A3412]"}`}>
                  {d.status === "CLEAN" ? "Recebido" : d.status_label}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="text-sm text-muted">Este link vale por 7 dias. Seus documentos ficam guardados criptografados, e cada acesso é registrado.</p>
    </div>
  );
}

function Message({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="rounded-xl bg-[#FBEDE7] px-4 py-3 font-semibold text-[#9A3412]">{children}</p>;
}
