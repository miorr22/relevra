"""Local FYP subscription DEMO: no payments, cards, invoices or automatic billing.
Only account IDs, request counters and plan metadata are persisted here.
"""
import secrets,time
from datetime import datetime,timedelta,timezone
from contextlib import contextmanager

TZ=timezone(timedelta(hours=8))
LIMITS={'screen':5,'rank':3}
PRICE_RM='19.90'

class PlanLimit(Exception):
    def __init__(self,detail):self.detail=detail

class SubscriptionStore:
    def __init__(self,store,clock=time.time):
        self.store=store;self.clock=clock
        with store.db() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS demo_subscriptions(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,expires_at DOUBLE PRECISION NOT NULL,updated_at DOUBLE PRECISION NOT NULL);
            CREATE TABLE IF NOT EXISTS plan_requests(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,period TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL);
            CREATE INDEX IF NOT EXISTS plan_request_count ON plan_requests(user_id,period,kind,status);
            CREATE TABLE IF NOT EXISTS guest_sessions(token_hash TEXT PRIMARY KEY,csrf TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL);
            CREATE INDEX IF NOT EXISTS guest_session_expiry ON guest_sessions(expires);
            CREATE TABLE IF NOT EXISTS guest_plan_requests(token TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES guest_sessions(token_hash) ON DELETE CASCADE,period TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL);
            CREATE INDEX IF NOT EXISTS guest_plan_request_count ON guest_plan_requests(user_id,period,kind,status);
            ''')
    def period(self):
        now=datetime.fromtimestamp(self.clock(),TZ)
        next_month=(now.replace(day=1)+timedelta(days=32)).replace(day=1,hour=0,minute=0,second=0,microsecond=0)
        return now.strftime('%Y-%m'),next_month.isoformat()
    def _snapshot(self,c,uid,guest=False):
        period,reset=self.period();now=self.clock()
        sub=None if guest else c.execute('SELECT expires_at FROM demo_subscriptions WHERE user_id=?',(uid,)).fetchone()
        table='guest_plan_requests' if guest else 'plan_requests'
        active=bool(sub and sub['expires_at']>now)
        counters={}
        for kind,limit in LIMITS.items():
            used=c.execute(f"SELECT COUNT(*) AS total FROM {table} WHERE user_id=? AND period=? AND kind=? AND (status='success' OR (status='pending' AND created_at>?))",(uid,period,kind,now-1800)).fetchone()['total']
            counters[kind]={'used':used,'limit':None if active else limit,'remaining':None if active else max(0,limit-used)}
        return {'plan':'pro' if active else 'free','demo':True,'currency':'MYR','monthly_price':PRICE_RM,'period':period,'resets_at':reset,'expires_at':datetime.fromtimestamp(sub['expires_at'],TZ).isoformat() if active else None,'usage':counters,'batch_max_resumes':20}
    def snapshot(self,uid,guest=False):
        with self.store.db() as c:return self._snapshot(c,uid,guest)
    def activate_demo(self,uid):
        now=self.clock()
        # Thirty-day demo once per account. Repeated activation cannot extend it.
        with self.store.db() as c:
            self.store.lock_account(c, uid)
            row=c.execute('SELECT expires_at FROM demo_subscriptions WHERE user_id=?',(uid,)).fetchone()
            if row and row['expires_at']<=now:raise ValueError('demo_expired')
            if not row:c.execute('INSERT INTO demo_subscriptions VALUES(?,?,?)',(uid,now+30*86400,now))
        return self.snapshot(uid)
    def cancel_demo(self,uid):
        with self.store.db() as c:
            c.execute('UPDATE demo_subscriptions SET expires_at=?,updated_at=? WHERE user_id=?',(self.clock(),self.clock(),uid))
        return self.snapshot(uid)
    def reserve(self,uid,kind,guest=False):
        if kind not in LIMITS:raise ValueError('Invalid quota category')
        token=secrets.token_urlsafe(24)
        with self.store.db() as c:
            if guest and self.store.pool:
                c.execute('SELECT token_hash FROM guest_sessions WHERE token_hash=? FOR UPDATE',(uid,))
            else:
                self.store.lock_account(c, uid)
            table='guest_plan_requests' if guest else 'plan_requests'
            snap=self._snapshot(c,uid,guest);counter=snap['usage'][kind]
            if counter['limit'] is not None and counter['remaining']==0:
                raise PlanLimit({'code':'plan_limit','kind':kind,'used':counter['used'],'limit':counter['limit'],'resets_at':snap['resets_at']})
            c.execute(f"INSERT INTO {table} VALUES(?,?,?,?,?,?)",(token,uid,snap['period'],kind,'pending',self.clock()))
        return token
    def finish(self,token,success,guest=False):
        table='guest_plan_requests' if guest else 'plan_requests'
        with self.store.db() as c:c.execute(f'UPDATE {table} SET status=? WHERE token=? AND status=?',('success' if success else 'failed',token,'pending'))
    @contextmanager
    def request(self,uid,kind):
        token=self.reserve(uid,kind)
        try:yield token
        except BaseException:
            self.finish(token,False);raise
        else:self.finish(token,True)
