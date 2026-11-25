from .base import *

DEBUG = True
# Login local sem o código de 6 dígitos. Em produção continua obrigatório.
MFA_REQUIRED = env.bool("MFA_REQUIRED", default=False)
CONSENT_ADMIN_CAN_APPROVE = env.bool("CONSENT_ADMIN_CAN_APPROVE", default=True)
# Mostra os RASCUNHOS dos textos de autorização no formulário, só para ver o fluxo.
# Nunca vale em produção (DEBUG=False); lá só texto aprovado pelo advogado.
CONSENT_PREVIEW_DRAFTS = env.bool("CONSENT_PREVIEW_DRAFTS", default=True)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "api"]
CSRF_TRUSTED_ORIGINS = [PANEL_BASE_URL]
