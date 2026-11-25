from typing import Any

from rest_framework import serializers

from ..models import Membership, User


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class MfaCodeSerializer(serializers.Serializer[Any]):
    code = serializers.RegexField(r"^\s*\d{6}\s*$", max_length=8)


class PasswordResetRequestSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)


class PasswordResetConfirmSerializer(serializers.Serializer[Any]):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class SwitchOrganizationSerializer(serializers.Serializer[Any]):
    organization_id = serializers.UUIDField()


class MembershipSummarySerializer(serializers.ModelSerializer[Membership]):
    organization_id = serializers.UUIDField(source="organization.id")
    organization_name = serializers.CharField(source="organization.name")

    class Meta:
        model = Membership
        fields = ["id", "organization_id", "organization_name", "role"]


class MeSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ["id", "email", "name", "mfa_enabled"]


class MemberSerializer(serializers.ModelSerializer[Membership]):
    user_id = serializers.UUIDField(source="user.id", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    name = serializers.CharField(source="user.name", read_only=True)
    mfa_enabled = serializers.BooleanField(source="user.mfa_enabled", read_only=True)

    class Meta:
        model = Membership
        fields = [
            "id",
            "user_id",
            "email",
            "name",
            "role",
            "is_active",
            "mfa_enabled",
            "created_at",
        ]
        read_only_fields = fields


class InviteMemberSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    name = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=Membership.Role.choices)


class UpdateMemberSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=Membership.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)


class LoginResponseSerializer(serializers.Serializer[Any]):
    next = serializers.ChoiceField(choices=["mfa_verify", "mfa_setup", "done"])


class MfaSetupResponseSerializer(serializers.Serializer[Any]):
    secret = serializers.CharField()
    otpauth_uri = serializers.CharField()


class SessionExpirySerializer(serializers.Serializer[Any]):
    session_expires_at = serializers.DateTimeField()


class MePayloadSerializer(serializers.Serializer[Any]):
    user = MeSerializer()
    operation_mode = serializers.ChoiceField(choices=["auto", "assisted"])
    consent_admin_can_approve = serializers.BooleanField()
    memberships = MembershipSummarySerializer(many=True)
    active_organization_id = serializers.UUIDField(allow_null=True)
    role = serializers.ChoiceField(choices=Membership.Role.choices, allow_null=True)
    session_expires_at = serializers.DateTimeField()
