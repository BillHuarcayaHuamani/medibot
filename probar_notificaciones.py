"""Prueba tus credenciales de Gmail, Telegram y Twilio. Uso: python probar_notificaciones.py correo@x.com +51999999999"""
import sys

from dotenv import load_dotenv

load_dotenv()
from src import db, notifier

if len(sys.argv) < 3:
    sys.exit("Uso: python probar_notificaciones.py correo@x.com +51999999999")
db.init_db()
t = dict(paciente="Paciente de prueba", email=sys.argv[1], telefono=sys.argv[2],
         especialidad="Medicina General", fecha="2026-12-15", hora="10:00")
for nombre, fn in (("email", notifier.enviar_email), ("telegram", notifier.enviar_telegram), ("whatsapp", notifier.enviar_whatsapp)):
    estado = fn(0, {**t, "id": 0}, "recordatorio")
    ultimo = [n for n in db.listar("notificaciones") if n["canal"] == nombre][0]
    print(f"{nombre:9} -> {estado:9} {ultimo['detalle'] if estado == 'error' else ''}")
print("\n'simulado' = faltan credenciales en .env | 'enviado' = OK | 'error' = revisa el detalle")
