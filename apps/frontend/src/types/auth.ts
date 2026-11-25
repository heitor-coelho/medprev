export type Role = "ADMIN" | "OPERATOR" | "LAWYER" | "ANALYST";

export const roleLabel: Record<Role, string> = {
  ADMIN: "Administrador",
  OPERATOR: "Operador",
  LAWYER: "Advogado",
  ANALYST: "Analista",
};

export interface MembershipSummary {
  id: string;
  organization_id: string;
  organization_name: string;
  role: Role;
}

export interface Me {
  user: { id: string; email: string; name: string; mfa_enabled: boolean };
  memberships: MembershipSummary[];
  active_organization_id: string | null;
  role: Role | null;
  session_expires_at: string;
  operation_mode: "auto" | "assisted";
  consent_admin_can_approve: boolean;
}
