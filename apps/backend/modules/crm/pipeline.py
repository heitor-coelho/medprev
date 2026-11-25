"""Regras do funil de atendimento (13 etapas).

- Equipe (ADMIN/OPERATOR) conduz do primeiro contato até "Encaminhado ao escritório".
- Encaminhar exige a autorização de encaminhamento ao escritório em vigor.
- Etapas jurídicas e conclusões são decisão humana do advogado (LAWYER).
- "Encerrado" (desistência, duplicidade, pedido do médico) só o ADMIN reabre.
"""

from .models import Lead

Stage = Lead.Stage

ORDER: list[str] = [s.value for s in Stage]

OPERATIONAL = frozenset(
    {
        Stage.NEW,
        Stage.INTERESTED,
        Stage.AWAITING_CONTACT,
        Stage.IN_SERVICE,
        Stage.PREQUALIFIED,
        Stage.AWAITING_DOCUMENTS,
        Stage.DOCUMENTS_RECEIVED,
    }
)
LEGAL = frozenset({Stage.IN_LEGAL_REVIEW, Stage.REVIEW_DONE, Stage.HIRED, Stage.NOT_VIABLE})
# Etapas em que o escritório já pode ver o lead.
VISIBLE_TO_LAWYER = frozenset({Stage.FORWARDED} | LEGAL)


class TransitionError(Exception):
    pass


def check(current: str, target: str, role: str) -> None:
    """Levanta TransitionError se `role` não pode mover de `current` para `target`."""
    if current == target:
        raise TransitionError("O lead já está nesta etapa.")
    if target not in ORDER:
        raise TransitionError("Etapa inexistente.")

    if current == Stage.CLOSED:
        if role != "ADMIN":
            raise TransitionError("Lead encerrado só pode ser reaberto por um administrador.")
        if target not in OPERATIONAL:
            raise TransitionError("Reabra o lead em uma etapa de atendimento.")
        return

    if role == "LAWYER":
        if current not in VISIBLE_TO_LAWYER:
            raise TransitionError("O lead ainda não foi encaminhado ao escritório.")
        if target not in LEGAL:
            raise TransitionError("O advogado só registra etapas da análise jurídica.")
        return

    if role in ("ADMIN", "OPERATOR"):
        if target == Stage.CLOSED:
            return
        if current in LEGAL:
            raise TransitionError("O lead está em análise jurídica; a etapa é do advogado.")
        if target in LEGAL:
            raise TransitionError("Etapas da análise jurídica são registradas pelo advogado.")
        if current == Stage.FORWARDED and role != "ADMIN":
            raise TransitionError("Só um administrador pode desfazer um encaminhamento.")
        return

    raise TransitionError("Seu papel não permite mudar a etapa.")
