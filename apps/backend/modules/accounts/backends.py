from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """ModelBackend com e-mail sem diferenciar maiúsculas (via UserManager.get_by_natural_key).

    Mantém a proteção de tempo constante do Django para usuários inexistentes.
    """
