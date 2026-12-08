"""Ejecuta los recordatorios de mañana. Úsalo a mano o prográmalo (Programador de tareas de Windows / cron).
Uso: python enviar_recordatorios.py [YYYY-MM-DD]"""
import sys

from dotenv import load_dotenv

load_dotenv()
from src import db, recordatorios

db.init_db()
fecha = sys.argv[1] if len(sys.argv) > 1 else None
print(f"Recordatorios enviados: {recordatorios.enviar_recordatorios(fecha)}")
