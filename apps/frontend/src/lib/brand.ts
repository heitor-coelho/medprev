/**
 * Marca pública. "MedPrev" é só o nome interno do projeto (ADR-012).
 * Trocar a marca = trocar NEXT_PUBLIC_BRAND_NAME, sem mexer no código.
 */
export const brand = {
  name: process.env.NEXT_PUBLIC_BRAND_NAME ?? "TetoMed",
  tagline: "Informação sobre contribuições previdenciárias para médicos",
} as const;
