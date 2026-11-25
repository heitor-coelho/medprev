from django.dispatch import Signal

# Enviado quando um evento esgota as tentativas e vira DEAD.
# Argumentos: event_id (str), event_type (str), attempts (int).
# O módulo audit escuta este sinal (shared não pode importar módulos).
event_dead = Signal()
