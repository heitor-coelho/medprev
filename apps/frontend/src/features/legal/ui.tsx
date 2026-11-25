import type { ReactNode } from "react";

export function PageHeader({ title, lead, action }: { title: string; lead?: string; action?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-[760px]">
        <h1 className="text-[30px] font-extrabold leading-none tracking-tight">{title}</h1>
        {lead && <p className="mt-2 text-sm text-muted">{lead}</p>}
      </div>
      {action}
    </header>
  );
}

export function Notice({ tone, children }: { tone: "error" | "warn" | "ok"; children: ReactNode }) {
  const styles = {
    error: "bg-[#FBEDE7] text-[#9A3412]",
    warn: "bg-[#FFF5DE] text-[#7A4D00]",
    ok: "bg-[#E3F3EC] text-ok",
  };
  return (
    <p role={tone === "error" ? "alert" : "status"} className={`mb-4 rounded-xl px-4 py-3 text-sm font-semibold ${styles[tone]}`}>
      {children}
    </p>
  );
}
