import sqlite3

import pytest

from src import chatbot, db, notifier, recordatorios

ARGS = ("Ana", "a@m.com", "+51900000000", "Pediatría", "2026-12-10", "10:00")


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    for v in ("SMTP_HOST", "TWILIO_SID", "TWILIO_TOKEN"):
        monkeypatch.delenv(v, raising=False)
    db.init_db()


def test_crear_turno_y_disponibilidad():
    assert "10:00" in db.horarios_disponibles("Pediatría", "2026-12-10")
    db.crear_turno(*ARGS)
    assert "10:00" not in db.horarios_disponibles("Pediatría", "2026-12-10")


def test_doble_reserva_falla():
    db.crear_turno(*ARGS)
    with pytest.raises(ValueError):
        db.crear_turno(*ARGS)


def test_cancelar_libera_cupo():
    tid = db.crear_turno(*ARGS)
    db.cancelar_turno(tid)
    assert db.obtener_turno(tid)["estado"] == "cancelado"
    assert "10:00" in db.horarios_disponibles("Pediatría", "2026-12-10")
    db.crear_turno(*ARGS)  # se puede volver a reservar


def test_reprogramar():
    tid = db.crear_turno(*ARGS)
    db.reprogramar_turno(tid, "2026-12-11", "11:00")
    t = db.obtener_turno(tid)
    assert (t["fecha"], t["hora"]) == ("2026-12-11", "11:00")
    otro = db.crear_turno("Luis", "l@m.com", "+51911111111", "Pediatría", "2026-12-12", "09:00")
    with pytest.raises(ValueError):
        db.reprogramar_turno(otro, "2026-12-11", "11:00")


def test_recordatorios_se_envian_una_sola_vez():
    db.crear_turno(*ARGS)
    assert recordatorios.enviar_recordatorios("2026-12-10") == 1
    assert recordatorios.enviar_recordatorios("2026-12-10") == 0
    assert any(n["tipo"] == "recordatorio" for n in db.listar("notificaciones"))


def test_mensajes_por_tipo():
    t = dict(paciente="Ana", especialidad="Pediatría", fecha="2026-12-10", hora="10:00", id=3)
    assert "recordamos" in notifier.mensaje(t, "recordatorio")
    assert "cancelada" in notifier.mensaje(t, "cancelacion")


def test_migracion_base_antigua(tmp_path, monkeypatch):
    ruta = str(tmp_path / "vieja.db")
    c = sqlite3.connect(ruta)
    c.execute("""CREATE TABLE turnos(id INTEGER PRIMARY KEY AUTOINCREMENT, paciente TEXT, email TEXT, telefono TEXT,
        especialidad TEXT, fecha TEXT, hora TEXT, creado TEXT, UNIQUE(especialidad,fecha,hora))""")
    c.execute("INSERT INTO turnos(paciente,email,telefono,especialidad,fecha,hora,creado) VALUES('Bill','b@m.com','+519','Cardiología','2026-12-15','10:00','x')")
    c.execute("CREATE TABLE notificaciones(id INTEGER PRIMARY KEY AUTOINCREMENT, turno_id INTEGER, canal TEXT, estado TEXT, detalle TEXT, creado TEXT)")
    c.execute("CREATE TABLE consultas(id INTEGER PRIMARY KEY AUTOINCREMENT, intencion TEXT, urgencia TEXT, creado TEXT)")
    c.commit(); c.close()
    monkeypatch.setattr(db, "DB_PATH", ruta)
    db.init_db()
    t = db.listar("turnos")[0]
    assert t["paciente"] == "Bill" and t["estado"] == "confirmado"
    db.registrar_consulta("info", "media", "fiebre")
    db.registrar_notificacion(1, "email", "simulado", "x", "recordatorio")


def test_parsear_json_valido_e_invalido():
    ok = chatbot.parsear('{"respuesta":"hola","intencion":"info","urgencia":"baja","datos_turno":{"paciente":"X"}}')
    assert ok["intencion"] == "info" and ok["datos_turno"]["hora"] is None
    assert chatbot.parsear("no es json")["intencion"] == "otro"


def test_parsear_con_fences_y_turno_id():
    r = chatbot.parsear('```json\n{"respuesta":"ok","intencion":"cancelar","urgencia":"rara","datos_turno":{"turno_id":"5"}}\n```')
    assert r["datos_turno"]["turno_id"] == 5 and r["urgencia"] == "baja"


def test_telegram_simulado_y_envio(monkeypatch):
    t = dict(paciente="Ana", especialidad="Pediatría", fecha="2026-12-10", hora="10:00", email="a@m.com", telefono="+519")
    assert notifier.enviar_telegram(1, t) == "simulado"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "99")
    llamadas = []

    class R:
        def raise_for_status(self): pass

    import httpx
    monkeypatch.setattr(httpx, "post", lambda url, **kw: llamadas.append((url, kw)) or R())
    assert notifier.enviar_telegram(1, t, "recordatorio") == "enviado"
    assert "bot123:ABC/sendMessage" in llamadas[0][0] and llamadas[0][1]["json"]["chat_id"] == "99"
    assert any(n["canal"] == "telegram" and n["estado"] == "enviado" for n in db.listar("notificaciones"))
