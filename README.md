# MediBot – Chatbot médico + turnos automáticos + Streamlit

## Ejecución local
```
pip install -r requirements.txt
cp .env.example .env   # coloca tu OPENAI_API_KEY
streamlit run app.py
```
## Con Docker
```
docker compose up --build   # http://localhost:8501
```
## Tests
```
pytest -q
```
Sin credenciales SMTP/Twilio las notificaciones se *simulan* y quedan registradas en la pestaña "Turnos y notificaciones".

## Funciones
- Chat con triaje (🟢🟡🔴), agendar, cancelar y reprogramar turnos.
- Recordatorios automáticos: botón en el Panel o `python enviar_recordatorios.py`.
- `python seed_demo.py` carga datos de ejemplo; `python probar_notificaciones.py correo +51...` prueba Gmail/Twilio.
