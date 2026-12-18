import os, sqlite3, secrets, hashlib, json, time
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"; DATA.mkdir(exist_ok=True)
DB=Path(os.getenv("SQLITE_PATH", str(DATA/"mck_rejoin.db")))
ADMIN=os.environ["ADMIN_TOKEN"]
ENROLL=os.environ["ENROLL_TOKEN"]
MAX_DEVICES=int(os.getenv("MAX_DEVICES","100"))
app=FastAPI(title="MCK-rejoin Local API",version="1.0.0")

def connect():
    c=sqlite3.connect(DB,timeout=25); c.row_factory=sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON")
    return c

def init():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'offline',last_seen REAL,app_version TEXT,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT,device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',result TEXT,created_at REAL NOT NULL,finished_at REAL);
        """)
init()
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def admin(x_admin_token:str=Header(default="")):
    if not secrets.compare_digest(x_admin_token,ADMIN): raise HTTPException(401,"Invalid admin token")
def device_auth(did:str,x_device_token:str=Header(default="")):
    with connect() as c: row=c.execute("SELECT token_hash FROM devices WHERE id=?",(did,)).fetchone()
    if not row or not secrets.compare_digest(row['token_hash'],sha(x_device_token)): raise HTTPException(401,"Invalid device token")
    return True
class Enroll(BaseModel):
    device_id:str|None=Field(default=None,min_length=1,max_length=80,pattern=r"^[a-zA-Z0-9_-]+$")
    name:str=Field(min_length=1,max_length=80)
    enroll_token:str
    app_version:str="1.0.0"
class Command(BaseModel):
    device_id:str
    kind:str
    payload:dict={}
class Result(BaseModel): status:str; result:dict={}

@app.get('/health')
def health(): return {'ok':True,'service':'MCK-rejoin','capacity':MAX_DEVICES}
@app.get('/',response_class=HTMLResponse)
def dashboard(): return HTMLResponse((ROOT/'static/index.html').read_text(encoding='utf-8'))
@app.post('/api/enroll')
def enroll(b:Enroll):
    if not secrets.compare_digest(b.enroll_token,ENROLL): raise HTTPException(403,'Invalid enrollment token')
    did=b.device_id or ('mck-'+secrets.token_hex(5)); token=secrets.token_urlsafe(32)
    with connect() as c:
        if not c.execute('SELECT 1 FROM devices WHERE id=?',(did,)).fetchone() and c.execute('SELECT count(*) FROM devices').fetchone()[0]>=MAX_DEVICES: raise HTTPException(409,'Device capacity reached')
        c.execute("INSERT INTO devices(id,name,token_hash,status,last_seen,app_version,created_at) VALUES(?,?,?,'online',?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,token_hash=excluded.token_hash,status='online',last_seen=excluded.last_seen,app_version=excluded.app_version",(did,b.name,sha(token),time.time(),b.app_version,time.time()))
    return {'device_id':did,'device_token':token,'server':'local'}
@app.get('/api/devices')
def devices(_:None=Depends(admin)):
    with connect() as c: rows=c.execute('SELECT id,name,status,last_seen,app_version,created_at FROM devices ORDER BY name').fetchall()
    now=time.time(); out=[]
    for r in rows:
        d=dict(r); d['status']='online' if d['last_seen'] and now-d['last_seen']<45 else 'offline'; d['last_seen']=datetime.fromtimestamp(d['last_seen'],timezone.utc).isoformat() if d['last_seen'] else None; out.append(d)
    return out
@app.delete('/api/devices/{did}')
def delete_device(did:str,_:None=Depends(admin)):
    with connect() as c: cur=c.execute('DELETE FROM devices WHERE id=?',(did,))
    if not cur.rowcount: raise HTTPException(404,'Device not found')
    return {'ok':True}
@app.post('/api/commands')
def create_command(b:Command,_:None=Depends(admin)):
    if b.kind not in {'rejoin','open_game'}: raise HTTPException(400,'Unsupported command')
    url=b.payload.get('url','')
    if not isinstance(url,str) or not (url.startswith('https://www.roblox.com/') or url.startswith('roblox://')): raise HTTPException(400,'Only official Roblox URLs or roblox:// links are accepted')
    with connect() as c:
        if not c.execute('SELECT 1 FROM devices WHERE id=?',(b.device_id,)).fetchone(): raise HTTPException(404,'Device not found')
        cur=c.execute('INSERT INTO commands(device_id,kind,payload,created_at) VALUES(?,?,?,?)',(b.device_id,b.kind,json.dumps(b.payload),time.time()))
        return {'command_id':cur.lastrowid,'status':'queued'}
@app.get('/api/commands')
def command_history(_:None=Depends(admin)):
    with connect() as c: rows=c.execute('SELECT c.id,c.device_id,d.name,c.kind,c.status,c.result,c.created_at,c.finished_at FROM commands c JOIN devices d ON d.id=c.device_id ORDER BY c.id DESC LIMIT 100').fetchall()
    return [dict(r) for r in rows]
@app.post('/api/agent/{did}/heartbeat')
def heartbeat(did:str,body:dict,_:bool=Depends(device_auth)):
    with connect() as c: c.execute("UPDATE devices SET status='online',last_seen=?,app_version=? WHERE id=?",(time.time(),body.get('app_version','1.0.0'),did))
    return {'ok':True}
@app.get('/api/agent/{did}/commands')
def poll(did:str,_:bool=Depends(device_auth)):
    with connect() as c:
        rows=c.execute("SELECT id,kind,payload FROM commands WHERE device_id=? AND status='queued' ORDER BY id LIMIT 5",(did,)).fetchall()
        for r in rows: c.execute("UPDATE commands SET status='running' WHERE id=?",(r['id'],))
    return [{'id':r['id'],'kind':r['kind'],'payload':json.loads(r['payload'])} for r in rows]
@app.post('/api/agent/{did}/commands/{cid}/result')
def command_result(did:str,cid:int,b:Result,_:bool=Depends(device_auth)):
    if b.status not in {'done','failed'}: raise HTTPException(400,'Invalid status')
    with connect() as c: cur=c.execute("UPDATE commands SET status=?,result=?,finished_at=? WHERE id=? AND device_id=? AND status='running'",(b.status,json.dumps(b.result),time.time(),cid,did))
    if not cur.rowcount: raise HTTPException(404,'Command not found')
    return {'ok':True}
