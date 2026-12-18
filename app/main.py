import os,secrets,hashlib,json
from fastapi import FastAPI,Header,HTTPException,Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,Field
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row

DATABASE_URL=os.environ['DATABASE_URL'].replace('postgres://','postgresql://',1)
ADMIN=os.environ['ADMIN_TOKEN']; ENROLL=os.environ['ENROLL_TOKEN']; MAX_DEVICES=int(os.getenv('MAX_DEVICES','100'))
pool=ConnectionPool(DATABASE_URL,kwargs={'row_factory':dict_row},open=True)
app=FastAPI(title='MCK-rejoin Cloud API',version='1.0.0')
def init_db():
    with pool.connection() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'offline',last_seen TIMESTAMPTZ,app_version TEXT,created_at TIMESTAMPTZ NOT NULL DEFAULT now());
        CREATE TABLE IF NOT EXISTS commands(id BIGSERIAL PRIMARY KEY,device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,kind TEXT NOT NULL,payload JSONB NOT NULL DEFAULT '{}'::jsonb,status TEXT NOT NULL DEFAULT 'queued',result JSONB,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),finished_at TIMESTAMPTZ);""")
init_db()
class Enroll(BaseModel): device_id:str|None=Field(default=None,min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$'); name:str=Field(min_length=1,max_length=80); enroll_token:str; app_version:str='1.0.0'
class Command(BaseModel): device_id:str; kind:str; payload:dict={}
class Result(BaseModel): status:str; result:dict={}
def admin(x_admin_token:str=Header(default='')):
    if not secrets.compare_digest(x_admin_token,ADMIN): raise HTTPException(401,'Invalid admin token')
def device_auth(did:str,x_device_token:str=Header(default='')):
    with pool.connection() as c: d=c.execute('SELECT token_hash FROM devices WHERE id=%s',(did,)).fetchone()
    if not d or not secrets.compare_digest(d['token_hash'],hashlib.sha256(x_device_token.encode()).hexdigest()): raise HTTPException(401,'Invalid device token')
@app.get('/health')
def health(): return {'ok':True,'service':'MCK-rejoin','capacity':MAX_DEVICES}
@app.get('/',response_class=HTMLResponse)
def dashboard(): return HTMLResponse(open(os.path.join(os.path.dirname(__file__),'dashboard.html'),encoding='utf-8').read())
@app.post('/api/enroll')
def enroll(b:Enroll):
    if not secrets.compare_digest(b.enroll_token,ENROLL): raise HTTPException(403,'Invalid enrollment token')
    did=b.device_id or 'mck-'+secrets.token_hex(5); token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
    with pool.connection() as c:
        exists=c.execute('SELECT 1 FROM devices WHERE id=%s',(did,)).fetchone()
        count=c.execute('SELECT count(*) AS n FROM devices').fetchone()['n']
        if not exists and count>=MAX_DEVICES: raise HTTPException(409,'Device capacity reached')
        c.execute("INSERT INTO devices(id,name,token_hash,status,last_seen,app_version) VALUES(%s,%s,%s,'online',now(),%s) ON CONFLICT(id) DO UPDATE SET name=excluded.name,token_hash=excluded.token_hash,status='online',last_seen=now(),app_version=excluded.app_version",(did,b.name,digest,b.app_version))
    return {'device_id':did,'device_token':token,'server':'cloud'}
@app.get('/api/devices')
def devices(_:None=Depends(admin)):
    with pool.connection() as c: return c.execute("SELECT id,name,CASE WHEN last_seen>now()-interval '45 seconds' THEN 'online' ELSE 'offline' END AS status,last_seen,app_version,created_at FROM devices ORDER BY name").fetchall()
@app.delete('/api/devices/{did}')
def delete_device(did:str,_:None=Depends(admin)):
    with pool.connection() as c: cur=c.execute('DELETE FROM devices WHERE id=%s',(did,))
    if not cur.rowcount: raise HTTPException(404,'Device not found')
    return {'ok':True}
@app.post('/api/commands')
def create_command(b:Command,_:None=Depends(admin)):
    if b.kind not in {'rejoin','open_game'}: raise HTTPException(400,'Unsupported command')
    url=b.payload.get('url','')
    if not isinstance(url,str) or not (url.startswith('https://www.roblox.com/') or url.startswith('roblox://')): raise HTTPException(400,'Only official Roblox URLs or roblox:// links are accepted')
    with pool.connection() as c:
        if not c.execute('SELECT 1 FROM devices WHERE id=%s',(b.device_id,)).fetchone(): raise HTTPException(404,'Device not found')
        row=c.execute("INSERT INTO commands(device_id,kind,payload) VALUES(%s,%s,%s) RETURNING id",(b.device_id,b.kind,json.dumps(b.payload))).fetchone()
    return {'command_id':row['id'],'status':'queued'}
@app.get('/api/commands')
def history(_:None=Depends(admin)):
    with pool.connection() as c: return c.execute('SELECT c.id,c.device_id,d.name,c.kind,c.status,c.result,c.created_at,c.finished_at FROM commands c JOIN devices d ON d.id=c.device_id ORDER BY c.id DESC LIMIT 100').fetchall()
@app.post('/api/agent/{did}/heartbeat')
def heartbeat(did:str,b:dict,_:bool=Depends(device_auth)):
    with pool.connection() as c: c.execute("UPDATE devices SET status='online',last_seen=now(),app_version=%s WHERE id=%s",(b.get('app_version','1.0.0'),did))
    return {'ok':True}
@app.get('/api/agent/{did}/commands')
def poll(did:str,_:bool=Depends(device_auth)):
    with pool.connection() as c: return c.execute("UPDATE commands SET status='running' WHERE id IN (SELECT id FROM commands WHERE device_id=%s AND status='queued' ORDER BY id LIMIT 5) RETURNING id,kind,payload",(did,)).fetchall()
@app.post('/api/agent/{did}/commands/{cid}/result')
def result(did:str,cid:int,b:Result,_:bool=Depends(device_auth)):
    if b.status not in {'done','failed'}: raise HTTPException(400,'Invalid status')
    with pool.connection() as c: cur=c.execute("UPDATE commands SET status=%s,result=%s,finished_at=now() WHERE id=%s AND device_id=%s AND status='running'",(b.status,json.dumps(b.result),cid,did))
    if not cur.rowcount: raise HTTPException(404,'Command not found')
    return {'ok':True}
