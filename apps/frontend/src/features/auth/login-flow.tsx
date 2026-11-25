"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import QRCode from "qrcode";
import { type FormEvent, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";

type Step = "credentials" | "mfa_setup" | "mfa_verify";

interface MfaSetup {
  secret: string;
  otpauth_uri: string;
}

export function LoginFlow() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("credentials");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [qr, setQr] = useState<string | null>(null);

  useEffect(() => {
    if (step !== "mfa_setup") return;
    api<MfaSetup>("/auth/mfa/setup/")
      .then(async (data) => {
        setSetup(data);
        setQr(await QRCode.toDataURL(data.otpauth_uri, { margin: 1, width: 192 }));
      })
      .catch((err: unknown) => {
        setError(errorMessage(err));
        setStep("credentials");
      });
  }, [step]);

  async function submitCredentials(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ next: Step | "done" }>("/auth/login/", {
        method: "POST",
        body: { email: form.get("email"), password: form.get("password") },
      });
      if (res.next === "done") {
        router.replace("/painel");
        return;
      }
      setStep(res.next);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitCode(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api("/auth/mfa/verify/", { method: "POST", body: { code: form.get("code") } });
      router.replace("/painel");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (step === "credentials") {
    return (
      <Card title="Entrar no painel">
        <form key="credentials" onSubmit={submitCredentials} className="space-y-4">
          {error ? <Alert>{error}</Alert> : null}
          <Field label="E-mail" id="email" name="email" type="email" autoComplete="username" required />
          <Field
            label="Senha"
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Entrando..." : "Continuar"}
          </Button>
          <p className="text-center text-sm">
            <Link href="/painel/redefinir-senha" className="text-brand-700 hover:underline">
              Esqueci minha senha
            </Link>
          </p>
        </form>
      </Card>
    );
  }

  return (
    <Card title={step === "mfa_setup" ? "Configure a verificação em duas etapas" : "Verificação em duas etapas"}>
      <form key="mfa" onSubmit={submitCode} className="space-y-4">
        {error ? <Alert>{error}</Alert> : null}
        {step === "mfa_setup" ? (
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              Escaneie o código com um app autenticador (Google Authenticator, Microsoft
              Authenticator, 1Password etc.) e digite o código de 6 dígitos.
            </p>
            {qr ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={qr} alt="QR code para o app autenticador" width={192} height={192} className="mx-auto" />
            ) : (
              <p className="text-center text-slate-500">Gerando QR code...</p>
            )}
            {setup ? (
              <p className="break-all text-center text-xs text-slate-500">
                Ou digite a chave: <code className="font-mono">{setup.secret}</code>
              </p>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-slate-700">Digite o código de 6 dígitos do seu app autenticador.</p>
        )}
        <Field
          label="Código"
          id="code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
          maxLength={6}
          required
        />
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Verificando..." : "Entrar"}
        </Button>
      </form>
    </Card>
  );
}
