import base64, hashlib, hmac, os, secrets, sqlite3, struct, uuid, json, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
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
app = FastAPI(title='Mole', version='0.4.0')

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

def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
 c.executescript('''CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, title TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT, agent TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, content TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, details TEXT, status TEXT DEFAULT 'pending', created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT, details TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
 CREATE TABLE IF NOT EXISTS auth_sessions(token TEXT PRIMARY KEY, expires TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);''')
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
 return {'status':'ok','assistant':'Mole','version':'0.4.0','ai_configured':bool(API_KEY),'provider':'Google Gemini' if API_KEY else None,'model':MODEL if API_KEY else None,'database':'sqlite','features':{'chat':bool(API_KEY),'memory':True,'agents':True,'approvals':True,'voice':'gemini-tts' if API_KEY else 'browser-dependent','web_research':False,'external_actions':False}}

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
 return {'reply':reply,'session_id':sid,'agent':agent,'model':MODEL}
 
 def _pcm_to_wav(pcm, rate=24000):
   # PCM 16-bit mono -> WAV (cabecera de 44 bytes).
   return struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36+len(pcm), b'WAVE', b'fmt ', 16, 1, 1, rate, rate*2, 2, 16, b'data', len(pcm)) + pcm
  
  @app.post('/api/tts')
def tts(x: TtsIn):
  if not API_KEY: raise HTTPException(503,'Falta configurar GEMINI_API_KEY en el servidor para la voz de Mole.')
    body={'contents':[{'parts':[{'text':'Lee esto en voz alta en español mexicano, voz grave y profunda, tono fresón, relajado, de compa fresa, claro y con flow, ritmo ágil y animado, con energía, sin arrastrar las palabras: '+x.text}]}],'generationConfig':{'responseModalities':['AUDIO'],'speechConfig':{'voiceConfig':{'prebuiltVoiceConfig':{'voiceName':TTS_VOICE}}}}}
 req=urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODEL}:generateContent',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':API_KEY},method='POST')
 try:
    with urllib.request.urlopen(req,timeout=60) as res: data=json.loads(res.read())
       pcm=base64.b64decode(data['candidates'][0]['content']['parts'][0]['inlineData']['data'])
except urllib.error.HTTPError:
  raise HTTPException(502,'El proveedor de voz rechazó la solicitud. Revisa clave y cuota en la configuración del proveedor.')
except Exception:
  raise HTTPException(502,'No fue posible generar la voz. Intenta nuevamente.')
 return Response(content=_pcm_to_wav(pcm), media_type='audio/wav')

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
