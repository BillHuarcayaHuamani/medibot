"""Capa de datos (SQLite): turnos, notificaciones y consultas. Incluye migración automática."""
import os
import sqlite3
from datetime import datetime

DB_PATH = os.getenv("DB_PATH", "data/clinica.db")
ESPECIALIDADES = ["Medicina General", "Pediatría", "Cardiología", "Dermatología", "Ginecología"]
HORAS = [f"{h:02d}:00" for h in range(9, 17)]  # 09:00 - 16:00

TURNOS_DDL = """CREATE TABLE IF NOT EXISTS turnos(
    id INTEGER PRIMARY KEY AUTOINCREMENT, paciente TEXT, email TEXT, telefono TEXT,
    especialidad TEXT, fecha TEXT, hora TEXT, creado TEXT,
    estado TEXT DEFAULT 'confirmado', recordatorio INTEGER DEFAULT 0)"""


def conn():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def _cols(c, tabla):
    return {r["name"] for r in c.execute(f"PRAGMA table_info({tabla})")}


def _add_col(c, tabla, col, ddl):
    if col not in _cols(c, tabla):
        c.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} {ddl}")


def init_db():
    with conn() as c:
        c.execute(TURNOS_DDL)
        if "estado" not in _cols(c, "turnos"):  # base antigua (con UNIQUE fijo): reconstruir tabla
            c.execute("ALTER TABLE turnos RENAME TO turnos_old")
            c.execute(TURNOS_DDL)
            c.execute("""INSERT INTO turnos(id,paciente,email,telefono,especialidad,fecha,hora,creado)
                         SELECT id,paciente,email,telefono,especialidad,fecha,hora,creado FROM turnos_old""")
            c.execute("DROP TABLE turnos_old")
        # un horario solo puede estar ocupado por UN turno confirmado (los cancelados liberan el cupo)
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_slot
                     ON turnos(especialidad, fecha, hora) WHERE estado='confirmado'""")
        c.execute("""CREATE TABLE IF NOT EXISTS notificaciones(
            id INTEGER PRIMARY KEY AUTOINCREMENT, turno_id INTEGER, canal TEXT,
            estado TEXT, detalle TEXT, creado TEXT)""")
        _add_col(c, "notificaciones", "tipo", "TEXT DEFAULT 'confirmacion'")
        c.execute("""CREATE TABLE IF NOT EXISTS consultas(
            id INTEGER PRIMARY KEY AUTOINCREMENT, intencion TEXT, urgencia TEXT, creado TEXT)""")
        _add_col(c, "consultas", "resumen", "TEXT DEFAULT ''")


def _ahora():
    return datetime.now().isoformat(timespec="seconds")


def horarios_disponibles(especialidad, fecha):
    with conn() as c:
        ocupados = {r["hora"] for r in c.execute(
            "SELECT hora FROM turnos WHERE especialidad=? AND fecha=? AND estado='confirmado'",
            (especialidad, fecha))}
    return [h for h in HORAS if h not in ocupados]


def crear_turno(paciente, email, telefono, especialidad, fecha, hora):
    try:
        with conn() as c:
            cur = c.execute(
                "INSERT INTO turnos(paciente,email,telefono,especialidad,fecha,hora,creado) VALUES(?,?,?,?,?,?,?)",
                (paciente, email, telefono, especialidad, fecha, hora, _ahora()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("Horario no disponible")


def obtener_turno(turno_id):
    with conn() as c:
        r = c.execute("SELECT * FROM turnos WHERE id=?", (turno_id,)).fetchone()
    return dict(r) if r else None


def cancelar_turno(turno_id):
    with conn() as c:
        c.execute("UPDATE turnos SET estado='cancelado' WHERE id=? AND estado='confirmado'", (turno_id,))


def reprogramar_turno(turno_id, fecha, hora):
    try:
        with conn() as c:
            c.execute("UPDATE turnos SET fecha=?, hora=?, recordatorio=0 WHERE id=? AND estado='confirmado'",
                      (fecha, hora, turno_id))
    except sqlite3.IntegrityError:
        raise ValueError("Horario no disponible")


def turnos_para_recordatorio(fecha):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM turnos WHERE fecha=? AND estado='confirmado' AND recordatorio=0 ORDER BY hora", (fecha,))]


def marcar_recordatorio(turno_id):
    with conn() as c:
        c.execute("UPDATE turnos SET recordatorio=1 WHERE id=?", (turno_id,))


def registrar_notificacion(turno_id, canal, estado, detalle="", tipo="confirmacion"):
    with conn() as c:
        c.execute("INSERT INTO notificaciones(turno_id,canal,estado,detalle,creado,tipo) VALUES(?,?,?,?,?,?)",
                  (turno_id, canal, estado, detalle, _ahora(), tipo))


def registrar_consulta(intencion, urgencia, resumen=""):
    with conn() as c:
        c.execute("INSERT INTO consultas(intencion,urgencia,creado,resumen) VALUES(?,?,?,?)",
                  (intencion, urgencia, _ahora(), (resumen or "")[:80]))


def listar(tabla):
    assert tabla in {"turnos", "notificaciones", "consultas"}
    with conn() as c:
        return [dict(r) for r in c.execute(f"SELECT * FROM {tabla} ORDER BY id DESC")]
