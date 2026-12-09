from datetime import timedelta

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
from src import chatbot, db, notifier, recordatorios, tiempo  # noqa: E402

st.set_page_config(page_title="MediBot", page_icon="🩺", layout="wide")
db.init_db()
st.title("🩺 MediBot – Asistente de atención médica")
st.caption("Información general y gestión de turnos. No reemplaza una consulta médica.")

SEMAFORO = {"baja": "🟢", "media": "🟡", "alta": "🔴"}
st.session_state.setdefault("msgs", [])
st.session_state.setdefault("procesados", set())  # evita repetir una acción si el modelo la vuelve a emitir


def fmt(est):
    return " · ".join(f"{k.capitalize()}: {v}" for k, v in est.items())


def hecho(clave):
    """True si la acción ya se ejecutó; si no, la marca como ejecutada."""
    if clave in st.session_state.procesados:
        return True
    st.session_state.procesados.add(clave)
    return False


def turno_valido(tid, email):
    t = db.obtener_turno(tid)
    if t and t["estado"] == "confirmado" and t["email"].strip().lower() == str(email).strip().lower():
        return t
    return None


def procesar_turno(d):
    if d.get("telefono"):
        d["telefono"] = "".join(ch for ch in str(d["telefono"]) if ch.isdigit() or ch == "+")
    if not all(d.get(k) for k in chatbot.CAMPOS):
        return ""
    if d["especialidad"] not in db.ESPECIALIDADES:
        return "\n\n❌ Esa especialidad no está disponible."
    if hecho(("agendar", d["email"], d["especialidad"], d["fecha"], d["hora"])):
        return ""
    libres = db.horarios_disponibles(d["especialidad"], d["fecha"])
    if d["hora"] not in libres:
        st.session_state.procesados.discard(("agendar", d["email"], d["especialidad"], d["fecha"], d["hora"]))
        return f"\n\n⚠️ Ese horario está ocupado. Disponibles: {', '.join(libres) or 'ninguno ese día'}."
    try:
        tid = db.crear_turno(**{k: d[k] for k in chatbot.CAMPOS})
    except ValueError:
        return "\n\n⚠️ Ese horario acaba de ocuparse, elige otro."
    est = notifier.notificar(tid, d)
    return (f"\n\n✅ **Turno #{tid} confirmado** – {d['especialidad']}, {d['fecha']} {d['hora']}. " + fmt(est))


def procesar_cancelacion(d):
    if not (d.get("turno_id") and d.get("email")):
        return ""
    if hecho(("cancelar", d["turno_id"], d["email"])):
        return ""
    t = turno_valido(d["turno_id"], d["email"])
    if not t:
        return "\n\n❌ No encontré un turno activo con ese número y correo."
    db.cancelar_turno(t["id"])
    est = notifier.notificar(t["id"], t, "cancelacion")
    return f"\n\n🗑️ **Turno #{t['id']} cancelado.** " + fmt(est)


def procesar_reprogramacion(d):
    if not all(d.get(k) for k in ("turno_id", "email", "fecha", "hora")):
        return ""
    clave = ("reprogramar", d["turno_id"], d["fecha"], d["hora"])
    if hecho(clave):
        return ""
    t = turno_valido(d["turno_id"], d["email"])
    if not t:
        st.session_state.procesados.discard(clave)
        return "\n\n❌ No encontré un turno activo con ese número y correo."
    libres = db.horarios_disponibles(t["especialidad"], d["fecha"])
    if d["hora"] not in libres:
        st.session_state.procesados.discard(clave)
        return f"\n\n⚠️ Ese horario está ocupado. Disponibles: {', '.join(libres) or 'ninguno ese día'}."
    try:
        db.reprogramar_turno(t["id"], d["fecha"], d["hora"])
    except ValueError:
        return "\n\n⚠️ Ese horario acaba de ocuparse, elige otro."
    est = notifier.notificar(t["id"], db.obtener_turno(t["id"]), "reprogramacion")
    return (f"\n\n🔄 **Turno #{t['id']} reprogramado** a {d['fecha']} {d['hora']}. " + fmt(est))


tab_chat, tab_dash, tab_turnos = st.tabs(["💬 Asistente", "📊 Panel", "📅 Turnos y notificaciones"])

with tab_chat:
    if prompt := st.chat_input("Escribe tu consulta, pide una cita, cancela o reprograma..."):
        st.session_state.msgs.append({"role": "user", "content": prompt})
        with st.spinner("Pensando..."):
            out = chatbot.responder(st.session_state.msgs)
        db.registrar_consulta(out["intencion"], out["urgencia"], prompt)
        texto = out["respuesta"]
        if out["urgencia"] == "alta":
            texto = "🚨 **POSIBLE EMERGENCIA: llama al 106 (SAMU) o acude a emergencias.**\n\n" + texto
        accion = {"agendar": procesar_turno, "cancelar": procesar_cancelacion,
                  "reprogramar": procesar_reprogramacion}.get(out["intencion"])
        if accion:
            texto += accion(out["datos_turno"])
        st.session_state.msgs.append({"role": "assistant", "content": texto, "triaje": out["urgencia"]})
    for m in st.session_state.msgs:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m["role"] == "assistant" and m.get("triaje"):
                st.caption(f"Triaje: {SEMAFORO[m['triaje']]} urgencia {m['triaje']}")

with tab_dash:
    turnos, consultas = pd.DataFrame(db.listar("turnos")), pd.DataFrame(db.listar("consultas"))
    activos = turnos[turnos["estado"] == "confirmado"] if len(turnos) else turnos
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Turnos activos", len(activos))
    c2.metric("Turnos cancelados", int((turnos["estado"] == "cancelado").sum()) if len(turnos) else 0)
    c3.metric("Consultas atendidas", len(consultas))
    c4.metric("Alertas de urgencia", int((consultas["urgencia"] == "alta").sum()) if len(consultas) else 0)

    st.subheader("⏰ Recordatorios automáticos")
    r1, r2 = st.columns([1, 2])
    objetivo = r1.date_input("Citas del día", value=tiempo.hoy() + timedelta(days=1))
    pendientes = db.turnos_para_recordatorio(objetivo.isoformat())
    r2.write(f"Pacientes pendientes de aviso: **{len(pendientes)}**")
    if r2.button("📨 Enviar recordatorios ahora", disabled=not pendientes):
        n = recordatorios.enviar_recordatorios(objetivo.isoformat())
        st.success(f"Se enviaron recordatorios a {n} paciente(s) por los canales configurados.")

    st.subheader("🚦 Triaje de consultas")
    t1, t2, t3 = st.columns(3)
    for col, nivel in zip((t1, t2, t3), ("baja", "media", "alta")):
        col.metric(f"{SEMAFORO[nivel]} Urgencia {nivel}", int((consultas["urgencia"] == nivel).sum()) if len(consultas) else 0)
    if len(consultas):
        vista = consultas.head(10).copy()
        vista["nivel"] = vista["urgencia"].map(lambda u: f"{SEMAFORO.get(u, '')} {u}")
        st.dataframe(vista[["creado", "nivel", "intencion", "resumen"]], width="stretch", hide_index=True)

    if len(activos):
        a, b = st.columns(2)
        a.plotly_chart(px.bar(activos.groupby("especialidad").size().reset_index(name="turnos"),
                              x="especialidad", y="turnos", title="Turnos por especialidad"), width="stretch")
        fig = px.line(activos.groupby("fecha").size().reset_index(name="turnos"),
                      x="fecha", y="turnos", markers=True, title="Turnos por fecha")
        fig.update_xaxes(type="category")
        fig.update_yaxes(dtick=1)
        b.plotly_chart(fig, width="stretch")
    if len(consultas):
        st.plotly_chart(px.pie(consultas, names="intencion", title="Intención de las consultas"), width="stretch")
    if not len(turnos) and not len(consultas):
        st.info("Aún no hay datos. Conversa con el asistente o ejecuta `python seed_demo.py`.")

with tab_turnos:
    st.subheader("Turnos")
    st.dataframe(pd.DataFrame(db.listar("turnos")), width="stretch")
    st.subheader("Registro de notificaciones")
    st.dataframe(pd.DataFrame(db.listar("notificaciones")), width="stretch")
