"""API pública síncrona do módulo communications.

Outros módulos só podem importar deste arquivo e de `events.py`.
Para falar com um médico, use `request`: ele confere a autorização do canal.
"""

from .services import SendResult, notify, request

__all__ = ["SendResult", "notify", "request"]
