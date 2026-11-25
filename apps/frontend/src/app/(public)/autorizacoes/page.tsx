import type { Metadata } from "next";
import { wrap } from "@/components/site/wrap";
import { Preferences } from "@/features/preferences/preferences";

export const metadata: Metadata = {
  title: "Minhas autorizações",
  robots: { index: false, follow: false },
};

export default function PreferencesPage() {
  return (
    <section className={`${wrap} max-w-[720px] py-16`}>
      <h1 className="text-[clamp(30px,3.6vw,44px)] font-bold tracking-tight">Minhas autorizações</h1>
      <p className="mt-3 text-muted">
        Veja o que você autorizou e cancele o que quiser. O cancelamento vale na hora.
      </p>
      <Preferences />
    </section>
  );
}
