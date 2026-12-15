"""One local FastAPI origin serving a React build and the evaluated V2 ML backend."""
import base64,hashlib,io,json,os,secrets,time,tomllib
from contextlib import asynccontextmanager
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
from threading import Lock
import pandas as pd
from fastapi import FastAPI,Request,Response,HTTPException,UploadFile,File,Form,Depends
from fastapi.responses import FileResponse,RedirectResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from starlette.middleware.sessions import SessionMiddleware
from starlette.concurrency import run_in_threadpool
from account_store import Store,AccountError,AVATARS,safe_photo
from matcher_service import MatcherService,validate_text,InputError,rank,is_match
from document_text import uploaded_text
from feedback import skill_suggestion,evidence_display_row
from subscription_store import SubscriptionStore,PlanLimit,LIMITS,PRICE_RM
HERE=Path(__file__).resolve().parent;TZ=timezone(timedelta(hours=8));MAX_FILE=10*1024*1024
COOKIE='relevra_v2_session'
GUEST_COOKIE='relevra_guest_session'
GUEST_AGE=62*24*3600

def normalize_result(r,language):
 out={k:v for k,v in r.items() if k!='skill_evidence'};out['prediction']='MATCH' if is_match(r['match_probability']) else 'NOT_MATCH'
 items=[]
 for item in r.get('skill_evidence',[]):
  row=evidence_display_row(item);row['states']=item['evidence_states'];row['suggestion']=skill_suggestion(item)
  if True:
   states=set(item['evidence_states']);skill=item['skill'].replace('_',' ')
   detail={'python':'Terangkan aplikasi atau skrip, sumbangan sendiri dan hasil sebenar.','sql':'Terangkan query, tugas pangkalan data dan hasil yang direkodkan.','git':'Terangkan penggunaan commit, branch atau semakan kod dalam projek.','software_testing':'Terangkan fungsi diuji, kaedah ujian dan pepijat ditemui.'}.get(item['skill'],'Terangkan tugas melibatkan '+skill+', sumbangan sendiri dan hasil yang boleh disokong.')
   if 'affirmative' in states and states&{'negative','limited','aspirational'}:lead='Jelaskan kenyataan bercanggah dan tahap kemahiran semasa.'
   elif 'negative' in states:lead='Semak konteks negatif. Jangan dakwa pengalaman yang belum dimiliki.'
   elif 'affirmative' in states:lead='Kukuhkan contoh penggunaan yang dikesan.'
   elif 'aspirational' in states:lead='Bezakan minat atau pembelajaran daripada pengalaman praktikal.'
   elif 'limited' in states:lead='Nyatakan tahap dan skop sebenar pengalaman anda.'
   elif 'mention_only' in states:lead='Tambah contoh penggunaan sebenar jika anda memilikinya.'
   else:lead='Tambah kemahiran ini hanya jika ia benar-benar mencerminkan pengalaman anda.'
   row['suggestion_bm']=lead+' '+detail
  items.append(row)
 out['evidence']=items;return out

class Credentials(BaseModel):
 email:str=Field(max_length=254);password:str=Field(max_length=128)
class Registration(Credentials):name:str=Field(min_length=2,max_length=80)
class TextPair(BaseModel):
 resume:str=Field(max_length=120000);jd:str=Field(max_length=120000);language:str='EN'

def create_app(store=None,matcher=None,google_config=None,*,registration_available=True):
 db=store or Store();plans=SubscriptionStore(db);engine=matcher or MatcherService();config_path=HERE/'google_config.toml';cfg={}
 if google_config is not None:cfg=google_config
 elif config_path.exists():cfg=tomllib.loads(config_path.read_text(encoding='utf-8')).get('google',{})
 ready=bool(cfg.get('client_id') and cfg.get('client_secret') and cfg.get('redirect_uri'))
 with db.db() as c:c.executescript('CREATE TABLE IF NOT EXISTS web_sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,csrf TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL);')
 secret=secrets.token_urlsafe(48)
 if ready:
  secret_path=db.path.parent/'web_session_secret';secret_lock=Lock()
  with secret_lock:
   if not secret_path.exists():
    with open(secret_path,'x',encoding='utf-8') as f:f.write(secret)
    try:os.chmod(secret_path,0o600)
    except OSError:pass
   secret=secret_path.read_text()
 @asynccontextmanager
 async def lifespan(app):
  try:
   yield
  finally:
   await run_in_threadpool(db.close)
 app=FastAPI(title='Relevra local API',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
 app.add_middleware(SessionMiddleware,secret_key=secret,session_cookie='relevra_oidc_state',max_age=600,same_site='lax',https_only=False)
 app.state.store=db;app.state.matcher=engine;app.state.plans=plans
 def digest(token):return hashlib.sha256(token.encode()).hexdigest()
 def get_session(req):
  token=req.cookies.get(COOKIE)
  if not token:return None
  with db.db() as c:
   row=c.execute('SELECT * FROM web_sessions WHERE token_hash=? AND expires>?',(digest(token),time.time())).fetchone()
  return dict(row) if row else None
 def auth(req:Request):
  session=get_session(req)
  if not session or not db.user(session['user_id']):raise HTTPException(401,'login_required')
  if req.method not in ('GET','HEAD') and not secrets.compare_digest(req.headers.get('x-csrf-token',''),session['csrf']):raise HTTPException(403,'session_expired')
  return session
 def get_guest(req):
  token=req.cookies.get(GUEST_COOKIE)
  if not token:return None
  key=digest(token)
  with db.db() as c:
   row=c.execute('SELECT csrf FROM guest_sessions WHERE token_hash=? AND expires>?',(key,time.time())).fetchone()
  return {'user_id':None,'guest_id':key,'csrf':row['csrf']} if row else None
 def workflow_session(req:Request):
  session=get_session(req) or get_guest(req)
  if not session:raise HTTPException(401,'session_expired')
  if req.method not in ('GET','HEAD') and not secrets.compare_digest(req.headers.get('x-csrf-token',''),session['csrf']):
   raise HTTPException(403,'session_expired')
  return session
 def establish_guest(req,response):
  guest=get_guest(req)
  if guest:return guest['csrf']
  token=secrets.token_urlsafe(40);csrf=secrets.token_urlsafe(32);now=time.time()
  with db.db() as c:
   c.execute('DELETE FROM guest_sessions WHERE expires<=?',(now,))
   c.execute('INSERT INTO guest_sessions VALUES(?,?,?)',(digest(token),csrf,now+GUEST_AGE))
  response.set_cookie(GUEST_COOKIE,token,max_age=GUEST_AGE,httponly=True,samesite='lax',secure=req.url.scheme=='https',path='/')
  return csrf
 def public_user(user):
  out={k:v for k,v in user.items() if k not in ('photo','created_at','id')};out['photo']='data:image/jpeg;base64,'+base64.b64encode(user['photo']).decode() if user['photo'] else None
  return out
 def establish(user,response,req):
  old=req.cookies.get(COOKIE);token=secrets.token_urlsafe(40);csrf=secrets.token_urlsafe(32)
  with db.db() as c:
   c.execute('DELETE FROM web_sessions WHERE expires<=?',(time.time(),))
   if old:c.execute('DELETE FROM web_sessions WHERE token_hash=?',(digest(old),))
   c.execute('INSERT INTO web_sessions VALUES(?,?,?,?)',(digest(token),user['id'],csrf,time.time()+8*3600))
  response.set_cookie(COOKIE,token,max_age=8*3600,httponly=True,samesite='lax',secure=req.url.scheme=='https',path='/')
  db.event(user['id'],'login',language=user['language']);return dict(user=public_user(user),csrf=csrf)
 @app.middleware('http')
 async def safety(req,call_next):
  length=req.headers.get('content-length','0')
  if length.isdigit() and int(length)>205*1024*1024:return JSONResponse({'detail':'request_too_large'},status_code=413)
  origin=req.headers.get('origin')
  if req.method not in ('GET','HEAD','OPTIONS') and origin and origin.rstrip('/')!=str(req.base_url).rstrip('/'):
   return JSONResponse({'detail':'origin_not_allowed'},status_code=403)
  response=await call_next(req)
  response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='same-origin';response.headers['X-Frame-Options']='DENY'
  if req.url.path.startswith('/api/'):response.headers['Cache-Control']='no-store'
  return response
 @app.exception_handler(PlanLimit)
 async def plan_limit(req,exc):return JSONResponse({'detail':exc.detail},status_code=402)
 @app.exception_handler(AccountError)
 async def account_error(req,exc):return JSONResponse({'detail':str(exc)},status_code=400)
 @app.get('/api/health')
 def health():return dict(status='ready',model_loaded=engine.model is not None,google_enabled=ready,registration_available=registration_available,version='dataset-v2-80-20')
 @app.get('/api/auth/me')
 def me(req:Request,response:Response):
  s=get_session(req)
  return dict(user=public_user(db.user(s['user_id'])) if s else None,csrf=s['csrf'] if s else establish_guest(req,response),google_enabled=ready)
 @app.get('/api/plans')
 def plan_options():return dict(demo=True,currency='MYR',monthly_price=PRICE_RM,free_limits=LIMITS,batch_max_resumes=20)
 @app.get('/api/subscription')
 def subscription(s=Depends(workflow_session)):
  guest_id=s.get('guest_id')
  return plans.snapshot(guest_id or s['user_id'],bool(guest_id))
 @app.post('/api/subscription/demo')
 def activate_demo(body:dict,s=Depends(auth)):
  if body.get('confirmed') is not True:raise HTTPException(422,'demo_confirmation_required')
  try:return plans.activate_demo(s['user_id'])
  except ValueError:raise HTTPException(409,'demo_expired')
 @app.post('/api/subscription/cancel')
 def cancel_demo(s=Depends(auth)):return plans.cancel_demo(s['user_id'])
 @app.post('/api/auth/register')
 def register(body:Registration,req:Request,response:Response):
  if not registration_available:raise HTTPException(503,'registration_storage_unavailable')
  return establish(db.signup(body.name,body.email,body.password),response,req)
 @app.post('/api/auth/login')
 def login(body:Credentials,req:Request,response:Response):return establish(db.login(body.email,body.password),response,req)
 @app.post('/api/auth/logout')
 def logout(req:Request,response:Response,s=Depends(auth)):
  with db.db() as c:c.execute('DELETE FROM web_sessions WHERE token_hash=?',(s['token_hash'],))
  req.session.clear();response.delete_cookie(COOKIE,path='/');return dict(ok=True)
 if ready:
  from authlib.integrations.starlette_client import OAuth
  oauth=OAuth();oauth.register(name='google',client_id=cfg['client_id'],client_secret=cfg['client_secret'],server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',client_kwargs={'scope':'openid email profile'})
 @app.get('/api/auth/google')
 async def google_start(req:Request):
  if not ready:raise HTTPException(503,'google_not_configured')
  return await oauth.google.authorize_redirect(req,cfg['redirect_uri'])
 @app.get('/api/auth/google/callback')
 async def google_callback(req:Request):
  if not ready:return RedirectResponse('/?auth_error=google_not_configured',status_code=303)
  try:
   token=await oauth.google.authorize_access_token(req);claims=token.get('userinfo',{});user=db.google(dict(claims));response=RedirectResponse('/?signed_in=1',status_code=303);establish(user,response,req);req.session.clear();return response
  except AccountError as e:return RedirectResponse('/?auth_error='+str(e),status_code=303)
  except Exception:
   req.session.clear();return RedirectResponse('/?auth_error=google_failed',status_code=303)
 @app.post('/api/profile')
 async def profile(name:str=Form(...),language:str=Form('EN'),avatar:str=Form('Mint'),remove_photo:bool=Form(False),photo:UploadFile|None=File(None),s=Depends(auth)):
  data=None
  if photo and not remove_photo:
   raw=await photo.read(5*1024*1024+1);await photo.close();data=safe_photo(raw)
  db.profile(s['user_id'],name,language,avatar,data,remove_photo);return dict(user=public_user(db.user(s['user_id'])))
 def lang(value):
  if value not in ('EN','BM'):raise HTTPException(422,'language')
  return value
 async def parse_upload(file):
  raw=await file.read(MAX_FILE+1);await file.close()
  if len(raw)>MAX_FILE:raise InputError('file_size')
  if not file.filename or not file.filename.lower().endswith(('.pdf','.docx')):raise InputError('file_type')
  class Upload:
   name=file.filename
   def getvalue(self):return raw
  return await run_in_threadpool(uploaded_text,Upload())
 async def analyze(uid,resume,jd,language,kind,method):
  start=time.perf_counter()
  try:
   validate_text(resume,'resume');validate_text(jd,'jd');r=await run_in_threadpool(engine.predict,resume,jd)
   await run_in_threadpool(db.event,uid,kind,method,language,duration=time.perf_counter()-start,prediction='MATCH' if is_match(r['match_probability']) else 'NOT MATCH')
   return normalize_result(r,language)
  except InputError as e:
   await run_in_threadpool(db.event,uid,kind,method,language,status='failed',duration=time.perf_counter()-start,error_code='validation');raise HTTPException(422,'incomplete_'+str(e))
  except Exception as e:
   print('Relevra inference error:',type(e).__name__,flush=True)
   await run_in_threadpool(db.event,uid,kind,method,language,status='failed',duration=time.perf_counter()-start,error_code='engine');raise HTTPException(503,'backend_unavailable')
 async def screen(session,resume,jd,language,method):
  guest_id=session.get('guest_id');uid=session['user_id']
  token=await run_in_threadpool(plans.reserve,guest_id or uid,'screen',bool(guest_id))
  completed=False
  try:
   result=await analyze(uid,resume,jd,language,'screen',method)
   completed=True
   return result
  finally:
   await run_in_threadpool(plans.finish,token,completed,bool(guest_id))
 @app.post('/api/screen/text')
 async def screen_text(body:TextPair,s=Depends(workflow_session)):
  return await screen(s,body.resume,body.jd,lang(body.language),'text')
 @app.post('/api/screen/file')
 async def screen_file(jd:str=Form(...),language:str=Form('EN'),resume:UploadFile=File(...),s=Depends(workflow_session)):
  language=lang(language);method='PDF' if (resume.filename or '').lower().endswith('.pdf') else 'DOCX'
  try:text=await parse_upload(resume)
  except Exception:
   await run_in_threadpool(db.event,s['user_id'],'screen',method,language,status='failed',error_code='document');raise HTTPException(422,'unreadable_file')
  return await screen(s,text,jd,language,method)
 @app.post('/api/rank')
 async def rank_candidates(jd:str=Form(...),language:str=Form('EN'),resumes:list[UploadFile]=File(...),s=Depends(workflow_session)):
  language=lang(language)
  if not 1<=len(resumes)<=20:raise HTTPException(422,'batch_limit')
  try:validate_text(jd,'jd')
  except InputError:raise HTTPException(422,'incomplete_jd')
  guest_id=s.get('guest_id')
  quota_token=await run_in_threadpool(plans.reserve,guest_id or s['user_id'],'rank',bool(guest_id));completed=False
  try:
   rows=[];errors=[]
   for index,file in enumerate(resumes):
    name=Path(file.filename or 'Resume').stem;method='PDF' if (file.filename or '').lower().endswith('.pdf') else 'DOCX'
    try:text=await parse_upload(file)
    except Exception:
     await run_in_threadpool(db.event,s['user_id'],'rank',method,language,status='failed',error_code='document');errors.append(dict(name=name,code='unreadable_file'));continue
    try:r=await analyze(s['user_id'],text,jd,language,'rank',method);rows.append(dict(r,name=name,source_index=index))
    except HTTPException as e:errors.append(dict(name=name,code=e.detail))
   completed=bool(rows)
   return dict(results=rank(rows),errors=errors)
  finally:await run_in_threadpool(plans.finish,quota_token,completed,bool(guest_id))
 @app.get('/api/evaluation')
 def evaluation(s=Depends(auth)):
  directory=HERE/'evaluation';manifest=json.loads((directory/'sources.json').read_text())
  for name,expected in manifest.items():
   if hashlib.sha256((directory/name).read_bytes()).hexdigest()!=expected:raise HTTPException(503,'evaluation_changed')
  return {split: json.loads(pd.read_csv(directory / f'{split}_comparison.csv').to_json(orient='records'))
          for split in ('test', 'reviewed')}
 @app.get('/api/usage')
 def usage(start:date,end:date,s=Depends(auth)):
  if end<start or (end-start).days>366:raise HTTPException(422,'date_range')
  a=datetime.combine(start,datetime.min.time(),TZ).timestamp();b=datetime.combine(end+timedelta(days=1),datetime.min.time(),TZ).timestamp();out=db.analytics(a,b);lookup={r['day']:r['requests'] for r in out['daily']};out['daily']=[dict(day=(start+timedelta(days=i)).isoformat(),requests=lookup.get((start+timedelta(days=i)).isoformat(),0)) for i in range((end-start).days+1)]
  return out
 if (HERE/'dist'/'assets').exists():app.mount('/assets',StaticFiles(directory=HERE/'dist'/'assets'),name='assets')
 if (HERE/'dist'/'media').exists():app.mount('/media',StaticFiles(directory=HERE/'dist'/'media'),name='media')
 @app.get('/mark.svg')
 def mark():return FileResponse(HERE/'dist'/'mark.svg',media_type='image/svg+xml')
 @app.get('/')
 def index():
  if not (HERE/'dist'/'index.html').exists():raise HTTPException(503,'frontend_build_missing')
  return FileResponse(HERE/'dist'/'index.html',headers={'Cache-Control':'no-cache'})
 return app

def get_app():return create_app()
