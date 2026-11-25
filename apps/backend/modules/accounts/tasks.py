from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from .models import User

SUBJECTS = {
    "reset": "Redefinição de senha",
    "invite": "Seu acesso ao painel",
}
BODIES = {
    "reset": (
        "Olá, {name}.\n\nRecebemos um pedido para redefinir sua senha. "
        "Use o link abaixo em até 1 hora:\n\n{link}\n\n"
        "Se não foi você, ignore este e-mail."
    ),
    "invite": (
        "Olá, {name}.\n\nVocê recebeu acesso ao painel {brand}. "
        "Defina sua senha em até 1 hora pelo link:\n\n{link}\n\n"
        "No primeiro acesso você vai configurar a verificação em duas etapas."
    ),
}


@shared_task(
    name="accounts.send_password_email",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=5,
)
def send_password_email(user_id: str, uid: str, token: str, purpose: str) -> None:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return
    link = f"{settings.PANEL_BASE_URL}/painel/redefinir-senha?uid={uid}&token={token}"
    send_mail(
        subject=f"{settings.BRAND_NAME} · {SUBJECTS[purpose]}",
        message=BODIES[purpose].format(name=user.name, link=link, brand=settings.BRAND_NAME),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )
