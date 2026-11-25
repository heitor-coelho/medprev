"""API pública síncrona do módulo acquisition.

Outros módulos só podem importar deste arquivo e de `events.py`.

- `approved_campaign`: campanha publicável (aprovada por advogado e sem alteração
  posterior), usada para atribuir a origem de um lead.
"""

from .services import ApprovedCampaign, approved_campaign, campaign_names, spend_by_campaign

__all__ = ["ApprovedCampaign", "approved_campaign", "campaign_names", "spend_by_campaign"]
