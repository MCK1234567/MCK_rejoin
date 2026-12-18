#!/usr/bin/env python3
"""MCK-rejoin Android/Termux agent. Opens official Roblox links only."""
import os,json,time,subprocess,urllib.request,urllib.error
from pathlib import Path
CFG=Path.home()/'.mck_rejoin.json'
VERSION='1.0.0'
def request(base,path,token=None,body=None):
    data=None if body is None else json.dumps(body).encode()
    headers={'Content-Type':'application/json'}
    if token: headers['X-Device-Token']=token
    req=urllib.request.Request(base.rstrip('/')+path,data=data,headers=headers)
    with urllib.request.urlopen(req,timeout=20) as r:
        raw=r.read(); return json.loads(raw) if raw else {}
def setup():
    base=input('Backend URL (Render HTTPS or Windows LAN URL): ').strip()
    name=input('Device name: ').strip() or 'Cloud Phone'
    did=input('Device ID (blank = auto): ').strip() or None
    enroll=input('Enrollment token: ').strip()
    payload={'name':name,'enroll_token':enroll,'app_version':VERSION}
    if did: payload['device_id']=did
    data=request(base,'/api/enroll',body=payload)
    cfg={'server':base,'device_id':data['device_id'],'device_token':data['device_token']}
    CFG.write_text(json.dumps(cfg,indent=2)); os.chmod(CFG,0o600)
    print('Enrolled:',cfg['device_id']); print('Credential stored at',CFG)
def open_roblox(url):
    if not isinstance(url,str) or not (url.startswith('https://www.roblox.com/') or url.startswith('roblox://')):
        raise ValueError('Only official Roblox URLs / roblox:// links are allowed')
    subprocess.run(['am','start','-a','android.intent.action.VIEW','-d',url],check=True,timeout=25,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def main():
    import sys
    if len(sys.argv)>1 and sys.argv[1]=='setup': return setup()
    base=os.getenv('MCK_SERVER','').strip(); enroll=os.getenv('MCK_ENROLL_TOKEN','').strip()
    if not CFG.exists():
        if not base or not enroll: raise SystemExit('First run: set MCK_SERVER + MCK_ENROLL_TOKEN, then python agent.py setup')
        name=os.getenv('MCK_DEVICE_NAME','Cloud Phone'); did=os.getenv('MCK_DEVICE_ID')
        payload={'name':name,'enroll_token':enroll,'app_version':VERSION}
        if did: payload['device_id']=did
        d=request(base,'/api/enroll',body=payload); cfg={'server':base,'device_id':d['device_id'],'device_token':d['device_token']}
        CFG.write_text(json.dumps(cfg,indent=2)); os.chmod(CFG,0o600); print('Registered device:',cfg['device_id'])
    cfg=json.loads(CFG.read_text()); base=cfg['server']; did=cfg['device_id']; token=cfg['device_token']
    print('MCK-rejoin agent online:',did,'=>',base)
    while True:
        try:
            request(base,f'/api/agent/{did}/heartbeat',token,{'app_version':VERSION})
            for cmd in request(base,f'/api/agent/{did}/commands',token):
                status='done'; result={}
                try:
                    if cmd['kind'] in ('rejoin','open_game'):
                        open_roblox(cmd['payload'].get('url','')); result={'message':'Android VIEW intent sent'}
                    else: raise ValueError('Unsupported command')
                except Exception as e: status='failed'; result={'error':str(e)}
                request(base,f"/api/agent/{did}/commands/{cmd['id']}/result",token,{'status':status,'result':result})
        except Exception as e: print('Connection/agent error:',e)
        time.sleep(max(2,int(os.getenv('MCK_POLL_SECONDS','4'))))
if __name__=='__main__': main()
