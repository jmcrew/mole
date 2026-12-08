# Mole v0.4 — asistente personal de Jan (antes CHOCO AI)

Aplicación web progresiva, mobile-first, con backend FastAPI y SQLite.
Mole es el asistente personal propio de Jan: habla español mexicano, directo
y corto, y no depende de WhatsApp. Se abre en su propia liga, con contraseña.

## Funciones
- Chat con Google Gemini mediante llamada HTTP desde el servidor (la clave
  nunca va al navegador).
- Acceso protegido por una sola contraseña (variable `MOLE_PASSWORD` o
  contraseña creada en la primera visita). Sesión de 7 días por dispositivo.
- Historial de conversaciones y sesiones persistido en SQLite.
- Memoria persistente: preferencias, proyectos, objetivos, datos y pendientes;
  alta, consulta, eliminación y exportación JSON. Al crear la base de datos
  vacía se siembran 6 recuerdos de Jan (JM Crew, EcoFlow, Clean Pro, fútbol).
- Modos: general, estrategia, negocios, documentos, análisis y programación.
- Centro de autorizaciones y registro de actividad. Aprobar una solicitud solo
  registra la decisión; no ejecuta acciones externas.
- Lectura en voz alta con Gemini TTS (voz Orus) y dictado opcional del navegador.
- Manifiesto PWA y service worker.

## Requisitos
Python 3.10+.

## Ejecutar localmente
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
Abre `http://localhost:8000`. La primera vez te pedirá crear la contraseña.

## Variables de entorno
- `MOLE_PASSWORD`: contraseña de acceso. Si está configurada, manda sobre
  la contraseña creada en la app. Si no se configura, la primera visita
  muestra el formulario para crearla (se guarda hasheada, nunca en texto plano).
- `GEMINI_API_KEY`: clave de Google AI Studio para activar las respuestas de
  IA. Sin ella el chat responde con un error limpio (503).
- `GEMINI_MODEL`: opcional, predeterminado `gemini-3.5-flash-lite`.
- `MOLE_DB_PATH`: ruta del SQLite (predeterminado `./mole.db`). La variable
  antigua `CHOCO_DB_PATH` sigue funcionando como alias.
- No pegues claves en el frontend, repositorio o conversación.

## Persistencia y despliegue
SQLite se crea en `mole.db` por defecto. En hosting, monta un volumen
persistente y configura `MOLE_DB_PATH` en ese volumen. Usa HTTPS para
instalación PWA y micrófono. El Dockerfile y Procfile están incluidos.
La mascota es `frontend/assets/mole-mascot.png` (el avatar de Mole, fondo
oscuro a juego con el tema).

## Límites conocidos de esta versión
- No incluye búsqueda web conectada, Gmail, WhatsApp, calendario, GitHub ni
  acciones externas.
- La aprobación es un registro/auditoría; no constituye ejecución de una acción.
- El reconocimiento de voz depende del navegador y puede no estar disponible en
  Chrome Android; usa el micrófono del teclado Android como alternativa.
- No hay escucha continua ni palabra de activación.
- La autenticación es de una sola contraseña para un solo usuario (Jan). No
  hay multiusuario.
- No se ha probado una clave real de Gemini en esta entrega.
