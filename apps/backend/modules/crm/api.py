import logging
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from shared.infrastructure import turnstile
from shared.infrastructure.idempotency.decorators import idempotent
from shared.infrastructure.operation_mode import is_auto, mode
from shared.infrastructure.request import client_ip

from . import automation, services
from .models import Lead
from .protocol import new_code

logger = logging.getLogger(__name__)

UFS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]  # fmt: skip


class TextSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    version = serializers.IntegerField()
    body = serializers.CharField()


class FormDefinitionSerializer(serializers.Serializer[Any]):
    available = serializers.BooleanField()
    form_token = serializers.CharField(allow_null=True)
    required_texts = TextSerializer(many=True)
    whatsapp = TextSerializer(allow_null=True)
    educational = TextSerializer(allow_null=True)
    mode = serializers.CharField()
    preview = serializers.BooleanField(default=False)


class ReceivedSerializer(serializers.Serializer[Any]):
    status = serializers.CharField()
    protocol = serializers.CharField(allow_null=True)
    whatsapp_url = serializers.CharField(allow_null=True)


class AttributionSerializer(serializers.Serializer[dict[str, str]]):
    utm_source = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_medium = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_campaign = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_term = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_content = serializers.CharField(required=False, allow_blank=True, max_length=200)
    referrer = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    landing_path = serializers.CharField(required=False, allow_blank=True, max_length=200)


class LeadFormSerializer(serializers.Serializer[dict[str, Any]]):
    full_name = serializers.CharField(min_length=3, max_length=150)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    phone = serializers.RegexField(r"^[\d\s()+-]{10,20}$", required=False, allow_blank=True)
    uf = serializers.ChoiceField(choices=UFS)
    income_sources = serializers.ChoiceField(
        choices=Lead.IncomeSources.choices, default=Lead.IncomeSources.UNKNOWN
    )
    accept_required = serializers.BooleanField()
    whatsapp = serializers.BooleanField(default=False)
    educational = serializers.BooleanField(default=False)
    shown_text_ids = serializers.ListField(child=serializers.UUIDField(), max_length=10)
    attribution = AttributionSerializer(required=False)
    form_token = serializers.CharField(max_length=500)
    # Armadilha para robôs: o campo fica escondido e deve chegar vazio.
    website = serializers.CharField(required=False, allow_blank=True, max_length=200)
    # Cloudflare Turnstile (produção). Vazio quando a verificação está desligada.
    turnstile_token = serializers.CharField(required=False, allow_blank=True, max_length=4096)


class LeadFormView(APIView):
    """Textos aprovados e token que o formulário público precisa para ser exibido."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]

    @extend_schema(responses=FormDefinitionSerializer)
    def get(self, request: Request) -> Response:
        try:
            form = services.form_definition()
        except services.FormUnavailableError:
            empty = dict.fromkeys(("form_token", "whatsapp", "educational"))
            return Response({"available": False, "required_texts": [], "mode": mode(), **empty})
        data = {
            "available": True,
            "form_token": form.form_token,
            "required_texts": form.required,
            "whatsapp": form.whatsapp,
            "educational": form.educational,
            "mode": form.mode,
            "preview": form.preview,
        }
        response = Response(FormDefinitionSerializer(data).data)
        response["Cache-Control"] = "no-store"
        return response


class LeadCreateView(APIView):
    """Pedido de informações enviado pelo próprio médico no site."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lead_form"

    @extend_schema(request=LeadFormSerializer, responses={201: ReceivedSerializer})
    @idempotent
    def post(self, request: Request) -> Response:
        data = LeadFormSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        if v.get("website"):
            logger.warning("lead_form.honeypot")
            # Resposta com a mesma forma de um envio real, com protocolo que não existe.
            return self._received(new_code() if is_auto() else None)
        try:
            services.check_form_token(v["form_token"])
        except services.LeadFormError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if not turnstile.verify(v.get("turnstile_token", ""), client_ip(request._request) or ""):
            return Response(
                {"detail": "Confirme a verificação de segurança e envie de novo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            lead = self._submit(request, v)
        except services.StaleConsentTextError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except services.FormUnavailableError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except services.LeadFormError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        # Mesma forma para lead novo ou repetido: não revela quem já se cadastrou.
        return self._received(lead.protocol if is_auto() else None)

    def _received(self, protocol: str | None) -> Response:
        url = None
        if protocol:
            try:
                url = services.whatsapp_url(services.public_organization_id(), protocol)
            except services.FormUnavailableError:
                url = None
        body = {"status": "received", "protocol": protocol, "whatsapp_url": url}
        return Response(body, status=status.HTTP_201_CREATED)

    def _submit(self, request: Request, v: dict[str, Any]) -> Lead:
        return services.submit(
            services.Submission(
                full_name=v["full_name"],
                email=v.get("email", ""),
                phone=v.get("phone", ""),
                uf=v["uf"],
                income_sources=v["income_sources"],
                accept_required=v["accept_required"],
                whatsapp=v["whatsapp"],
                educational=v["educational"],
                shown_text_ids=v["shown_text_ids"],
                attribution=v.get("attribution", {}),
                evidence={
                    "ip": client_ip(request._request),
                    "user_agent": request.headers.get("User-Agent", "")[:300],
                },
            )
        )


class OutcomeIn(serializers.Serializer[dict[str, Any]]):
    token = serializers.CharField(max_length=500)


class OutcomeOut(serializers.Serializer[Any]):
    protocol = serializers.CharField()
    outcome = serializers.ChoiceField(choices=list(automation.OUTCOMES))


class LeadOutcomeView(APIView):
    """Um clique do escritório no e-mail: "Contratou" ou "Não seguiu" (link assinado)."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lead_form"

    @extend_schema(request=OutcomeIn, responses=OutcomeOut)
    def post(self, request: Request) -> Response:
        data = OutcomeIn(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            result = automation.record_outcome(data.validated_data["token"])
        except automation.OutcomeError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"protocol": result.protocol, "outcome": result.outcome})
