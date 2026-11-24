from django.conf import settings
from django.http import HttpRequest


def client_ip(request: HttpRequest) -> str | None:
    """IP do cliente. Só confia em cabeçalho de proxy se ele estiver configurado.

    Em produção atrás do Cloudflare: CLIENT_IP_HEADER=HTTP_CF_CONNECTING_IP.
    """
    header = getattr(settings, "CLIENT_IP_HEADER", None)
    if header:
        value = request.META.get(header, "")
        if value:
            return value.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None
