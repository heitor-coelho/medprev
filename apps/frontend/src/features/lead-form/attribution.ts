/**
 * Origem do primeiro acesso (UTM, site de onde veio, página de entrada).
 * Fica só nesta aba (sessionStorage): não é cookie e não identifica a pessoa.
 */

export type Attribution = {
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
  utm_term?: string;
  utm_content?: string;
  referrer?: string;
  landing_path?: string;
};

const KEY = "tm:first-touch";
const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;

export function captureAttribution(): Attribution {
  const params = new URLSearchParams(window.location.search);
  const current: Attribution = { landing_path: window.location.pathname };
  for (const key of UTM_KEYS) {
    const value = params.get(key);
    if (value) current[key] = value.slice(0, 100);
  }
  if (document.referrer && !document.referrer.startsWith(window.location.origin)) {
    current.referrer = document.referrer;
  }
  try {
    const saved = sessionStorage.getItem(KEY);
    if (saved) return JSON.parse(saved) as Attribution;
    sessionStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // Armazenamento bloqueado: usa só o acesso atual.
  }
  return current;
}
