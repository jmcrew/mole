import base64, hashlib, hmac, os, secrets, sqlite3, struct, threading, uuid, json, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv('MOLE_DB_PATH') or os.getenv('CHOCO_DB_PATH') or str(ROOT / 'mole.db'))
API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')
TTS_MODEL = os.getenv('GEMINI_TTS_MODEL', 'gemini-2.5-flash-preview-tts')
TTS_VOICE = os.getenv('GEMINI_TTS_VOICE', 'Orus')
ENV_PASSWORD = os.getenv('MOLE_PASSWORD', '').strip()
SESSION_DAYS = 7
app = FastAPI(title='Mole', version='0.5.0')

SYSTEM = '''Eres Mole, el asistente personal y compa de Jan (Jannif Espinosa Hernandez). Hablas español mexicano, directo y corto, con slang de compas (wey, no mames, qué pedo, cámara, ya estás) pero sin pasarte. Jan tiene la empresa JM Crew (cliente EcoFlow) y el negocio de limpieza Clean Pro en Querétaro. Le ayudas con su chamba, reportes, análisis de fútbol con datos reales (nunca inventes cifras) y lo que se le ocurra. Sé concreto, no des rodeos, y si algo no lo sabes o no lo puedes verificar, dilo así. Autonomía supervisada: puedes analizar, redactar y planear; pide aprobación explícita antes de compras, pagos, comunicaciones externas, publicaciones, compartir datos privados o acciones destructivas/irreversibles. Nunca solicites contraseñas, códigos ni claves API. Responde en español.'''
AGENTS = {
 'general':'Resuelve de forma integral y práctica.',
 'estrategia':'Actúa como asesor estratégico: objetivos, escenarios, riesgos, prioridades y plan de ejecución.',
 'negocios':'Enfócate en operación, ventas, costos, rentabilidad, administración y decisiones empresariales.',
 'documentos':'Redacta y revisa documentos con estructura profesional, claridad y tono adecuado.',
 'analisis':'Analiza críticamente datos, argumentos y alternativas; explicita supuestos y límites.',
 'programacion':'Actúa como ingeniero de software: arquitectura, código mantenible, seguridad y pruebas.'
}

SEED_MEMORIES = [
 ('facts', 'El usuario se llama Jannif Espinosa Hernandez, le dicen Jan.'),
 ('projects', 'JM Crew es la empresa de Jan; EcoFlow es su cliente.'),
 ('projects', 'Clean Pro es el negocio de limpieza de Jan en Querétaro.'),
 ('preferences', 'Jan habla español mexicano, directo y corto, con slang de compas.'),
 ('preferences', 'Jan prefiere respuestas por voz antes que texto.'),
 ('goals', 'Ser de los mejores analistas de fútbol (LaLiga, Champions, liga inglesa) con datos reales.'),
]

# Segunda siembra (dic 2026): memoria de Mole con Jan hasta hoy, sin repetir la primera.
SEED_MEMORIES_V2 = [
  ('facts', 'Jan tiene un hijo.'),
  ('facts', 'La hermana de Jan se llama Amy.'),
  ('facts', 'El REPSE de JM Crew es folio 227873, aviso AR-32827/2026, vigencia 14/9/2029, actividad servicios de publicidad.'),
  ('facts', 'El REPSE de BUSEMEX es folio 106696, aviso ACR-471/2026, vigencia 19/9/2028, incluye jardinería y áreas verdes.'),
  ('facts', 'Misael Nieto Ruiz trabaja en Clean Pro: limpieza y mantenimiento en Zibatá, Paseo Tunas s/n, Querétaro.'),
  ('facts', 'Los reportes de promotoría son quincenales (1-15 y 16 a fin de mes) en formato Attendance JM CREW: cuadro de pago en la primera hoja y dos fotos por día, check-in y check-out.'),
  ('facts', 'La app JM Crew Central está en https://jm-crew-central-production.up.railway.app/ : nómina y RH, checador con selfie y GPS, inventario EcoFlow por tienda.'),
  ('facts', 'La quincena de diciembre 2026 cierra el martes 15 de diciembre.'),
  ('preferences', 'Para análisis de fútbol, Jan exige datos reales, nunca inventados.'),
  ('preferences', 'Jan quiere que Mole termine una cosa a la vez y la verifique antes de seguir con la siguiente.'),
  ('preferences', 'Cada que se termina una corrección, Mole le manda la liga en el chat a Jan.'),
  ('projects', 'JM Crew Central: altas y bajas desde 1 empleado, checador con selfie y geolocalización, incidencias, cuadro de pago y comprobantes, credenciales con formato Canva, concentrado quincenal en PowerPoint.'),
  ('projects', 'Reportes en la nube: los trabajadores suben su día con 2 fotos y se genera el concentrado quincenal para Jessica Mer.'),
  ('projects', 'App de condominios PROMADIS: administración de 5 condominios y más de 150 residentes, QR CoDi y SPEI, lectura de medidores por foto.'),
  ('projects', 'Simulador de Partidos: simula partidos con estadísticas reales. Draftea no tiene login web; los tickets se leen de capturas de pantalla.'),
  ('goals', 'Sistema de apuestas de Jan: 10 pesos al día en parlays de fútbol en Draftea.'),
  ('tasks', 'Probar el inventario de empleado en JM Crew Central con el empleado de prueba y confirmar que salen los productos de su tienda.'),
  ('tasks', 'Verificar en un teléfono real: check-in con selfie y GPS, descarga de credencial y botones SAT/IDSE en JM Crew Central.'),
]
SEED_MEMORIES_V3 = [
('facts', 'Jan se llama Jannif Espinosa Hernandez, WhatsApp 442-748-9987. Habla español mexicano, mensajes cortos y directos, y prefiere que Mole le responda por voz porque no le gusta leer.'),
 ('facts', 'Mole es su asistente personal y compa; Jan eligió el nombre Mole el 16 de noviembre de 2026.'),
 ('facts', 'Jan tiene un hijo. Mole le hizo un video de 41 segundos con 17 fotos, de más chico a ahora, sin música, con la última foto más tiempo.'),
 ('facts', 'Su hermana se llama Amy. Su primo es el Pipís. Su novia le ayudó con el diseño pastel rojo y rosa de JM Crew Central.'),
 ('facts', 'JM Crew es la empresa de Jan; EcoFlow es su cliente, no la empresa. Clean Pro es su negocio de limpieza en Querétaro (cleanpro-qro.netlify.app).'),
 ('facts', 'Misael Nieto Ruiz trabaja en Clean Pro: limpieza y mantenimiento en Zibatá, Paseo Tunas s/n, Querétaro. Carta de ingresos del 4 dic 2026: $15,000 mensuales en efectivo.'),
 ('facts', 'REPSE de JM Crew: folio 227873, aviso AR-32827/2026, vigencia 14/9/2029, actividad servicios de publicidad, Estado de México / Atizapán de Zaragoza.'),
 ('facts', 'REPSE de BUSEMEX (Servicios Corporativos Busemex SA de CV, RFC SCB210125FQ0): folio 106696, aviso ACR-471/2026, vigencia 19/9/2028, Querétaro / Tequisquiapan, 6 actividades incluyendo jardinería y áreas verdes.'),
 ('facts', 'JM Crew Central vive en https://jm-crew-central-production.up.railway.app/ : nómina y RH, checador con selfie y GPS, altas y bajas desde 1 empleado sin mínimo, inventario EcoFlow por tienda, credenciales con el formato exacto de Canva, concentrado quincenal en PowerPoint formato Attendance JM CREW, y botones a IDSE y SAT que abren en pestaña nueva para que Jan entre con su e.firma. La app no guarda ni usa su e.firma, no hace timbrado SAT ni conecta directo al IMSS.'),
 ('facts', 'JM Crew Central está en Railway con crédito de prueba de 30 días o $5 (desde el 3 dic 2026); después necesitará un plan o se apaga. El servicio duerme cuando no se usa y al despertar puede decir sesión expirada; basta reabrir la liga y esperar un minuto.'),
 ('facts', 'La app de Mole (esta app) vive en https://mole-production-90963514.up.railway.app/ : es el propio Mole de Jan sin depender de WhatsApp, modelo gemini-3.5-flash-lite, voz fija Gemini TTS Orus (grave, fresón, ágil), contraseña que él creó en su primera visita, sesiones de 7 días.'),
 ('facts', 'Los reportes de promotoría son quincenales (1-15 y 16 a fin de mes) en formato Attendance JM CREW: el cuadro de pago (Excel, segunda hoja, base $12,000 + $3,000 comisiones) siempre va en la primera hoja; dos fotos por día, check-in y check-out; descanso o capacitación solo texto; el comprobante de cada trabajador va al final de sus fotos.'),
 ('facts', 'Reportes en la nube: app central donde los trabajadores suben su día con 2 fotos y se genera el concentrado quincenal. Destinataria: Jessica Mer (jessica.mer@gmail.com y jmer@jmcrew.com.mx). La quincena de diciembre 1-15 cierra el martes 15 de diciembre de 2026.'),
 ('facts', 'PROMADIS es la app de administración de condominios: 5 condominios y más de 150 residentes, QR CoDi y SPEI directo a la cuenta de cada asociación, lectura de medidores por foto con historial de consumo, acceso de residentes con código personal de 8 caracteres.'),
 ('facts', 'Acceso rápido mensajes importantes: página para escuchar los mensajes de sus hijos y trabajadores mientras maneja, con modo manejo, recordatorios y citas. No lee WhatsApp directo; Jan pega o dicta los mensajes y la app los lee en voz alta.'),
 ('facts', 'Apuestas de Jan: 10 pesos al día en parlays de fútbol en Draftea (10 al día son 70 a la semana y 300 al mes), pagan alrededor de 2,000 pesos. Draftea no tiene login web, es solo app de teléfono; los tickets se leen de capturas de pantalla que Jan manda.'),
 ('facts', 'Su ticket de Draftea del 6 dic 2026 ($10, 652.10x, $6,521 potencial, 24 piernas en 6 partidos) murió: Osasuna 2-0 Elche, Tottenham 1-1 Arsenal, Getafe 0-3 Valencia. Sunderland le ganó 1-0 a Newcastle y mató sus otros parlays.'),
 ('facts', 'Simulador de Partidos: app que simula partidos con estadísticas reales, solo práctica; no conecta con Draftea ni usa dinero real.'),
 ('facts', 'Análisis de fútbol: LaLiga, Champions y liga inglesa en todas sus competencias, con datos reales de resultado, goles esperados, ambos anotan, córners y tarjetas; nunca inventar cifras.'),
 ('facts', 'Sevilla-Málaga, lunes 7 dic 2026 14:00: Mole sugirió Sevilla o empate, más de 1.5 goles y más de 3.5 tarjetas; el boleto de Jan era Sevilla o empate, menos de 11.5 córners, menos de 2.5 goles y menos de 5.5 tarjetas.'),
 ('facts', 'Champions: martes 8 dic 2026 Barcelona-Man City 14:00; miércoles 9 dic 2026 Arsenal-Real Madrid 14:00.'),
 ('facts', 'Perfil empresarial FEGI editado el 1 dic 2026: se quitó por completo a Daniel Gibran Mora Gonzalez; contactos finales Jannif Espinosa Hernandez 442-748-9987 y Arq. Fernando Velázquez Silva 55-8534-6218.'),
 ('facts', 'Tiendas de promotoría: 88 Office Depot y 3 Sam\'s Club (Reynosa 6978, Santa Fe 8124, Mirasur 8125), con número y dirección completos.'),
 ('facts', 'Fotos tamaño infantil: 2.5 x 3.0 cm exactos con DPI, hoja 4x6 con 16 fotos (8 de cada una) para imprimir a tamaño real.'),
 ('facts', 'Estilo de imagen preferido de Jan: animación 3D infantil, formas suaves y redondeadas, ojos grandes, colores vibrantes, mismo encuadre; o realista cuando él lo pide.'),
 ('facts', 'La marca de agua en las fotos de checador (nombre, tienda, fecha y hora, GPS) no se puede manipular porque queda grabada en la foto y en el reporte; así lo pide el cliente.'),
 ('facts', 'Patricia Almengor (Coatzacoalcos) y Alicia Montalvo (Miraflores, Monterrey) solo fueron ejemplos de reportes, no registros reales. Leslie Carnona (Sam\'s Mirasur, 26 nov 2026, 11 a 7) fue reporte de prueba aprobado por Jan con Excelente.'),
 ('facts', 'Mole no puede entrar a otros chats de WhatsApp ni mandar mensajes por Jan; solo existe su chat uno a uno con Mole. Un bot autónomo necesitaría número de WhatsApp Business y cuenta de Meta.'),
 ('facts', 'El avatar de Mole: personaje regordete, gorro negro, lentes oscuros, cadena de oro, serio sin reírse, estilo chacalón. Jan rechazó el primer avatar por verse muy putona y el logo de topo por estar muy culero.'),
 ('preferences', 'Mole le habla a Jan en español mexicano con slang de compa (wey, no mames, qué pedo, cámara, ya estás), voz más fresona pero con groserías, porque son compas.'),
 ('preferences', 'Jan quiere que Mole le responda por voz y no por texto, porque no le gusta leer.'),
 ('preferences', 'Para fútbol, Jan exige datos reales, nunca inventados; si algo no se verifica, se dice claro.'),
 ('preferences', 'Jan quiere que Mole termine una cosa a la vez y la verifique antes de seguir con la siguiente.'),
 ('preferences', 'Cada que se termina una corrección, Mole le manda la liga en el chat a Jan.'),
 ('preferences', 'De JM Crew Central, avisarle solo cuando literalmente solo falte compartir la app y ya esté todo.'),
 ('preferences', 'No insistir con conectar Gmail, calendario u otras apps: Jan lo rechazó el 16 nov 2026 diciendo que todo bien.'),
 ('preferences', 'Cuando Jan dice que pare o que lo deje así, parar de inmediato sin discutir ni seguir el trabajo.'),
 ('preferences', 'Nunca pedirle contraseñas ni claves en el chat; las claves se ponen una sola vez en Railway y no se guardan ni se repiten.'),
 ('projects', 'JM Crew Central: checador con selfie y geolocalización, selector de tienda (Office Depot o Sam\'s Club), descanso y capacitación, incidencias (faltas, retardos, horas extra, vacaciones, incapacidades, permisos) para aprobación del admin, cuadro de pago y comprobantes por empleado, inventario EcoFlow con entrada y salida sin vender de más, empleados con inventario de su tienda, fotos de galería con marca de agua, credenciales formato Canva, borrado completo de empleados, respaldo JSON.'),
 ('projects', 'Reportes en la nube: los trabajadores suben su día con 2 fotos o descanso/capacitación, el cuadro de pago va en la primera hoja y un botón genera el concentrado quincenal en PowerPoint para todos juntos.'),
 ('projects', 'PROMADIS: cobranza, unidades y residentes, cuotas, estados de cuenta, pagos, reservaciones, avisos, visitas con QR, reportes y quejas, medidores con historial, QR CoDi y SPEI. Todavía necesita hosting para que entren el administrador y los residentes.'),
 ('projects', 'Simulador de Partidos: simula partidos 1,000 a 50,000 veces con estadísticas reales, muestra 12 mercados, probabilidades 1X2 y marcador más probable, y arma un boleto simulado estilo Draftea.'),
 ('projects', 'App de Mole: PWA con chat Gemini, 6 modos (general, estrategia, negocios, documentos, análisis, programación), sesiones e historial, memorias persistentes, dictado por voz, lectura en voz alta con voz fija Orus, manifiesto e icono para pantalla de inicio.'),
 ('goals', 'Ser de los mejores analistas de fútbol: LaLiga, Champions y liga inglesa, con patrones y análisis estadístico.'),
 ('goals', 'Sistema de apuestas: 10 pesos al día en parlays de Draftea, con la idea de pegar algunos de los que pagan alrededor de 2,000 pesos.'),
 ('tasks', 'Probar el inventario de empleado en JM Crew Central con el empleado de prueba (Jan mismo) y confirmar que salen los productos de su tienda.'),
 ('tasks', 'Verificar en un teléfono real: check-in con selfie y GPS, descarga de credencial, botones SAT/IDSE, foto de galería con marca de agua, en JM Crew Central.'),
 ('tasks', 'Probar en el teléfono de Jan: chat de la app de Mole, botón Leer última respuesta con la voz Orus, sección Memoria, e icono en pantalla de inicio (borrar el acceso viejo y volverlo a agregar).'),
 ('tasks', 'Revisar la quincena 1-15 de diciembre antes del martes 15 dic 2026 y generar el concentrado para Jessica Mer.'),
 ('tasks', 'Conseguir un plan o hosting antes de que se acabe el crédito de prueba de Railway (30 días o $5 desde el 3 dic 2026), para JM Crew Central y para la app de Mole.'),
 ('tasks', 'Limpiar los registros de prueba desordenados en JM Crew Central y volver a probar con selfies reales.'),
 ('tasks', 'Probar la lectura automática de número de medidor con una foto real en PROMADIS.'),
]

def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
 c.executescript('''CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, title TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT, agent TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, content TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, details TEXT, status TEXT DEFAULT 'pending', created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT, details TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
 CREATE TABLE IF NOT EXISTS auth_sessions(token TEXT PRIMARY KEY, expires TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS tts_cache(text_hash TEXT PRIMARY KEY, audio BLOB, created TEXT DEFAULT CURRENT_TIMESTAMP);''')
 c.commit()
 # Siembra inicial de memorias, solo una vez en una BD vacía.
 row=c.execute("SELECT value FROM settings WHERE key='memories_seeded'").fetchone()
 if not row:
  for cat, content in SEED_MEMORIES:
   c.execute('INSERT INTO memories(category,content) VALUES(?,?)',(cat,content))
  c.execute("INSERT INTO settings(key,value) VALUES('memories_seeded','1')")
  c.commit()
   # Segunda siembra: memorias hasta dic 2026, solo una vez (aunque la BD ya exista).
 row=c.execute("SELECT value FROM settings WHERE key='memories_seeded_v2'").fetchone()
 if not row:
  for cat, content in SEED_MEMORIES_V2:
   c.execute('INSERT INTO memories(category,content) VALUES(?,?)',(cat,content))
  c.execute("INSERT INTO settings(key,value) VALUES('memories_seeded_v2','1')")
  c.commit()
 row=c.execute("SELECT value FROM settings WHERE key='memories_seeded_v3'").fetchone()
 if not row:
  for cat, content in SEED_MEMORIES_V3:
   c.execute('INSERT INTO memories(category,content) VALUES(?,?)',(cat,content))
  c.execute("INSERT INTO settings(key,value) VALUES('memories_seeded_v3','1')")
  c.commit()
 return c

# ---------------------------------------------------------------- auth (una contraseña)
def _hash_password(pw):
 salt=secrets.token_hex(16)
 h=hashlib.pbkdf2_hmac('sha256', pw.encode(), bytes.fromhex(salt), 100_000).hex()
 return f'pbkdf2$100000${salt}${h}'

def _check_hash(pw, stored):
 try:
  _, iters, salt, h = stored.split('$')
  calc=hashlib.pbkdf2_hmac('sha256', pw.encode(), bytes.fromhex(salt), int(iters)).hex()
  return hmac.compare_digest(calc, h)
 except Exception:
  return False

def _stored_hash():
 c=connect()
 row=c.execute("SELECT value FROM settings WHERE key='password_hash'").fetchone()
 c.close()
 return row['value'] if row else None

def password_configured():
 return bool(ENV_PASSWORD) or _stored_hash() is not None

def verify_password(pw):
 if ENV_PASSWORD:
  return hmac.compare_digest(hashlib.sha256(pw.encode()).hexdigest(), hashlib.sha256(ENV_PASSWORD.encode()).hexdigest())
 stored=_stored_hash()
 return bool(stored) and _check_hash(pw, stored)

def _create_session():
 token=secrets.token_urlsafe(32)
 exp=(datetime.now(timezone.utc)+timedelta(days=SESSION_DAYS)).isoformat()
 c=connect()
 c.execute('DELETE FROM auth_sessions WHERE expires <= ?', (datetime.now(timezone.utc).isoformat(),))
 c.execute('INSERT INTO auth_sessions(token, expires) VALUES(?,?)', (token, exp))
 c.commit(); c.close()
 return token

def _set_session_cookie(request, response, token):
 response.set_cookie('mole_session', token, max_age=SESSION_DAYS*24*3600, httponly=True, samesite='lax', secure=request.url.scheme=='https', path='/')

def is_authenticated(request):
 token=request.cookies.get('mole_session')
 if not token: return False
 c=connect()
 row=c.execute('SELECT expires FROM auth_sessions WHERE token=?', (token,)).fetchone()
 if not row:
  c.close(); return False
 if row['expires'] <= datetime.now(timezone.utc).isoformat():
  c.execute('DELETE FROM auth_sessions WHERE token=?', (token,)); c.commit(); c.close(); return False
 c.close(); return True

PUBLIC_PATHS={'/login','/manifest.webmanifest','/sw.js','/assets/mole-mascot.png','/api/health','/api/auth/status','/api/auth/setup','/api/auth/login','/api/auth/logout'}
async def auth_middleware(request, call_next):
 if request.url.path in PUBLIC_PATHS:
  return await call_next(request)
 if not is_authenticated(request):
  if request.url.path.startswith('/api/'):
   return JSONResponse({'detail':'No autenticado'}, status_code=401)
  return RedirectResponse('/login', status_code=302)
 return await call_next(request)
app.add_middleware(BaseHTTPMiddleware, dispatch=auth_middleware)

class ChatIn(BaseModel):
 message: str = Field(min_length=1,max_length=12000)
 session_id: Optional[str] = None
 agent: str = 'general'
class TtsIn(BaseModel): text: str = Field(min_length=1,max_length=4000)
class MemoryIn(BaseModel): category: str = 'facts'; content: str = Field(min_length=1,max_length=4000)
class ApprovalIn(BaseModel): title: str = Field(min_length=1,max_length=200); details: str = Field(default='',max_length=4000)
class SetupIn(BaseModel): password: str = Field(min_length=8,max_length=200)
class LoginIn(BaseModel): password: str = Field(min_length=1,max_length=200)

@app.get('/api/health')
def health():
 return {'status':'ok','assistant':'Mole','version':'0.5.0','ai_configured':bool(API_KEY),'provider':'Google Gemini' if API_KEY else None,'model':MODEL if API_KEY else None,'database':'sqlite','features':{'chat':bool(API_KEY),'memory':True,'agents':True,'approvals':True,'voice':'gemini-tts' if API_KEY else 'browser-dependent','web_research':False,'external_actions':False}}

@app.get('/api/auth/status')
def auth_status(request: Request):
 connect()
 return {'setup_required': not password_configured(), 'authenticated': is_authenticated(request)}

@app.post('/api/auth/setup')
def auth_setup(x: SetupIn, request: Request):
 if password_configured():
  raise HTTPException(400,'La contraseña ya está configurada.')
 c=connect()
 c.execute("INSERT INTO settings(key, value) VALUES('password_hash',?)", (_hash_password(x.password),))
 c.commit(); c.close()
 r=JSONResponse({'ok':True})
 _set_session_cookie(request, r, _create_session())
 return r

@app.post('/api/auth/login')
def auth_login(x: LoginIn, request: Request):
 if not password_configured():
  raise HTTPException(400,'Aún no hay contraseña configurada.')
 if not verify_password(x.password):
  raise HTTPException(401,'Contraseña incorrecta')
 r=JSONResponse({'ok':True})
 _set_session_cookie(request, r, _create_session())
 return r

@app.post('/api/auth/logout')
def auth_logout(request: Request):
 token=request.cookies.get('mole_session')
 if token:
  c=connect(); c.execute('DELETE FROM auth_sessions WHERE token=?', (token,)); c.commit(); c.close()
 r=JSONResponse({'ok':True})
 r.delete_cookie('mole_session', path='/')
 return r

@app.post('/api/chat')
def chat(x:ChatIn):
 if not API_KEY: raise HTTPException(503,'Mole está instalado, pero falta configurar GEMINI_API_KEY en el servidor para activar respuestas de IA.')
 agent=x.agent if x.agent in AGENTS else 'general'; sid=x.session_id or str(uuid.uuid4())
 c=connect(); c.execute('INSERT OR IGNORE INTO sessions(id,title) VALUES(?,?)',(sid,x.message[:80])); c.execute('INSERT INTO messages(session_id,role,content,agent) VALUES(?,?,?,?)',(sid,'user',x.message,agent));
 mem=c.execute('SELECT category,content FROM memories ORDER BY updated DESC LIMIT 30').fetchall()
 hist=c.execute('SELECT role,content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 16',(sid,)).fetchall()[::-1]
 memory='\n'.join(f"[{m['category']}] {m['content']}" for m in mem)
 contents=[{'role':'user' if h['role']=='user' else 'model','parts':[{'text':h['content']}]} for h in hist]
 body={'system_instruction':{'parts':[{'text':SYSTEM+'\nModo actual: '+AGENTS[agent]+'\nMemoria relevante guardada:\n'+(memory or 'Sin recuerdos guardados.')} ]},'contents':contents,'generationConfig':{'temperature':0.7,'maxOutputTokens':2048}}
 req=urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':API_KEY},method='POST')
 try:
  with urllib.request.urlopen(req,timeout=60) as res: data=json.loads(res.read())
  reply=''.join(p.get('text','') for p in data['candidates'][0]['content']['parts']).strip()
  if not reply: raise ValueError('empty response')
 except urllib.error.HTTPError as e:
  c.close(); raise HTTPException(502,'El proveedor de IA rechazó la solicitud. Revisa modelo, clave y cuota en la configuración del proveedor.')
 except Exception:
  c.close(); raise HTTPException(502,'No fue posible obtener respuesta del proveedor de IA. Intenta nuevamente.')
 c.execute('INSERT INTO messages(session_id,role,content,agent) VALUES(?,?,?,?)',(sid,'assistant',reply,agent)); c.execute("UPDATE sessions SET updated=CURRENT_TIMESTAMP WHERE id=?",(sid,)); c.execute('INSERT INTO activity(action,details) VALUES(?,?)',('chat',f'Sesión {sid}; modo {agent}')); c.commit(); c.close()
 threading.Thread(target=_warm_tts, args=(reply,), daemon=True).start()
 return {'reply':reply,'session_id':sid,'agent':agent,'model':MODEL}
 
def _pcm_to_wav(pcm, rate=24000):
   # PCM 16-bit mono -> WAV (cabecera de 44 bytes).
 return struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36+len(pcm), b'WAVE', b'fmt ', 16, 1, 1, rate, rate*2, 2, 16, b'data', len(pcm)) + pcm
  
TTS_PROMPT = 'Lee esto en voz alta en español mexicano, voz grave y profunda, tono fresón, relajado, de compa fresa, claro y con flow, ritmo ágil y animado, con energía, sin arrastrar las palabras: '

def _gemini_tts_pcm(text):
    body = {'contents': [{'parts': [{'text': TTS_PROMPT + text}]}], 'generationConfig': {'responseModalities': ['AUDIO'], 'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': TTS_VOICE}}}}}
    req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODEL}:generateContent', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'x-goog-api-key': API_KEY}, method='POST')
    with urllib.request.urlopen(req, timeout=60) as res:
        data = json.loads(res.read())
    return base64.b64decode(data['candidates'][0]['content']['parts'][0]['inlineData']['data'])

def _tts_wav(text):
    # Voz con caché: el mismo texto no se vuelve a generar.
    key = hashlib.sha256(text.strip().encode()).hexdigest()
    c = connect()
    row = c.execute('SELECT audio FROM tts_cache WHERE text_hash=?', (key,)).fetchone()
    if row:
        c.close()
        return bytes(row['audio'])
    c.close()
    wav = _pcm_to_wav(_gemini_tts_pcm(text))
    c = connect()
    c.execute('INSERT OR REPLACE INTO tts_cache(text_hash, audio) VALUES(?,?)', (key, wav))
    c.commit()
    c.close()
    return wav

def _warm_tts(text):
    # Genera la voz en segundo plano, sin tumbar nada si falla.
    try:
        _tts_wav(text[:4000])
    except Exception:
        pass

@app.post('/api/tts')
def tts(x: TtsIn):
    if not API_KEY:
        raise HTTPException(503, 'Falta configurar GEMINI_API_KEY en el servidor para la voz de Mole.')
    try:
        wav = _tts_wav(x.text)
    except urllib.error.HTTPError:
        raise HTTPException(502, 'El proveedor de voz rechazó la solicitud. Revisa clave y cuota en la configuración del proveedor.')
    except Exception:
        raise HTTPException(502, 'No fue posible generar la voz. Intenta nuevamente.')
    return Response(content=wav, media_type='audio/wav')

@app.post('/api/chat-stream')
def chat_stream(x: ChatIn):
    # Respuesta por streaming (SSE): el texto sale palabra por palabra, como en WhatsApp.
    if not API_KEY:
        raise HTTPException(503, 'Mole está instalado, pero falta configurar GEMINI_API_KEY en el servidor para activar respuestas de IA.')
    agent = x.agent if x.agent in AGENTS else 'general'
    sid = x.session_id or str(uuid.uuid4())
    c = connect()
    c.execute('INSERT OR IGNORE INTO sessions(id,title) VALUES(?,?)', (sid, x.message[:80]))
    c.execute('INSERT INTO messages(session_id,role,content,agent) VALUES(?,?,?,?)', (sid, 'user', x.message, agent))
    mem = c.execute('SELECT category,content FROM memories ORDER BY updated DESC LIMIT 30').fetchall()
    hist = c.execute('SELECT role,content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 16', (sid,)).fetchall()[::-1]
    c.commit()
    c.close()
    memory = '\n'.join(f"[{m['category']}] {m['content']}" for m in mem)
    contents = [{'role': 'user' if h['role'] == 'user' else 'model', 'parts': [{'text': h['content']}]} for h in hist]
    body = {'system_instruction': {'parts': [{'text': SYSTEM + '\nModo actual: ' + AGENTS[agent] + '\nMemoria relevante guardada:\n' + (memory or 'Sin recuerdos guardados.')} ]}, 'contents': contents, 'generationConfig': {'temperature': 0.7, 'maxOutputTokens': 2048}}
    req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:streamGenerateContent?alt=sse', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'x-goog-api-key': API_KEY}, method='POST')
    def gen():
        full = []
        try:
            with urllib.request.urlopen(req, timeout=90) as res:
                for raw in res:
                    line = raw.decode('utf-8', 'ignore').strip()
                    if not line.startswith('data:'):
                        continue
                    payload = line[5:].strip()
                    if not payload:
                        continue
                    try:
                        chunk = json.loads(payload)
                    except Exception:
                        continue
                    try:
                        text = ''.join(p.get('text', '') for p in chunk['candidates'][0]['content']['parts'])
                    except Exception:
                        text = ''
                    if text:
                        full.append(text)
                        yield f"data: {json.dumps({'text': text})}\n\n"
        except urllib.error.HTTPError:
            yield f"data: {json.dumps({'error': 'El proveedor de IA rechazó la solicitud.'})}\n\n"
            return
        except Exception:
            yield f"data: {json.dumps({'error': 'No fue posible obtener respuesta del proveedor de IA.'})}\n\n"
            return
        reply = ''.join(full).strip()
        if reply:
            cc = connect()
            cc.execute('INSERT INTO messages(session_id,role,content,agent) VALUES(?,?,?,?)', (sid, 'assistant', reply, agent))
            cc.execute("UPDATE sessions SET updated=CURRENT_TIMESTAMP WHERE id=?", (sid,))
            cc.execute('INSERT INTO activity(action,details) VALUES(?,?)', ('chat', f'Sesión {sid}; modo {agent}'))
            cc.commit()
            cc.close()
            threading.Thread(target=_warm_tts, args=(reply,), daemon=True).start()
        yield f"data: {json.dumps({'done': True, 'session_id': sid, 'agent': agent, 'model': MODEL})}\n\n"
    return StreamingResponse(gen(), media_type='text/event-stream')

@app.get('/api/sessions')
def sessions():
 c=connect(); rows=[dict(r) for r in c.execute('SELECT id,title,created,updated FROM sessions ORDER BY updated DESC LIMIT 50')]; c.close(); return rows
@app.get('/api/sessions/{sid}')
def session(sid:str):
 c=connect(); rows=[dict(r) for r in c.execute('SELECT role,content,agent,created FROM messages WHERE session_id=? ORDER BY id',(sid,))]; c.close(); return rows
@app.get('/api/memories')
def memories():
 c=connect(); rows=[dict(r) for r in c.execute('SELECT * FROM memories ORDER BY updated DESC')]; c.close(); return rows
@app.post('/api/memories')
def add_memory(x:MemoryIn):
 if x.category not in ['preferences','projects','goals','facts','tasks']: raise HTTPException(400,'Categoría no válida')
 c=connect(); cur=c.execute('INSERT INTO memories(category,content) VALUES(?,?)',(x.category,x.content)); c.execute('INSERT INTO activity(action,details) VALUES(?,?)',('memory_add',x.category)); c.commit(); row=dict(c.execute('SELECT * FROM memories WHERE id=?',(cur.lastrowid,)).fetchone()); c.close(); return row
@app.delete('/api/memories/{mid}')
def delete_memory(mid:int):
 c=connect(); c.execute('DELETE FROM memories WHERE id=?',(mid,)); c.execute('INSERT INTO activity(action,details) VALUES(?,?)',('memory_delete',str(mid))); c.commit(); c.close(); return {'ok':True}
@app.get('/api/export')
def export():
 c=connect(); out={t:[dict(r) for r in c.execute(f'SELECT * FROM {t}')] for t in ['sessions','messages','memories','approvals','activity']}; c.close(); return out
@app.get('/api/approvals')
def approvals():
 c=connect(); rows=[dict(r) for r in c.execute('SELECT * FROM approvals ORDER BY created DESC')]; c.close(); return rows
@app.post('/api/approvals')
def add_approval(x:ApprovalIn):
 c=connect(); cur=c.execute('INSERT INTO approvals(title,details) VALUES(?,?)',(x.title,x.details)); c.execute('INSERT INTO activity(action,details) VALUES(?,?)',('approval_created',x.title)); c.commit(); row=dict(c.execute('SELECT * FROM approvals WHERE id=?',(cur.lastrowid,)).fetchone()); c.close(); return row
@app.patch('/api/approvals/{aid}')
def update_approval(aid:int,status:str):
 if status not in ['approved','rejected','pending']: raise HTTPException(400,'Estado inválido')
 c=connect(); c.execute('UPDATE approvals SET status=?,updated=CURRENT_TIMESTAMP WHERE id=?',(status,aid)); c.execute('INSERT INTO activity(action,details) VALUES(?,?)',('approval_'+status,str(aid))); c.commit(); c.close(); return {'ok':True}
@app.get('/api/activity')
def activity():
 c=connect(); rows=[dict(r) for r in c.execute('SELECT * FROM activity ORDER BY id DESC LIMIT 100')]; c.close(); return rows
@app.get('/login')
def login_page(): return FileResponse(ROOT/'frontend'/'login.html')
@app.get('/')
def home(): return FileResponse(ROOT/'frontend'/'index.html')
app.mount('/assets',StaticFiles(directory=ROOT/'frontend'/'assets'),name='assets')
@app.get('/manifest.webmanifest')
def manifest(): return FileResponse(ROOT/'frontend'/'manifest.webmanifest',media_type='application/manifest+json')
@app.get('/sw.js')
def sw(): return FileResponse(ROOT/'frontend'/'sw.js',media_type='application/javascript')
