"""Hora local de la aplicación (por defecto Lima, UTC-5), también dentro de Docker (que usa UTC)."""
import os
from datetime import datetime
from zoneinfo import ZoneInfo


def ahora():
    return datetime.now(ZoneInfo(os.getenv("APP_TZ", "America/Lima"))).replace(tzinfo=None)


def hoy():
    return ahora().date()
