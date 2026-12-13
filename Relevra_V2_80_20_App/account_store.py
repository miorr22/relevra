"""Local accounts + aggregate-only analytics. Never persist resumes, JDs or evidence."""
import hashlib,io,os,re,secrets,sqlite3,time
from contextlib import contextmanager
from pathlib import Path
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError,InvalidHashError
from PIL import Image

ROOT=Path(__file__).resolve().parent
PH=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
DUMMY=PH.hash(secrets.token_urlsafe(24))
AVATARS=('Mint','Orbit','Coral','Indigo','Sunrise','Slate')

class AccountError(ValueError):pass

def email_key(value):
    value=value.strip().lower()
    if len(value)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value):raise AccountError('email')
    return value

class Store:
    def __init__(self,path=None):
        self.path=Path(path) if path else Path(os.environ.get('RELEVRA_DATA_DIR',str(ROOT/'data')))/'relevra.sqlite3'
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT,google_subject TEXT UNIQUE,language TEXT NOT NULL DEFAULT 'EN',avatar TEXT NOT NULL DEFAULT 'Mint',photo BLOB,created_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY,failures INTEGER NOT NULL,locked_until REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,ts REAL NOT NULL,kind TEXT NOT NULL,method TEXT NOT NULL,language TEXT NOT NULL,status TEXT NOT NULL,duration REAL NOT NULL,prediction TEXT,error_code TEXT);
            CREATE INDEX IF NOT EXISTS event_time ON events(ts);
            ''')
        try:os.chmod(self.path,0o600)
        except OSError:pass
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=20);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
        try:
            yield c;c.commit()
        finally:c.close()
    def user(self,uid):
        with self.db() as c:r=c.execute('SELECT id,name,email,language,avatar,photo,created_at FROM users WHERE id=?',(uid,)).fetchone()
        return dict(r) if r else None
    def signup(self,name,email,password):
        email=email_key(email);name=name.strip()
        if not 2<=len(name)<=80:raise AccountError('name')
        if not 12<=len(password)<=128:raise AccountError('password')
        encoded=PH.hash(password)
        try:
            with self.db() as c:
                cur=c.execute('INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)',(name,email,encoded,time.time()));uid=cur.lastrowid
        except sqlite3.IntegrityError:raise AccountError('account_exists')
        return self.user(uid)
    def login(self,email,password):
        try:email=email_key(email)
        except AccountError:raise AccountError('credentials')
        if len(password)>128:raise AccountError('credentials')
        key=hashlib.sha256(email.encode()).hexdigest();now=time.time()
        with self.db() as c:
            attempt=c.execute('SELECT * FROM attempts WHERE key=?',(key,)).fetchone()
            if attempt and attempt['locked_until']>now:raise AccountError('locked')
            row=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        try:valid=PH.verify(row['password_hash'] if row and row['password_hash'] else DUMMY,password)
        except (VerifyMismatchError,InvalidHashError):valid=False
        if not valid:
            with self.db() as c:
                previous=c.execute('SELECT * FROM attempts WHERE key=?',(key,)).fetchone()
                n=(previous['failures'] if previous and not (previous['locked_until'] and previous['locked_until']<=now) else 0)+1
                c.execute('INSERT OR REPLACE INTO attempts VALUES(?,?,?)',(key,n,now+600 if n>=5 else 0))
            raise AccountError('credentials')
        with self.db() as c:
            c.execute('DELETE FROM attempts WHERE key=?',(key,))
            if PH.check_needs_rehash(row['password_hash']):c.execute('UPDATE users SET password_hash=? WHERE id=?',(PH.hash(password),row['id']))
        return self.user(row['id'])
    def google(self,claims):
        if claims.get('iss') not in ('https://accounts.google.com','accounts.google.com') or claims.get('email_verified') is not True or not claims.get('sub'):raise AccountError('google_identity')
        email=email_key(claims.get('email',''));subject=claims['sub']
        with self.db() as c:
            row=c.execute('SELECT id FROM users WHERE google_subject=?',(subject,)).fetchone()
            if row:return self.user(row['id'])
            # Do not silently link a password account by matching email.
            if c.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():raise AccountError('google_conflict')
            cur=c.execute('INSERT INTO users(name,email,google_subject,created_at) VALUES(?,?,?,?)',(str(claims.get('name') or email.split('@')[0])[:80],email,subject,time.time()));uid=cur.lastrowid
        return self.user(uid)
    def profile(self,uid,name,language,avatar,photo=None,remove_photo=False):
        if not 2<=len(name.strip())<=80:raise AccountError('name')
        if language not in ('EN','BM') or avatar not in AVATARS:raise AccountError('profile')
        with self.db() as c:
            c.execute('UPDATE users SET name=?,language=?,avatar=? WHERE id=?',(name.strip(),language,avatar,uid))
            if photo is not None or remove_photo:c.execute('UPDATE users SET photo=? WHERE id=?',(photo,uid))
    def event(self,uid,kind,method='none',language='EN',status='success',duration=0,prediction=None,error_code=None):
        if kind not in ('login','screen','rank'):raise ValueError('event kind')
        if method not in ('none','PDF','DOCX','text'):raise ValueError('input method')
        if language not in ('EN','BM') or status not in ('success','failed'):raise ValueError('event fields')
        if prediction not in (None,'MATCH','NOT MATCH'):raise ValueError('prediction')
        if error_code not in (None,'validation','document','engine'):raise ValueError('error code')
        with self.db() as c:c.execute('INSERT INTO events(user_id,ts,kind,method,language,status,duration,prediction,error_code) VALUES(?,?,?,?,?,?,?,?,?)',(uid,time.time(),kind,method,language,status,max(0,float(duration)),prediction,error_code))
    def analytics(self,start,end):
        # No account identifiers, emails, filenames, texts, scores or per-event rows leave here.
        with self.db() as c:
            count=c.execute('SELECT COUNT(*) FROM users').fetchone()[0]
            totals=dict(c.execute('''SELECT COUNT(DISTINCT user_id) active_users,COUNT(*) events,
              SUM(CASE WHEN kind IN ('screen','rank') THEN 1 ELSE 0 END) requests,
              SUM(CASE WHEN kind IN ('screen','rank') AND status='success' THEN 1 ELSE 0 END) successes,
              SUM(CASE WHEN kind IN ('screen','rank') AND status='failed' THEN 1 ELSE 0 END) failures,
              AVG(CASE WHEN kind IN ('screen','rank') AND status='success' THEN duration END) mean_duration
              FROM events WHERE ts>=? AND ts<?''',(start,end)).fetchone())
            # Group in Malaysia time with a fixed UTC+8 offset.
            daily=[dict(r) for r in c.execute("SELECT date(ts+28800,'unixepoch') day, COUNT(*) requests FROM events WHERE ts>=? AND ts<? AND kind IN ('screen','rank') GROUP BY day ORDER BY day",(start,end))]
            groups={}
            for field in ('kind','method','language','prediction','error_code'):
                groups[field]=[dict(r) for r in c.execute(f"SELECT {field} category,COUNT(*) count FROM events WHERE ts>=? AND ts<? AND kind IN ('screen','rank') AND {field} IS NOT NULL GROUP BY {field}",(start,end))]
        return dict(accounts=count,totals=totals,daily=daily,groups=groups)

def safe_photo(data):
    if len(data)>5*1024*1024:raise AccountError('photo')
    try:
        img=Image.open(io.BytesIO(data))
        if img.format not in ('JPEG','PNG','WEBP') or img.width*img.height>16000000:raise AccountError('photo')
        img.load();img=img.convert('RGB');img.thumbnail((320,320));out=io.BytesIO();img.save(out,format='JPEG',quality=85);return out.getvalue()
    except Exception:raise AccountError('photo')
