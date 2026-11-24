import type { Metadata } from "next";
import { LoginFlow } from "@/features/auth/login-flow";

export const metadata: Metadata = { title: "Entrar" };

export default function LoginPage() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 items-center px-6 py-16">
      <LoginFlow />
    </main>
  );
}
