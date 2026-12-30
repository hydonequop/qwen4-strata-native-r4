"""LAN inference only. Keep the packaged server and its control API on loopback."""
import hmac
import http.client
import http.server
import ipaddress
import os
import socket
import threading
import time
import sys
from pathlib import Path

IP=os.environ.get('R4_BIND','127.0.0.1')
PORT=8095
NET=ipaddress.ip_network(os.environ.get('R4_SUBNET','127.0.0.0/8'))
if ipaddress.ip_address(IP) not in NET or not NET.is_private or IP=='0.0.0.0':raise SystemExit('Use a local address and matching private subnet')
BACKEND=('127.0.0.1',18098)
GET={'/v1','/v1/models','/v1/models/r4-stock'}
POST={'/v1/chat/completions','/v1/responses','/v1/messages','/v1/messages/count_tokens'}
READY=threading.Event()
CAP=64*1024*1024

class Listener(http.server.ThreadingHTTPServer):
    allow_reuse_address=False
    request_queue_size=16
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
    def verify_request(self,request,client):
        request.settimeout(60)
        return ipaddress.ip_address(client[0]) in NET

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def fail(self,status,msg):
        self.close_connection=True
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Connection','close')
        self.end_headers()
        self.wfile.write(('{"error":{"message":"'+msg+'"}}').encode())
    def do_GET(self):self.forward(GET)
    def do_POST(self):self.forward(POST)
    def forward(self,allowed):
        self.close_connection=True
        path=self.path.partition('?')[0].rstrip('/')
        if path not in allowed:return self.fail(404,'Unknown inference route')
        auth=self.headers.get('Authorization','')
        token=auth[7:] if auth[:7].lower()=='bearer ' else self.headers.get('x-api-key','')
        if not hmac.compare_digest(token.encode(),self.server.key.encode()):
            return self.fail(401,'API key required')
        if not READY.is_set():return self.fail(503,'R4 is starting')
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))>1:
            return self.fail(400,'Send one Content-Length')
        data=None
        if self.command=='POST':
            try:size=int(self.headers.get('Content-Length','0'))
            except ValueError:return self.fail(400,'Invalid length')
            if not 0<size<=CAP:return self.fail(413,'Expected a non-empty JSON request up to 64 MiB')
            data=self.rfile.read(size)
            if len(data)!=size:return self.fail(400,'Incomplete body')
        headers={'Authorization':'Bearer '+self.server.key,'Content-Type':'application/json'}
        for k in ('Accept','anthropic-version','anthropic-beta'):
            if k in self.headers:headers[k]=self.headers[k]
        conn=http.client.HTTPConnection(*BACKEND,timeout=1800)
        sent=False
        try:
            conn.request(self.command,'/v1/models' if path=='/v1' else path,data,headers)
            with conn.getresponse() as r:
                self.send_response(r.status)
                self.send_header('Content-Type',r.getheader('Content-Type','application/json'))
                self.send_header('Connection','close')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                sent=True
                while packet:=r.read1(65536):
                    self.wfile.write(packet)
        except (OSError,http.client.HTTPException):
            if not sent:self.fail(502,'Backend unavailable')
        finally:conn.close()

def watch(key):
    while not READY.is_set():
        c=http.client.HTTPConnection(*BACKEND,timeout=3)
        try:
            c.request('GET','/v1/models',headers={'Authorization':'Bearer '+key})
            with c.getresponse() as r:
                if r.status==200 and b'r4-stock' in r.read():
                    READY.set()
                    print(f'LAN ready: http://{IP}:{PORT}/v1    Model: r4-stock    Context: 256K    Ctrl+C to stop.',flush=True)
                    return
        except (OSError,http.client.HTTPException):pass
        finally:c.close()
        time.sleep(1)

LAN_CONTEXT=262144

def lan_profile(read):
    # Keep the checksummed local profile untouched. Override only the
    # in-memory copy used to generate the LAN process's run configuration.
    def load(name):
        cfg=read(name)
        if name=='profile.json':
            args=cfg['args']
            if args.count('--max-context')!=1:raise SystemExit('Bad R4 context profile')
            args[args.index('--max-context')+1]=str(LAN_CONTEXT)
        return cfg
    return load

def main():
    import host
    host.read=lan_profile(host.read)
    key=os.environ.get('STRATA_API_KEY','')
    os.environ['STRATA_API_KEY']=key
    import secrets
    os.environ['POLYSTRATA_MANAGER_TOKEN']=secrets.token_urlsafe(32)
    if len(key)<24 or not key.isascii() or not key.isalnum() and not all(c.isalnum() or c in '_-' for c in key):raise SystemExit('Missing key')
    with Listener((IP,PORT),Handler) as api:
        api.key=key
        print(f'Loading R4 Agent (256K) for http://{IP}:{PORT}/v1 ...',flush=True)
        threading.Thread(target=api.serve_forever,daemon=True).start()
        threading.Thread(target=watch,args=(key,),daemon=True).start()
        try:return host.main()
        finally:
            READY.clear()
            api.shutdown()

if __name__=='__main__':raise SystemExit(main())
