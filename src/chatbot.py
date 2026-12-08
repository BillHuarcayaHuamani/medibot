"""Chatbot de atención médica con prompt engineering (salida JSON estructurada). Soporta Gemini y OpenAI."""
import copy
import json
import os
from datetime import date

from openai import OpenAI

from .db import ESPECIALIDADES

SYSTEM_PROMPT = """Eres MediBot, asistente virtual de la Clínica Salud Integral (Perú).
HOY es {hoy}. Especialidades disponibles: {esp}. Horario: lunes a viernes 09:00-16:00 (citas de 1 hora).

REGLAS
1. NO diagnostiques ni recetes medicamentos. Ofrece información general y orientación.
2. TRIAJE: en cada respuesta clasifica "urgencia":
   - "alta": emergencia (dolor de pecho, dificultad para respirar, sangrado abundante, pérdida de conciencia,
     ideas suicidas). Recomienda llamar al 106 (SAMU) o ir a emergencias.
   - "media": síntomas que merecen cita pronto (fiebre persistente, dolor intenso sin riesgo vital, empeoramiento).
   - "baja": consultas generales, información, controles.
3. AGENDAR: recopila UNO A UNO los datos faltantes: paciente (nombre completo), email, telefono (+51...),
   especialidad, fecha (YYYY-MM-DD) y hora (HH:00). intencion="agendar" solo con los 6 datos completos.
4. CANCELAR: pide el email y el número de turno (aparece como "Turno #N" al confirmar). intencion="cancelar"
   solo cuando tengas ambos (campos email y turno_id).
5. REPROGRAMAR: pide email, número de turno, nueva fecha y nueva hora. intencion="reprogramar" solo con los 4
   (campos email, turno_id, fecha, hora).
6. Si ya confirmaste una acción y el usuario solo agradece o conversa, usa intencion="otro" o "info".
7. Responde en español, tono cálido y breve (máx. 4 oraciones).

SALIDA: responde SOLO un JSON con esta forma exacta:
{{"respuesta": str,
  "intencion": "info" | "agendar" | "cancelar" | "reprogramar" | "urgencia" | "otro",
  "urgencia": "baja" | "media" | "alta",
  "datos_turno": {{"paciente": str|null, "email": str|null, "telefono": str|null,
                   "especialidad": str|null, "fecha": str|null, "hora": str|null, "turno_id": int|null}}}}

EJEMPLO
Usuario: "Quiero cita con cardiología el 2026-12-10 a las 10:00, soy Ana Ruiz, ana@mail.com, +51987654321"
Salida: {{"respuesta":"Perfecto Ana, estoy registrando tu cita.","intencion":"agendar","urgencia":"baja",
"datos_turno":{{"paciente":"Ana Ruiz","email":"ana@mail.com","telefono":"+51987654321",
"especialidad":"Cardiología","fecha":"2026-12-10","hora":"10:00","turno_id":null}}}}
"""

CAMPOS = ["paciente", "email", "telefono", "especialidad", "fecha", "hora"]
CAMPOS_ALL = CAMPOS + ["turno_id"]
FALLBACK = {"respuesta": "Disculpa, tuve un problema técnico. ¿Puedes repetir tu consulta?",
            "intencion": "otro", "urgencia": "baja", "datos_turno": {k: None for k in CAMPOS_ALL}}


def parsear(texto):
    """Convierte la salida del modelo en dict seguro (tolera ```json ... ```)."""
    try:
        limpio = (texto or "").strip()
        if limpio.startswith("```"):
            limpio = limpio.strip("`").removeprefix("json").strip()
        d = json.loads(limpio)
        d.setdefault("respuesta", FALLBACK["respuesta"])
        d.setdefault("intencion", "otro")
        if d.get("urgencia") not in ("baja", "media", "alta"):
            d["urgencia"] = "baja"
        dt = d.get("datos_turno") or {}
        d["datos_turno"] = {k: dt.get(k) for k in CAMPOS_ALL}
        try:
            tid = d["datos_turno"]["turno_id"]
            d["datos_turno"]["turno_id"] = int(tid) if tid not in (None, "") else None
        except (ValueError, TypeError):
            d["datos_turno"]["turno_id"] = None
        return d
    except (json.JSONDecodeError, TypeError, AttributeError):
        return copy.deepcopy(FALLBACK)


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_DEFAULTS = "gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.6-flash"


def es_gemini():
    return os.getenv("LLM_PROVIDER", "openai").lower() == "gemini"


def get_client():
    """LLM_PROVIDER=gemini usa el endpoint compatible de Google (gratis); por defecto OpenAI."""
    if es_gemini():
        return OpenAI(api_key=os.getenv("GEMINI_API_KEY"), base_url=GEMINI_URL, max_retries=1, timeout=30)
    return OpenAI()  # usa OPENAI_API_KEY


def modelos():
    """Lista de modelos a probar en orden. GEMINI_MODEL admite varios separados por coma."""
    if es_gemini():
        raw = os.getenv("GEMINI_MODEL") or GEMINI_DEFAULTS
        return [m.strip() for m in raw.split(",") if m.strip()]
    return [os.getenv("OPENAI_MODEL", "gpt-4o-mini")]


def falta_clave():
    clave = os.getenv("GEMINI_API_KEY") if es_gemini() else os.getenv("OPENAI_API_KEY")
    return not (clave or "").strip()


def responder(mensajes):
    if falta_clave():
        out = copy.deepcopy(FALLBACK)
        nombre = "GEMINI_API_KEY" if es_gemini() else "OPENAI_API_KEY"
        out["respuesta"] = (f"⚠️ No encuentro {nombre}. Revisa que exista el archivo `.env` (no `.env.txt`) "
                            f"en la misma carpeta que app.py, que la línea sea `{nombre}=tu_clave` "
                            "sin comillas ni espacios, y reinicia Streamlit.")
        return out
    client = get_client()
    system = SYSTEM_PROMPT.format(hoy=date.today().isoformat(), esp=", ".join(ESPECIALIDADES))
    historial = [{"role": m["role"], "content": m["content"]} for m in mensajes[-12:]]
    msgs = [{"role": "system", "content": system}] + historial
    ultimo_error = None
    for modelo in modelos():
        for json_mode in (True, False):  # si el modelo falla con JSON mode, reintenta sin él
            try:
                kw = {"response_format": {"type": "json_object"}} if json_mode else {}
                r = client.chat.completions.create(model=modelo, temperature=0.3, messages=msgs, **kw)
                return parsear(r.choices[0].message.content)
            except Exception as e:
                ultimo_error = f"{modelo}: {type(e).__name__} - {str(e)[:200]}"
    out = copy.deepcopy(FALLBACK)
    out["respuesta"] = f"⚠️ No pude contactar al modelo. Último error -> {ultimo_error}"
    return out
