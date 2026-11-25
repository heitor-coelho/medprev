export type Stage =
  | "NEW"
  | "INTERESTED"
  | "AWAITING_CONTACT"
  | "IN_SERVICE"
  | "PREQUALIFIED"
  | "AWAITING_DOCUMENTS"
  | "DOCUMENTS_RECEIVED"
  | "FORWARDED"
  | "IN_LEGAL_REVIEW"
  | "REVIEW_DONE"
  | "HIRED"
  | "NOT_VIABLE"
  | "CLOSED";

export interface LeadCard {
  id: string;
  full_name: string;
  uf: string;
  income_sources: "1" | "2" | "3+" | "?";
  stage: Stage;
  owner_id: string | null;
  owner_name: string | null;
  utm_source: string;
  utm_campaign: string;
  campaign_approved: boolean;
  whatsapp_authorized: boolean;
  submissions: number;
  last_submitted_at: string;
  updated_at: string;
}

export interface BoardColumn {
  stage: Stage;
  stage_label: string;
  count: number;
  leads: LeadCard[];
}

export interface ConsentState {
  purpose: string;
  channel: string;
  granted: boolean;
  text_version: number;
  since: string;
}

export interface Activity {
  id: string;
  kind: "CREATED" | "RESUBMITTED" | "STAGE_CHANGED" | "OWNER_CHANGED" | "NOTE";
  kind_label: string;
  actor_name: string | null;
  details: Record<string, unknown>;
  note: string;
  occurred_at: string;
}

export interface LeadDetail extends LeadCard {
  email: string;
  phone: string;
  created_at: string;
  attribution: {
    utm_source: string;
    utm_medium: string;
    utm_campaign: string;
    campaign_id: string | null;
    unapproved_campaign: boolean;
    referrer_host: string;
    landing_path: string;
  } | null;
  consents: ConsentState[];
  activities: Activity[];
}

export interface TeamMember {
  id: string;
  name: string;
  role: string;
}

export const incomeLabel: Record<LeadCard["income_sources"], string> = {
  "1": "1 vínculo",
  "2": "2 vínculos",
  "3+": "3+ vínculos",
  "?": "Vínculos: não sabe",
};

export const consentLabel: Record<string, string> = {
  "SERVICE_CONTACT/EMAIL": "Contato por e-mail",
  "SERVICE_CONTACT/WHATSAPP": "WhatsApp",
  "SERVICE_CONTACT/PHONE": "Telefone",
  "LAW_FIRM_SHARING/NONE": "Envio ao consultor e advogados parceiros",
  "EDUCATIONAL_CONTENT/EMAIL": "Conteúdos por e-mail",
};

/** Etapas que exigem motivo registrado em nota. */
export const NEEDS_REASON: Stage[] = ["NOT_VIABLE", "CLOSED"];
