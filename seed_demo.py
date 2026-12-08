"""Carga datos de ejemplo para la demo. Uso: python seed_demo.py"""
import random
from dotenv import load_dotenv
load_dotenv()
from src import db, notifier

db.init_db()
random.seed(7)
nombres = ["Ana Ruiz", "Luis Pérez", "María Torres", "Carlos Díaz", "Rosa Quispe", "Jorge Salas",
           "Lucía Vega", "Pedro Rojas", "Elena Cruz", "Miguel Soto", "Sofía Luna", "Diego Mora"]
fechas = ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-16"]
pesos = [4, 2, 2, 1, 1]  # Medicina General se pide más

n = 0
for nombre in nombres:
    esp = random.choices(db.ESPECIALIDADES, weights=pesos)[0]
    fecha = random.choice(fechas)
    libres = db.horarios_disponibles(esp, fecha)
    if not libres:
        continue
    t = dict(paciente=nombre, email=nombre.split()[0].lower() + "@correo.com",
             telefono=f"+519{random.randint(10000000, 99999999)}", especialidad=esp,
             fecha=fecha, hora=random.choice(libres))
    tid = db.crear_turno(**t)
    notifier.notificar(tid, t)
    n += 1

consultas = ([("info", "baja", "¿Qué especialidades tienen?")] * 6 + [("agendar", "baja", "Quiero una cita de pediatría")] * 5
             + [("info", "media", "Tengo fiebre hace 4 días")] * 3 + [("agendar", "media", "Dolor fuerte de oído, cita pronto")] * 2
             + [("urgencia", "alta", "Dolor de pecho y falta de aire")] * 2 + [("cancelar", "baja", "Quiero cancelar mi turno")]
             + [("otro", "baja", "Gracias")] * 2)
for intencion, urg, resumen in consultas:
    db.registrar_consulta(intencion, urg, resumen)
print(f"Listo: {n} turnos y {len(consultas)} consultas de ejemplo cargados.")
