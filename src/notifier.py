"""Automatización de notificaciones: email (Gmail), Telegram (bot) y WhatsApp (Twilio, opcional). Simulado sin credenciales."""
import os
import smtplib
from email.message import EmailMessage

from . import db

ASUNTOS = {
    "confirmacion": "Confirmación de cita médica",
    "recordatorio": "Recordatorio de tu cita médica",
    "cancelacion": "Cita médica cancelada",
    "reprogramacion": "Cita médica reprogramada",
}


def mensaje(t, tipo="confirmacion"):
    base = f"Hola {t['paciente']}, "
    det = f"{t['especialidad']} el {t['fecha']} a las {t['hora']} (turno #{t.get('id', '?')})"
    if tipo == "recordatorio":
        return base + f"te recordamos tu cita de {det}. Si no puedes asistir, cancélala o reprográmala en MediBot. Clínica Salud Integral."
    if tipo == "cancelacion":
        return base + f"tu cita de {det} fue cancelada. Clínica Salud Integral."
    if tipo == "reprogramacion":
        return base + f"tu cita fue reprogramada: {det}. Clínica Salud Integral."
    return base + f"tu cita de {det} está confirmada. Clínica Salud Integral."


def enviar_email(turno_id, t, tipo="confirmacion"):
    host = os.getenv("SMTP_HOST")
    if not host:
        db.registrar_notificacion(turno_id, "email", "simulado", t["email"], tipo)
        return "simulado"
    try:
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = ASUNTOS.get(tipo, ASUNTOS["confirmacion"]), os.getenv("SMTP_USER"), t["email"]
        m.set_content(mensaje(t, tipo))
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", 587)), timeout=20) as s:
            s.starttls()
            s.login(os.getenv("SMTP_USER"), (os.getenv("SMTP_PASS") or "").replace(" ", ""))
            s.send_message(m)
        db.registrar_notificacion(turno_id, "email", "enviado", t["email"], tipo)
        return "enviado"
    except Exception as e:
        db.registrar_notificacion(turno_id, "email", "error", f"{type(e).__name__}: {e}"[:200], tipo)
        return "error"


def enviar_whatsapp(turno_id, t, tipo="confirmacion"):
    sid, token = os.getenv("TWILIO_SID"), os.getenv("TWILIO_TOKEN")
    if not (sid and token):
        db.registrar_notificacion(turno_id, "whatsapp", "simulado", t["telefono"], tipo)
        return "simulado"
    try:
        from twilio.rest import Client
        Client(sid, token).messages.create(
            from_=os.getenv("TWILIO_WHATSAPP_FROM"), to=f"whatsapp:{t['telefono']}", body=mensaje(t, tipo))
        db.registrar_notificacion(turno_id, "whatsapp", "enviado", t["telefono"], tipo)
        return "enviado"
    except Exception as e:
        db.registrar_notificacion(turno_id, "whatsapp", "error", f"{type(e).__name__}: {e}"[:200], tipo)
        return "error"


def enviar_telegram(turno_id, t, tipo="confirmacion"):
    """Envía el aviso al chat configurado en TELEGRAM_CHAT_ID (prototipo: un chat de demostración)."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        db.registrar_notificacion(turno_id, "telegram", "simulado", t["paciente"], tipo)
        return "simulado"
    try:
        import httpx
        r = httpx.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                       json={"chat_id": chat, "text": f"🩺 [{t['paciente']}] " + mensaje(t, tipo)})
        r.raise_for_status()
        db.registrar_notificacion(turno_id, "telegram", "enviado", t["paciente"], tipo)
        return "enviado"
    except Exception as e:
        db.registrar_notificacion(turno_id, "telegram", "error", f"{type(e).__name__}: {e}".replace(token, "***")[:200], tipo)
        return "error"


def notificar(turno_id, t, tipo="confirmacion"):
    t = {**t, "id": turno_id}
    return {"email": enviar_email(turno_id, t, tipo), "telegram": enviar_telegram(turno_id, t, tipo),
            "whatsapp": enviar_whatsapp(turno_id, t, tipo)}
