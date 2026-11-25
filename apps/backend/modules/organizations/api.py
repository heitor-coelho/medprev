from typing import Any

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import HasActiveMembership, Role, current_membership, require_roles
from modules.audit.public import record

from .models import LawFirmContact, Organization


class OrganizationSerializer(serializers.ModelSerializer[Organization]):
    class Meta:
        model = Organization
        fields = ["id", "name", "type", "is_active"]


class CurrentOrganizationView(APIView):
    permission_classes = [HasActiveMembership]

    @extend_schema(responses=OrganizationSerializer)
    def get(self, request: Request) -> Response:
        return Response(OrganizationSerializer(current_membership(request).organization).data)


class LawFirmSerializer(serializers.Serializer[dict[str, Any]]):
    name = serializers.CharField(max_length=200)
    whatsapp_number = serializers.RegexField(
        r"^[1-9]\d{9,14}$",
        help_text="Com DDI e DDD, só dígitos. Ex.: 5584999999999.",
        error_messages={"invalid": "Use só dígitos, com DDI e DDD (ex.: 5584999999999)."},
    )
    notification_emails = serializers.ListField(
        child=serializers.EmailField(), min_length=1, max_length=5
    )


class LawFirmView(APIView):
    """Escritório parceiro: WhatsApp para onde o médico vai e e-mails de aviso (ADMIN)."""

    permission_classes = [require_roles(Role.ADMIN)]

    @extend_schema(responses=LawFirmSerializer)
    def get(self, request: Request) -> Response:
        org = current_membership(request).organization
        contact = LawFirmContact.objects.select_related("law_firm").filter(operator=org).first()
        if contact is None:
            return Response({"name": "", "whatsapp_number": "", "notification_emails": []})
        return Response(
            {
                "name": contact.law_firm.name,
                "whatsapp_number": contact.whatsapp_number,
                "notification_emails": contact.notification_emails,
            }
        )

    @extend_schema(request=LawFirmSerializer, responses=LawFirmSerializer)
    def put(self, request: Request) -> Response:
        data = LawFirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        v = data.validated_data
        with transaction.atomic():
            contact = (
                LawFirmContact.objects.select_for_update().filter(operator=m.organization).first()
            )
            if contact is None:
                firm = Organization.objects.create(name=v["name"], type=Organization.Type.LAW_FIRM)
                contact = LawFirmContact(operator=m.organization, law_firm=firm)
            else:
                contact.law_firm.name = v["name"]
                contact.law_firm.save(update_fields=["name", "updated_at"])
            contact.whatsapp_number = v["whatsapp_number"]
            contact.notification_emails = [e.lower() for e in v["notification_emails"]]
            contact.save()
            record(
                "organization.law_firm_contact_updated",
                actor_id=m.user_id,
                organization_id=m.organization_id,
                entity_type="organization",
                entity_id=contact.law_firm_id,
                metadata={"emails": len(contact.notification_emails)},
            )
        return Response(v)
