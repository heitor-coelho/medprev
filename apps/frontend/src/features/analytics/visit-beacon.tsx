"use client";

import { useEffect } from "react";
import { captureAttribution } from "@/features/lead-form/attribution";

/**
 * Conta a visita de forma anônima: sem cookie, sem identificador, uma vez por
 * página por aba. O servidor só soma um contador por dia, página e origem.
 */
export function VisitBeacon() {
  useEffect(() => {
    const key = `tm:visit:${window.location.pathname}`;
    try {
      if (sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key, "1");
    } catch {
      // Armazenamento bloqueado: conta mesmo assim.
    }
    const a = captureAttribution();
    const body = JSON.stringify({
      path: window.location.pathname,
      utm_source: a.utm_source ?? "",
      utm_campaign: a.utm_campaign ?? "",
      referrer: a.referrer ?? "",
    });
    const blob = new Blob([body], { type: "application/json" });
    if (!navigator.sendBeacon?.("/api/v1/analytics/visit/", blob)) {
      void fetch("/api/v1/analytics/visit/", { method: "POST", body, headers: { "Content-Type": "application/json" }, keepalive: true });
    }
  }, []);
  return null;
}
