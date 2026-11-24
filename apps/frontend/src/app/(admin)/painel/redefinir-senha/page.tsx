import type { Metadata } from "next";
import { Suspense } from "react";
import { PasswordReset } from "@/features/auth/password-reset";

export const metadata: Metadata = { title: "Redefinir senha" };

export default function ResetPage() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 items-center px-6 py-16">
      <Suspense>
        <PasswordReset />
      </Suspense>
    </main>
  );
}
