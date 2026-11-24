import type { ComponentPropsWithoutRef } from "react";

export function Field({
  label,
  id,
  hint,
  ...props
}: ComponentPropsWithoutRef<"input"> & { label: string; id: string; hint?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-slate-800">
        {label}
      </label>
      <input
        id={id}
        className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 shadow-xs focus:border-brand-700 focus:outline-2 focus:outline-brand-100"
        {...props}
      />
      {hint ? <p className="text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}
