"""RPA de recordatorios: avisa a los pacientes con cita al día siguiente."""
from datetime import timedelta

from . import db, notifier, tiempo


def enviar_recordatorios(fecha=None):
    """Envía recordatorios de los turnos de `fecha` (por defecto, mañana). Devuelve cuántos turnos se avisaron."""
    fecha = fecha or (tiempo.hoy() + timedelta(days=1)).isoformat()
    enviados = 0
    for t in db.turnos_para_recordatorio(fecha):
        est = notifier.notificar(t["id"], t, tipo="recordatorio")
        if any(v != "error" for v in est.values()):
            db.marcar_recordatorio(t["id"])
            enviados += 1
    return enviados
