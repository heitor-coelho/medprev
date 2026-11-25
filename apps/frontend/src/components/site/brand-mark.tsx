/** Marca: barras (vínculos) sob a linha do teto. */
export function BrandMark({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 34 34" aria-hidden="true" className="flex-none">
      <rect width="34" height="34" rx="10" fill="#0F4C81" />
      <path d="M8 12h18" stroke="#F2A541" strokeWidth="2.6" strokeLinecap="round" />
      <rect x="10" y="16" width="4" height="10" rx="1.5" fill="#fff" />
      <rect x="15" y="14.5" width="4" height="11.5" rx="1.5" fill="#fff" />
      <rect x="20" y="18" width="4" height="8" rx="1.5" fill="#fff" />
    </svg>
  );
}
