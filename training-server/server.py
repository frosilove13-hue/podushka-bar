"""Private shared adaptation records, authorized by the existing bar bot."""
from contextlib import closing
import hashlib,hmac,json,os,re,sqlite3,time
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl

ROOT=Path(__file__).parent
BOT_DB=os.environ.get('BAR_STAFF_DB','/opt/PODUSHKA/BAR/data/dobrye.db')
ENV_FILE=os.environ.get('BAR_BOT_ENV','/opt/PODUSHKA/BAR/.env')
STATE=os.environ.get('TRAINING_STATE','/opt/bar-training/state/progress.db')
ORIGIN='https://frosilove13-hue.github.io'
REVIEWERS={'ADMIN','SENIOR'}
PROGRAM_FILE=ROOT/'adaptation-data.js'
if not PROGRAM_FILE.exists():PROGRAM_FILE=ROOT.parent/'adaptation-data.js'
PROGRAM=json.loads(PROGRAM_FILE.read_text(encoding='utf8').split('=',1)[1].strip().rstrip(';'))
TASKS={t['id'] for level in PROGRAM['levels'] for group in level['groups'] for t in group['tasks']}

class APIError(Exception):
    def __init__(self,status,code):self.status,self.code=status,code

def bot_token():
    # The token stays on the server and is used only for local signature verification.
    for line in Path(ENV_FILE).read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key,value=line.split('=',1)
            if key.strip()=='BOT_TOKEN':return value.strip().strip('"').strip("'")
    raise APIError(503,'auth_unavailable')

def identity(raw):
    if not isinstance(raw,str) or not raw:raise APIError(401,'telegram_required')
    pairs=parse_qsl(raw,keep_blank_values=True)
    if len({k for k,v in pairs})!=len(pairs):raise APIError(401,'invalid_session')
    fields=dict(pairs);received=fields.pop('hash','')
    secret=hmac.new(b'WebAppData',bot_token().encode(),hashlib.sha256).digest()
    expected=hmac.new(secret,'\n'.join(k+'='+v for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,received):raise APIError(401,'invalid_session')
    try:
        age=time.time()-int(fields['auth_date']);user=json.loads(fields['user'])
        uid=user['id']
        if type(uid) is not int or age < -30 or age > 3600:raise ValueError()
    except (ValueError,TypeError,KeyError):raise APIError(401,'expired_session')
    with closing(sqlite3.connect(Path(BOT_DB).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        row=db.execute('SELECT id,name,role,active,is_deleted FROM users WHERE telegram_id=?',(uid,)).fetchone()
    if not row or not row['active'] or row['is_deleted']:raise APIError(403,'not_staff')
    return dict(row)

def staff():
    with closing(sqlite3.connect(Path(BOT_DB).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute('SELECT id,name,role FROM users WHERE active=1 AND is_deleted=0 ORDER BY name,id')]

def connect():
    db=sqlite3.connect(STATE,timeout=15);db.row_factory=sqlite3.Row
    return db

def initialize():
    Path(STATE).parent.mkdir(parents=True,exist_ok=True)
    with closing(connect()) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript('''
CREATE TABLE IF NOT EXISTS profiles(user_id INTEGER PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS marks(user_id INTEGER NOT NULL,task TEXT NOT NULL,checked INTEGER NOT NULL,actor_id INTEGER NOT NULL,actor_name TEXT NOT NULL,changed_at TEXT NOT NULL,PRIMARY KEY(user_id,task));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL,task TEXT NOT NULL,checked INTEGER NOT NULL,actor_id INTEGER NOT NULL,changed_at TEXT NOT NULL);
''')
        for table in ('marks','audit'):
            columns={r['name'] for r in db.execute('PRAGMA table_info('+table+')')}
            for name in ('grade','comment'):
                if name not in columns:db.execute('ALTER TABLE '+table+' ADD COLUMN '+name+' TEXT')
        db.commit()

def record(db,uid):
    row=db.execute('SELECT version FROM profiles WHERE user_id=?',(uid,)).fetchone()
    marks={row['task']:dict(row) for row in db.execute('SELECT task,checked,actor_name,changed_at,grade,comment FROM marks WHERE user_id=?',(uid,))}
    return dict(version=row['version'] if row else 0,marks=marks)

def dispatch(path,payload):
    viewer=identity(payload.get('initData'))
    can_edit=viewer['role'] in REVIEWERS
    members=staff()
    if path=='/training/api/session':
        visible=members if can_edit else [m for m in members if m['id']==viewer['id']]
        with closing(connect()) as db:
            for m in visible:
                row=db.execute('SELECT COUNT(*) AS n FROM marks WHERE user_id=? AND checked=1',(m['id'],)).fetchone()
                m['completed']=row['n']
        return dict(viewer={k:viewer[k] for k in ('id','name','role')},canEdit=can_edit,employees=visible,total=len(TASKS))
    uid=payload.get('userId')
    if type(uid) is not int or not any(m['id']==uid for m in members):raise APIError(404,'employee_missing')
    if not can_edit and uid!=viewer['id']:raise APIError(403,'forbidden')
    with closing(connect()) as db:
        if path=='/training/api/progress':return record(db,uid)
        if path!='/training/api/mark':raise APIError(404,'not_found')
        if not can_edit:raise APIError(403,'readonly')
        task=payload.get('taskId');checked=payload.get('checked');version=payload.get('version')
        if not isinstance(task,str) or task not in TASKS or type(checked) is not bool or type(version) is not int:raise APIError(400,'invalid_mark')
        db.execute('BEGIN IMMEDIATE')
        current=record(db,uid)
        if current['version']!=version:raise APIError(409,'conflict')
        previous=current['marks'].get(task,{})
        grade=payload.get('grade',previous.get('grade'))
        comment=payload.get('comment',previous.get('comment') or '')
        if grade is not None and (not isinstance(grade,str) or len(grade)>32 or not re.fullmatch(r'\d{1,6}(?:[.,]\d{1,6})?',grade)):raise APIError(400,'invalid_grade')
        if not isinstance(comment,str) or len(comment)>2000:raise APIError(400,'invalid_comment')
        now=datetime.now(timezone.utc).isoformat()
        db.execute('INSERT INTO marks(user_id,task,checked,actor_id,actor_name,changed_at,grade,comment) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(user_id,task) DO UPDATE SET checked=excluded.checked,actor_id=excluded.actor_id,actor_name=excluded.actor_name,changed_at=excluded.changed_at,grade=excluded.grade,comment=excluded.comment',(uid,task,int(checked),viewer['id'],viewer['name'],now,grade,comment))
        db.execute('INSERT INTO profiles VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET version=excluded.version',(uid,version+1))
        db.execute('INSERT INTO audit(user_id,task,checked,actor_id,changed_at,grade,comment) VALUES(?,?,?,?,?,?,?)',(uid,task,int(checked),viewer['id'],now,grade,comment))
        result=record(db,uid);db.commit()
        return result

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        body=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Vary','Origin')
        if self.headers.get('Origin')==ORIGIN:self.send_header('Access-Control-Allow-Origin',ORIGIN)
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_OPTIONS(self):
        if self.headers.get('Origin')!=ORIGIN:return self.reply(403,{})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin',ORIGIN)
        self.send_header('Access-Control-Allow-Methods','POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers','Content-Type')
        self.send_header('Vary','Origin');self.end_headers()
    def do_POST(self):
        if self.headers.get('Origin') not in (None,ORIGIN):return self.reply(403,{})
        try:
            self.connection.settimeout(15)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16000 or self.headers.get('Content-Type','').split(';')[0]!='application/json':raise APIError(400,'invalid_request')
            payload=json.loads(self.rfile.read(n))
            if not isinstance(payload,dict):raise APIError(400,'invalid_request')
            data=dispatch(self.path,payload)
            self.reply(200,data)
        except APIError as error:self.reply(error.status,dict(error=error.code))
        except (ValueError,TypeError):self.reply(400,dict(error='invalid_request'))
        except (OSError,sqlite3.Error):self.reply(503,dict(error='unavailable'))
    def do_GET(self):self.reply(405,dict(error='telegram_required'))

if __name__=='__main__':
    initialize()
    ThreadingHTTPServer(('127.0.0.1',8769),Handler).serve_forever()
