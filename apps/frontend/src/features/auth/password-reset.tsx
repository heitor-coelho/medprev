"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";

export function PasswordReset() {
  const params = useSearchParams();
  const uid = params.get("uid");
  const token = params.get("token");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      if (uid && token) {
        if (form.get("password") !== form.get("confirm")) {
          setError("As senhas não conferem.");
          return;
        }
        await api("/auth/password/reset/confirm/", {
          method: "POST",
          body: { uid, token, new_password: form.get("password") },
        });
      } else {
        await api("/auth/password/reset/", { method: "POST", body: { email: form.get("email") } });
      }
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Card title={uid ? "Senha definida" : "Verifique seu e-mail"}>
        <Alert tone="info">
          {uid
            ? "Sua senha foi definida. Entre para continuar."
            : "Se o e-mail estiver cadastrado, você vai receber um link válido por 1 hora."}
        </Alert>
        <p className="mt-6 text-center text-sm">
          <Link href="/painel/login" className="text-brand-700 hover:underline">
            Ir para o login
          </Link>
        </p>
      </Card>
    );
  }

  return (
    <Card title={uid ? "Definir nova senha" : "Redefinir senha"}>
      <form onSubmit={submit} className="space-y-4">
        {error ? <Alert>{error}</Alert> : null}
        {uid && token ? (
          <>
            <Field
              label="Nova senha"
              id="password"
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={12}
              hint="Mínimo de 12 caracteres."
              required
            />
            <Field
              label="Confirme a senha"
              id="confirm"
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
            />
          </>
        ) : (
          <Field label="E-mail" id="email" name="email" type="email" autoComplete="username" required />
        )}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Enviando..." : uid ? "Salvar senha" : "Enviar link"}
        </Button>
      </form>
    </Card>
  );
}
