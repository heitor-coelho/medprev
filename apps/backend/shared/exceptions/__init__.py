class DomainError(Exception):
    """Violação de regra de negócio. Mapeada para HTTP 409/422 na camada de apresentação."""


class PermissionDeniedError(DomainError):
    """Ação não permitida para o papel ou a organização do usuário."""
