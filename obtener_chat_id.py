"""Muestra tu chat_id de Telegram. Antes: crea el bot con @BotFather y envíale cualquier mensaje (ej. /start).
Uso: python obtener_chat_id.py"""
import os

import httpx
from dotenv import load_dotenv

load_dotenv()
token = os.getenv("TELEGRAM_BOT_TOKEN")
if not token:
    raise SystemExit("Falta TELEGRAM_BOT_TOKEN en el .env")
data = httpx.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json()
chats = {}
for u in data.get("result", []):
    c = (u.get("message") or {}).get("chat")
    if c:
        chats[c["id"]] = c.get("first_name") or c.get("title") or ""
if not chats:
    raise SystemExit("No hay mensajes todavía: abre tu bot en Telegram, escribe /start y vuelve a ejecutar.")
for cid, nombre in chats.items():
    print(f"chat_id = {cid}   ({nombre})")
print("\nCopia el número en TELEGRAM_CHAT_ID dentro de tu .env")
