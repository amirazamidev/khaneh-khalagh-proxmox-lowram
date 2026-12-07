"""Khaneh Khalagh coworking member hub. Self-hosted MVP, external RADIUS bridge support."""
from __future__ import annotations
import os, json, sqlite3, secrets, hashlib, hmac, time, threading
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Optional
from fastapi import FastAPI, Request, Response, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

ROOT = Path(__file__).parent
DB_PATH = os.environ.get('DB_PATH', str(ROOT/'khaneh.db'))
SECRET_KEY = os.environ.get('SECRET_KEY') or ("DEVELOPMENT-ONLY-KEY-CHANGE-ME" if os.environ.get('DEMO_MODE') == '1' else secrets.token_urlsafe(48))
DEMO_MODE = os.environ.get('DEMO_MODE') == '1'
COOKIE_SECURE = os.environ.get('COOKIE_SECURE') == '1'
RADIUS_BRIDGE_SECRET = os.environ.get('RADIUS_BRIDGE_SECRET', '')
serializer = URLSafeTimedSerializer(SECRET_KEY, salt='khaneh-session-v1')
app = FastAPI(title='خانه خلاق API', docs_url=None, redoc_url=None)
app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')

SCHEMA = '''
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'member', status TEXT NOT NULL DEFAULT 'pending', skills TEXT NOT NULL DEFAULT '', bio TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT 'اصفهان', internet_allowed INTEGER NOT NULL DEFAULT 0, network_username TEXT UNIQUE, network_hash TEXT, session_version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS channels (id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, icon TEXT DEFAULT 'hash');
CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, author_id INTEGER NOT NULL REFERENCES users(id), channel_id INTEGER REFERENCES channels(id), peer_id INTEGER REFERENCES users(id), body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, CHECK ((channel_id IS NOT NULL AND peer_id IS NULL) OR (channel_id IS NULL AND peer_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, type TEXT NOT NULL, starts_at TEXT NOT NULL, capacity INTEGER NOT NULL, description TEXT NOT NULL, theme TEXT NOT NULL DEFAULT 'lilac');
CREATE TABLE IF NOT EXISTS event_regs (event_id INTEGER REFERENCES events(id), user_id INTEGER REFERENCES users(id), PRIMARY KEY(event_id,user_id));
CREATE TABLE IF NOT EXISTS rooms (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, capacity INTEGER NOT NULL, description TEXT NOT NULL, theme TEXT NOT NULL DEFAULT 'sky');
CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, room_id INTEGER NOT NULL REFERENCES rooms(id), user_id INTEGER NOT NULL REFERENCES users(id), date TEXT NOT NULL, start_hour INTEGER NOT NULL, end_hour INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'confirmed', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY AUTOINCREMENT, author_id INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL, description TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), category TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS announcements (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_messages_channel ON messages(channel_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_peers ON messages(author_id, peer_id, id);
CREATE INDEX IF NOT EXISTS idx_bookings_range ON bookings(room_id, date, start_hour, end_hour);
'''

@contextmanager
def db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=10000')
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def rowdict(row): return dict(row) if row is not None else None

def pw_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 310000)
    return 'pbkdf2_sha256$310000$'+salt.hex()+'$'+digest.hex()

def verify_pw(password: str, stored: Optional[str]) -> bool:
    if not stored: return False
    try:
        algo, rounds, salt, digest = stored.split('$')
        if algo != 'pbkdf2_sha256': return False
        candidate = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    except (ValueError,TypeError): return False

def public_user(row):
    return {k: row[k] for k in ('id','name','role','skills','bio','location','status') if k in row.keys()}

def init_db():
    with db() as c:
        # WAL allows concurrent readers while chat, booking and admin writes are occurring.
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('PRAGMA wal_autocheckpoint=500')
        c.executescript(SCHEMA)
        for id, title, description, icon in [
          (1,'گفت‌وگوی عمومی','گفت‌وگوهای روزمره اعضا','hash'),(2,'طراحی و خلاقیت','ایده‌ها و بازخورد طراحی','palette'),
          (3,'توسعه و فناوری','برنامه‌نویسی و تکنولوژی','code'),(4,'همکاری و پروژه‌ها','فرصت‌های شغلی و همکاری','briefcase'),
          (5,'رویدادها و کارگاه‌ها','پرسش‌ها و هماهنگی رویدادها','calendar')]:
            c.execute('INSERT OR IGNORE INTO channels(id,title,description,icon) VALUES(?,?,?,?)',(id,title,description,icon))
        # Sample rooms/events belong to DEMO mode only, not the live coworking schedule.
        if DEMO_MODE and not c.execute('SELECT COUNT(*) AS n FROM rooms').fetchone()['n']:
            c.executemany('INSERT INTO rooms(name,capacity,description,theme) VALUES(?,?,?,?)',[
                ('اتاق جلسه آسمان',8,'اتاق روشن با نمایشگر و امکانات جلسه','sky'),('اتاق فکر',5,'محیط آرام برای ایده‌پردازی تیمی','mint'),('میز کار گروهی',6,'مناسب جلسات کوتاه و کار تیمی','peach')])
        if DEMO_MODE and not c.execute('SELECT COUNT(*) AS n FROM events').fetchone()['n']:
            c.executemany('INSERT INTO events(title,type,starts_at,capacity,description,theme) VALUES(?,?,?,?,?,?)',[
                ('کارگاه طراحی محصول','کارگاه','2027-01-21 16:00',30,'از کشف مسئله تا نمونه اولیه کاربردی','lilac'),
                ('دورهمی خلاقان اصفهان','شبکه‌سازی','2027-01-28 18:00',45,'آشنایی با افراد و ایده‌های تازه','peach'),
                ('شب تجربه‌های استارتاپی','نشست','2027-02-04 17:00',35,'تجربه‌های واقعی تیم‌های نوپا','mint')])
        if not c.execute('SELECT COUNT(*) AS n FROM announcements').fetchone()['n']:
            c.execute('INSERT INTO announcements(title,body) VALUES(?,?)',('به خانه خلاق خوش آمدید','جامعه دیجیتال خانه خلاق برای ارتباط، همکاری و رشد اعضا آماده است.'))
    if DEMO_MODE: seed_demo()

def seed_demo():
    with db() as c:
        accounts=[('مدیر خانه خلاق','09120000000','admin','Demo12345!'),('سینا رضایی','09120000001','member','Demo12345!'),('مریم کاظمی','09120000002','member','Demo12345!'),('علی مرادی','09120000003','member','Demo12345!'),('سارا موسوی','09120000004','member','Demo12345!')]
        for name,phone,role,password in accounts:
            if not c.execute('SELECT 1 FROM users WHERE phone=?',(phone,)).fetchone():
                c.execute('INSERT INTO users(name,phone,password_hash,role,status,internet_allowed,skills,bio) VALUES(?,?,?,?,?,?,?,?)',
                    (name,phone,pw_hash(password),role,'approved',1,'طراحی، فناوری، کسب‌وکار','عضو جامعه خانه خلاق'))
        if c.execute('SELECT COUNT(*) AS n FROM messages').fetchone()['n']==0:
            u={r['phone']:r['id'] for r in c.execute('SELECT id,phone FROM users')}
            c.executemany('INSERT INTO messages(author_id,channel_id,body) VALUES(?,?,?)',[
                (u['09120000002'],1,'سلام به همه! کسی برای رویداد طراحی محصول ثبت‌نام کرده؟ 👋'),
                (u['09120000003'],1,'من ثبت‌نام کردم، خوشحال می‌شم اونجا ببینمتون.'),
                (u['09120000004'],2,'برای یک پروژه برندینگ دنبال هم‌تیمی هستیم.'),
                (u['09120000001'],3,'دوستان تجربه خوبی با ابزارهای طراحی جدید داشتید؟')])
        if c.execute('SELECT COUNT(*) AS n FROM projects').fetchone()['n']==0:
            c.executemany('INSERT INTO projects(author_id,title,description,tags) VALUES(?,?,?,?)',[
               (u['09120000002'],'هم‌تیمی برای طراحی محصول','برای یک محصول نوآورانه به طراح رابط کاربری علاقه‌مند به همکاری نیاز داریم.','UI/UX، طراحی محصول'),
               (u['09120000003'],'توسعه‌دهنده فرانت‌اند','یک پروژه وب با React داریم؛ همکاری پاره‌وقت و انعطاف‌پذیر.','React، Front-end'),
               (u['09120000004'],'همکاری تولید محتوا','به دنبال همراه خلاق برای تولید محتوای دیجیتال هستیم.','محتوا، بازاریابی')])

init_db()

class LoginBody(BaseModel):
    phone: str = Field(min_length=8,max_length=32)
    password: str = Field(min_length=1,max_length=200)
class SignupBody(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    phone: str = Field(min_length=8,max_length=32)
    password: str = Field(min_length=10,max_length=200)
class MessageBody(BaseModel):
    body: str = Field(min_length=1,max_length=3000)
    channel_id: Optional[int] = None
    peer_id: Optional[int] = None
class BookingBody(BaseModel):
    room_id: int; date: str; start_hour: int; end_hour: int
class ProjectBody(BaseModel):
    title: str = Field(min_length=3,max_length=100)
    description: str = Field(min_length=6,max_length=1500)
    tags: str = Field(default='',max_length=120)
class TicketBody(BaseModel):
    category: str = Field(min_length=2,max_length=60)
    title: str = Field(min_length=3,max_length=100)
    description: str = Field(min_length=6,max_length=1500)
class ProfileBody(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    skills: str = Field(default='',max_length=180)
    bio: str = Field(default='',max_length=500)
class AdminStatus(BaseModel): status: str
class AdminInternet(BaseModel): allowed: bool
class AdminEvent(BaseModel):
    title: str = Field(min_length=3,max_length=100)
    type: str = Field(min_length=2,max_length=50)
    starts_at: str
    capacity: int = Field(ge=1,le=500)
    description: str = Field(min_length=6,max_length=1000)
class AdminRoom(BaseModel):
    name: str = Field(min_length=3,max_length=100)
    capacity: int = Field(ge=1,le=100)
    description: str = Field(min_length=5,max_length=500)
class AdminAnnouncement(BaseModel):
    title: str = Field(min_length=3,max_length=100)
    body: str = Field(min_length=5,max_length=1000)
class RadiusBody(BaseModel): username: str; password: str

rate_lock=threading.Lock()
login_attempts={}
def throttle(phone):
    now=time.time()
    with rate_lock:
        entries=[t for t in login_attempts.get(phone,[]) if now-t<300]
        if len(entries)>=8: raise HTTPException(429,'تلاش‌های زیاد؛ چند دقیقه دیگر دوباره امتحان کنید.')
        entries.append(now)
        login_attempts[phone]=entries
        # Bound the in-memory throttle map if attackers send many distinct phone numbers.
        if len(login_attempts) > 4096:
            for k, attempts in list(login_attempts.items()):
                fresh = [t for t in attempts if now - t < 300]
                if fresh: login_attempts[k] = fresh
                else: login_attempts.pop(k, None)

def session_user(request: Request, approved=True):
    token=request.cookies.get('khaneh_session')
    if not token: raise HTTPException(401,'ابتدا وارد حساب شوید.')
    try: data=serializer.loads(token, max_age=604800)
    except (BadSignature,SignatureExpired): raise HTTPException(401,'نشست شما منقضی شده است.')
    with db() as c:
        user=c.execute('SELECT * FROM users WHERE id=?',(data.get('id'),)).fetchone()
    if not user or user['session_version']!=data.get('v') or user['status']=='suspended':
        raise HTTPException(401,'دسترسی حساب غیرفعال است.')
    if approved and user['status']!='approved': raise HTTPException(403,'عضویت در انتظار تأیید مجموعه است.')
    return user

def member(request: Request): return session_user(request)
def admin(request: Request):
    user=member(request)
    if user['role']!='admin': raise HTTPException(403,'فقط مدیریت اجازه دسترسی دارد.')
    return user

def mutation_origin(request:Request):
    origin=request.headers.get('origin')
    if origin:
        from urllib.parse import urlparse
        expected=urlparse(str(request.base_url))
        incoming=urlparse(origin)
        if (incoming.scheme,incoming.netloc)!=(expected.scheme,expected.netloc):
            raise HTTPException(403,'مبدأ نامعتبر')

@app.middleware('http')
async def secure_mutations(request: Request, call_next):
    if request.url.path.startswith('/api/') and request.method in ('POST','PATCH','PUT','DELETE'):
        mutation_origin(request)
        if request.headers.get('content-type','').split(';')[0]!='application/json':
            return Response('JSON required',status_code=415)
    resp=await call_next(request)
    resp.headers['X-Content-Type-Options']='nosniff'
    resp.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    resp.headers['X-Frame-Options']='DENY'
    return resp

@app.get('/')
def home(): return FileResponse(ROOT/'static'/'index.html')
@app.get('/api/config')
def config(): return {'demo':DEMO_MODE,'brand':'خانه خلاق','location':'اصفهان، شیخ صدوق ۴','radius_bridge_configured': bool(RADIUS_BRIDGE_SECRET)}
@app.post('/api/login')
def login(body:LoginBody,response:Response):
    throttle(body.phone)
    with db() as c:
        user=c.execute('SELECT * FROM users WHERE phone=?',(body.phone.strip(),)).fetchone()
    if not user or not verify_pw(body.password,user['password_hash']):raise HTTPException(401,'شماره یا رمز ورود درست نیست.')
    if user['status']=='suspended':raise HTTPException(403,'حساب غیرفعال است.')
    token=serializer.dumps({'id':user['id'],'v':user['session_version']})
    response.set_cookie('khaneh_session',token,max_age=604800,httponly=True,samesite='lax',secure=COOKIE_SECURE,path='/')
    return {'user':public_user(user)}
@app.post('/api/signup')
def signup(body:SignupBody):
    with db() as c:
        if c.execute('SELECT 1 FROM users WHERE phone=?',(body.phone.strip(),)).fetchone():raise HTTPException(409,'این شماره قبلاً ثبت شده است.')
        c.execute('INSERT INTO users(name,phone,password_hash) VALUES(?,?,?)',(body.name.strip(),body.phone.strip(),pw_hash(body.password)))
    return {'message':'درخواست عضویت ثبت شد؛ فعال‌سازی پس از تأیید مجموعه انجام می‌شود.'}
@app.post('/api/logout')
def logout(response:Response,request:Request):
    # Invalidate cookie; no persistent session left behind.
    response.delete_cookie('khaneh_session',path='/')
    return {'ok':True}
@app.get('/api/me')
def me(request:Request):
    u=session_user(request,approved=False)
    return {'user':{**public_user(u),'phone':u['phone'],'internet_allowed':bool(u['internet_allowed']),'has_network_credentials':bool(u['network_username'])}}
@app.patch('/api/me')
def edit_me(body:ProfileBody,request:Request):
    u=member(request)
    with db() as c:c.execute('UPDATE users SET name=?,skills=?,bio=? WHERE id=?',(body.name.strip(),body.skills.strip(),body.bio.strip(),u['id']))
    return {'ok':True}
@app.get('/api/overview')
def overview(request:Request):
    u=member(request)
    with db() as c:
        stats={'members':c.execute("SELECT COUNT(*) AS n FROM users WHERE status='approved'").fetchone()['n'],
               'events':c.execute('SELECT COUNT(*) AS n FROM events').fetchone()['n'],
               'channels':c.execute('SELECT COUNT(*) AS n FROM channels').fetchone()['n'],
               'my_bookings':c.execute("SELECT COUNT(*) AS n FROM bookings WHERE user_id=? AND status='confirmed'",(u['id'],)).fetchone()['n']}
        announcements=[rowdict(x) for x in c.execute('SELECT * FROM announcements ORDER BY id DESC LIMIT 4')]
    return {'stats':stats,'announcements':announcements,'internet':{'eligible':bool(u['internet_allowed']),'active':None,'note':'وضعیت اتصال فقط پس از راه‌اندازی پل RADIUS و Accounting قابل نمایش است.'}}
@app.get('/api/members')
def members(request:Request):
    member(request)
    with db() as c:rows=c.execute("SELECT id,name,role,skills,bio,location,status FROM users WHERE status='approved' ORDER BY name").fetchall()
    return {'members':[rowdict(r) for r in rows]}
@app.get('/api/channels')
def channels(request:Request):
    member(request)
    with db() as c:rows=c.execute('SELECT * FROM channels ORDER BY id').fetchall()
    return {'channels':[rowdict(x) for x in rows]}
@app.get('/api/messages')
def messages(request:Request,channel_id:Optional[int]=None,peer_id:Optional[int]=None,since:int=0):
    u=member(request)
    if (channel_id is None)==(peer_id is None):raise HTTPException(400,'کانال یا مخاطب مشخص شود.')
    with db() as c:
        if channel_id is not None:
            if not c.execute('SELECT 1 FROM channels WHERE id=?',(channel_id,)).fetchone():raise HTTPException(404,'کانال پیدا نشد.')
            rows=c.execute('''SELECT m.*,u.name AS author_name FROM messages m JOIN users u ON u.id=m.author_id WHERE channel_id=? AND m.id>? ORDER BY m.id DESC LIMIT 120''',(channel_id,since)).fetchall()
        else:
            if not c.execute("SELECT 1 FROM users WHERE id=? AND status='approved'",(peer_id,)).fetchone():raise HTTPException(404,'عضو پیدا نشد.')
            rows=c.execute('''SELECT m.*,u.name AS author_name FROM messages m JOIN users u ON u.id=m.author_id WHERE m.channel_id IS NULL AND ((m.author_id=? AND m.peer_id=?) OR (m.author_id=? AND m.peer_id=?)) AND m.id>? ORDER BY m.id DESC LIMIT 120''',(u['id'],peer_id,peer_id,u['id'],since)).fetchall()
    return {'messages':[rowdict(x) for x in reversed(rows)]}
@app.post('/api/messages')
def send_message(body:MessageBody,request:Request):
    u=member(request)
    if (body.channel_id is None)==(body.peer_id is None):raise HTTPException(400,'گیرنده نامعتبر است.')
    with db() as c:
        if body.channel_id is not None:
            if not c.execute('SELECT 1 FROM channels WHERE id=?',(body.channel_id,)).fetchone():raise HTTPException(404,'کانال پیدا نشد.')
        else:
            if not c.execute("SELECT 1 FROM users WHERE id=? AND status='approved'",(body.peer_id,)).fetchone():raise HTTPException(404,'کاربر در دسترس نیست.')
        cur=c.execute('INSERT INTO messages(author_id,channel_id,peer_id,body) VALUES(?,?,?,?)',(u['id'],body.channel_id,body.peer_id,body.body.strip()))
    return {'id':cur.lastrowid}
@app.get('/api/events')
def events(request:Request):
    u=member(request)
    with db() as c:
        rows=c.execute('''SELECT e.*,COUNT(er.user_id) AS registered,MAX(CASE WHEN er.user_id=? THEN 1 ELSE 0 END) AS joined FROM events e LEFT JOIN event_regs er ON er.event_id=e.id GROUP BY e.id ORDER BY e.starts_at''',(u['id'],)).fetchall()
    return {'events':[rowdict(r) for r in rows]}
@app.post('/api/events/{eid}/rsvp')
def rsvp(eid:int,request:Request):
    u=member(request)
    with db() as c:
        ev=c.execute('SELECT * FROM events WHERE id=?',(eid,)).fetchone()
        if not ev:raise HTTPException(404,'رویداد پیدا نشد.')
        found=c.execute('SELECT 1 FROM event_regs WHERE event_id=? AND user_id=?',(eid,u['id'])).fetchone()
        if found:c.execute('DELETE FROM event_regs WHERE event_id=? AND user_id=?',(eid,u['id']))
        else:
            c.execute('BEGIN IMMEDIATE') if not c.in_transaction else None
            n=c.execute('SELECT COUNT(*) AS n FROM event_regs WHERE event_id=?',(eid,)).fetchone()['n']
            if n>=ev['capacity']:raise HTTPException(409,'ظرفیت تکمیل شده است.')
            c.execute('INSERT INTO event_regs(event_id,user_id) VALUES(?,?)',(eid,u['id']))
    return {'joined':not bool(found)}
@app.get('/api/rooms')
def rooms(request:Request):
    member(request)
    with db() as c:rows=c.execute('SELECT * FROM rooms').fetchall()
    return {'rooms':[rowdict(x) for x in rows]}
@app.get('/api/bookings')
def bookings(request:Request):
    u=member(request)
    with db() as c:rows=c.execute("SELECT b.*,r.name AS room_name FROM bookings b JOIN rooms r ON r.id=b.room_id WHERE b.user_id=? ORDER BY b.date DESC,b.start_hour",(u['id'],)).fetchall()
    return {'bookings':[rowdict(x) for x in rows]}
@app.post('/api/bookings')
def new_booking(body:BookingBody,request:Request):
    u=member(request)
    try: date=datetime.strptime(body.date,'%Y-%m-%d').date()
    except ValueError:raise HTTPException(400,'تاریخ نامعتبر است.')
    if date.isoformat()<datetime.now().date().isoformat():raise HTTPException(400,'تاریخ گذشته است.')
    if not (8<=body.start_hour<body.end_hour<=22 and body.end_hour-body.start_hour<=6):raise HTTPException(400,'ساعت باید بین ۸ تا ۲۲ و مدت حداکثر ۶ ساعت باشد.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM rooms WHERE id=?',(body.room_id,)).fetchone():raise HTTPException(404,'اتاق پیدا نشد.')
        clash=c.execute("SELECT 1 FROM bookings WHERE room_id=? AND date=? AND status='confirmed' AND start_hour<? AND end_hour>?",(body.room_id,body.date,body.end_hour,body.start_hour)).fetchone()
        if clash:raise HTTPException(409,'این بازه زمانی قبلاً رزرو شده است.')
        cur=c.execute('INSERT INTO bookings(room_id,user_id,date,start_hour,end_hour) VALUES(?,?,?,?,?)',(body.room_id,u['id'],body.date,body.start_hour,body.end_hour))
    return {'id':cur.lastrowid}
@app.post('/api/bookings/{bid}/cancel')
def cancel_booking(bid:int,request:Request):
    u=member(request)
    with db() as c:
        cur=c.execute("UPDATE bookings SET status='cancelled' WHERE id=? AND user_id=? AND status='confirmed'",(bid,u['id']))
    if cur.rowcount==0: raise HTTPException(404,'رزرو معتبر پیدا نشد.')
    return {'ok':True}
@app.get('/api/projects')
def projects(request:Request):
    member(request)
    with db() as c:rows=c.execute('''SELECT p.*,u.name AS author_name FROM projects p JOIN users u ON u.id=p.author_id ORDER BY p.id DESC''').fetchall()
    return {'projects':[rowdict(x) for x in rows]}
@app.post('/api/projects')
def post_project(body:ProjectBody,request:Request):
    u=member(request)
    with db() as c:cur=c.execute('INSERT INTO projects(author_id,title,description,tags) VALUES(?,?,?,?)',(u['id'],body.title.strip(),body.description.strip(),body.tags.strip()))
    return {'id':cur.lastrowid}
@app.get('/api/tickets')
def tickets(request:Request):
    u=member(request)
    with db() as c:rows=c.execute('SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC',(u['id'],)).fetchall()
    return {'tickets':[rowdict(x) for x in rows]}
@app.post('/api/tickets')
def post_ticket(body:TicketBody,request:Request):
    u=member(request)
    with db() as c:cur=c.execute('INSERT INTO tickets(user_id,category,title,description) VALUES(?,?,?,?)',(u['id'],body.category,body.title.strip(),body.description.strip()))
    return {'id':cur.lastrowid}
@app.get('/api/admin/summary')
def admin_summary(request:Request):
    admin(request)
    with db() as c:
        stats={k:c.execute(sql).fetchone()[0] for k,sql in {
          'approved':"SELECT COUNT(*) FROM users WHERE status='approved'",
          'pending':"SELECT COUNT(*) FROM users WHERE status='pending'",
          'tickets':"SELECT COUNT(*) FROM tickets WHERE status='open'",
          'bookings':"SELECT COUNT(*) FROM bookings WHERE status='confirmed'"}.items()}
        users=[{**rowdict(x),'password_hash':None,'network_hash':None} for x in c.execute('SELECT id,name,phone,role,status,internet_allowed,created_at FROM users ORDER BY id DESC')]
        tickets=[rowdict(x) for x in c.execute('SELECT t.*,u.name AS user_name FROM tickets t JOIN users u ON u.id=t.user_id ORDER BY t.id DESC LIMIT 20')]
    return {'stats':stats,'users':users,'tickets':tickets}
@app.post('/api/admin/users/{uid}/status')
def admin_user_status(uid:int,body:AdminStatus,request:Request):
    u=admin(request)
    if body.status not in ('approved','pending','suspended'):raise HTTPException(400,'وضعیت نامعتبر')
    if uid==u['id']:raise HTTPException(400,'تغییر وضعیت حساب مدیر جاری مجاز نیست.')
    with db() as c:
        cur=c.execute('UPDATE users SET status=?,session_version=session_version+1, internet_allowed=CASE WHEN ?="approved" THEN internet_allowed ELSE 0 END WHERE id=?',(body.status,body.status,uid))
    if not cur.rowcount:raise HTTPException(404,'کاربر پیدا نشد.')
    return {'ok':True,'note':'برای قطع فوری نشست اینترنتی فعال، پیام Disconnect باید از طریق RADIUS CoA ارسال شود.'}
@app.post('/api/admin/users/{uid}/internet')
def admin_user_internet(uid:int,body:AdminInternet,request:Request):
    admin(request)
    with db() as c:
        cur=c.execute('UPDATE users SET internet_allowed=? WHERE id=? AND status="approved"',(int(body.allowed),uid))
    if not cur.rowcount:raise HTTPException(404,'حساب تأییدشده پیدا نشد.')
    return {'ok':True,'note':'برای تغییر مجوز نشست فعال باید RADIUS CoA/Disconnect پیکربندی شود.'}

@app.post('/api/admin/events')
def admin_add_event(body:AdminEvent,request:Request):
    admin(request)
    try:datetime.fromisoformat(body.starts_at)
    except ValueError:raise HTTPException(400,'تاریخ رویداد نامعتبر است.')
    with db() as c:
        cur=c.execute('INSERT INTO events(title,type,starts_at,capacity,description) VALUES(?,?,?,?,?)',
                      (body.title.strip(),body.type.strip(),body.starts_at,body.capacity,body.description.strip()))
    return {'id':cur.lastrowid}

@app.post('/api/admin/rooms')
def admin_add_room(body:AdminRoom,request:Request):
    admin(request)
    with db() as c:
        cur=c.execute('INSERT INTO rooms(name,capacity,description) VALUES(?,?,?)',
                      (body.name.strip(),body.capacity,body.description.strip()))
    return {'id':cur.lastrowid}

@app.post('/api/admin/announcements')
def admin_add_announcement(body:AdminAnnouncement,request:Request):
    admin(request)
    with db() as c:
        cur=c.execute('INSERT INTO announcements(title,body) VALUES(?,?)',(body.title.strip(),body.body.strip()))
    return {'id':cur.lastrowid}

@app.post('/api/admin/tickets/{tid}/resolve')
def resolve_ticket(tid:int,request:Request):
    admin(request)
    with db() as c:cur=c.execute("UPDATE tickets SET status='resolved' WHERE id=?",(tid,))
    if not cur.rowcount:raise HTTPException(404,'تیکت پیدا نشد.')
    return {'ok':True}
@app.get('/api/network')
def network(request:Request):
    u=member(request)
    return {'eligible':bool(u['internet_allowed']), 'configured':bool(RADIUS_BRIDGE_SECRET),'has_credentials':bool(u['network_username']),'active':None,
            'note':'اتصال واقعی و مصرف اینترنت باید با MikroTik/RADIUS Accounting در محیط مجموعه فعال شود.'}
@app.post('/api/network/credentials')
def issue_network_credentials(request:Request):
    u=member(request)
    if not u['internet_allowed']:raise HTTPException(403,'مجوز اینترنت این عضو هنوز صادر نشده است.')
    username=f'kh-{u["id"]}'
    password=secrets.token_urlsafe(18)
    with db() as c:c.execute('UPDATE users SET network_username=?,network_hash=? WHERE id=?',(username,pw_hash(password),u['id']))
    return {'username':username,'password':password,'note':'رمز فقط همین یک‌بار نمایش داده می‌شود. در جای امن نگهداری کنید.'}
@app.post('/api/integrations/radius/check')
def radius_check(body:RadiusBody,request:Request):
    if not RADIUS_BRIDGE_SECRET or not hmac.compare_digest(request.headers.get('x-radius-secret',''),RADIUS_BRIDGE_SECRET):
        raise HTTPException(403,'Bridge is not configured or unauthorized')
    with db() as c:
        user=c.execute('SELECT * FROM users WHERE network_username=?',(body.username,)).fetchone()
    allowed=bool(user and user['status']=='approved' and user['internet_allowed'] and verify_pw(body.password,user['network_hash']))
    return {'allowed':allowed,'user_id':user['id'] if allowed else None,'session_timeout':3600 if allowed else 0,'rate_limit':'10M/10M' if allowed else None}
@app.get('/api/health')
def health():return {'status':'ok','service':'khaneh-khalagh'}

if __name__=='__main__':
    import sys, getpass
    if '--create-admin' in sys.argv:
        name=input('Manager name: ').strip()
        phone=input('Mobile: ').strip()
        password=getpass.getpass('Strong password (10+ chars): ')
        if len(password)<10:raise SystemExit('Password too short')
        with db() as c:
            if c.execute('SELECT 1 FROM users WHERE phone=?',(phone,)).fetchone():raise SystemExit('User already exists')
            c.execute('INSERT INTO users(name,phone,password_hash,role,status,internet_allowed) VALUES(?,?,?,?,?,1)',(name,phone,pw_hash(password),'admin','approved'))
        print('Admin created')
    else:
        import uvicorn
        uvicorn.run('app:app',host='127.0.0.1',port=8000,reload=False)
