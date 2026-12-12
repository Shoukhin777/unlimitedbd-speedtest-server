# Created and owned by Shoukhin.
"""Authenticated loopback-first browser speed-test server."""
import argparse,hmac,json,os,re,socket,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs

LOOPBACK="127.0.0.1"
MAX_BYTES=8*1024*1024
MAX_HANDLERS=12
CHUNK=65536
PAGE="""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UnlimitedBD Speedtest Server</title><link rel="stylesheet" href="/style.css"><script defer src="/app.js"></script></head>
<body><main><h1>UnlimitedBD Speedtest Server</h1><p>Authenticated local browser measurement. Run only on a server you are authorized to test.</p>
<form id="form"><label>Access token <input id="token" type="password" autocomplete="off" required maxlength="128"></label>
<label>MiB per stream <input id="size" type="number" min="1" max="8" value="1" required></label>
<label>Parallel streams <input id="streams" type="number" min="1" max="4" value="2" required></label>
<button id="start" type="submit">Run test</button><button id="cancel" type="button" disabled>Cancel</button></form>
<pre id="result" aria-live="polite" data-state="idle">Ready. No test is run automatically.</pre>
<p>Rates are application payload megabits per second (decimal). Browser and server processing are included. This is not a certified Internet speed measurement.</p>
<footer>Created and owned by Shoukhin.</footer></main></body></html>"""
CSS="""*{box-sizing:border-box}body{font:16px system-ui,sans-serif;color:#172b40;background:#f2f5f8;margin:0}main{max-width:760px;margin:3rem auto;padding:1.5rem;background:white;border-radius:12px}h1{font-size:1.8rem}form{display:grid;gap:12px}label{display:grid;gap:4px}input,button{font:inherit;padding:10px;border:1px solid #8c9bae;border-radius:6px}button{background:#173a5e;color:white}button:disabled{opacity:.5}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f8;padding:1rem}footer{font-size:.85rem;color:#46596a}"""
JS="""'use strict';
const form=document.getElementById('form'),out=document.getElementById('result'),start=document.getElementById('start'),cancel=document.getElementById('cancel');
let controller=null;
function state(s,value){out.dataset.state=s;out.textContent=typeof value==='string'?value:JSON.stringify(value,null,2)}
function validInt(v,lo,hi){const n=Number(v);if(!Number.isInteger(n)||n<lo||n>hi)throw Error('Invalid test size');return n}
async function request(path,token,signal,options={}){
 const headers=Object.assign({'X-Speedtest-Token':token},options.headers||{});
 const r=await fetch(path,Object.assign({},options,{headers,signal,cache:'no-store',credentials:'omit',redirect:'error'}));
 if(!r.ok)throw Error('Server rejected measurement (HTTP '+r.status+')');return r;
}
async function down(n,token,signal){
 const r=await request('/api/download?bytes='+n,token,signal);
 if(r.headers.get('Content-Length')!==String(n)||!r.body)throw Error('Unexpected download response');
 const reader=r.body.getReader();let count=0;
 try{while(true){const item=await reader.read();if(item.done)break;count+=item.value.byteLength;if(count>n)throw Error('Oversize response');}}
 finally{reader.releaseLock()}
 if(count!==n)throw Error('Incomplete download');return count;
}
async function up(payload,token,signal){
 const r=await request('/api/upload',token,signal,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:payload});
 const x=await r.json();if(!x||x.received!==payload.byteLength)throw Error('Upload acknowledgement mismatch');return x.received;
}
async function phase(mode,n,streams,token,signal,payload){
 const t=performance.now(),results=await Promise.all(Array.from({length:streams},()=>mode==='download'?down(n,token,signal):up(payload,token,signal)));
 const elapsed=performance.now()-t,total=results.reduce((a,b)=>a+b,0);
 if(elapsed<=0||total!==n*streams)throw Error('Invalid measurement');
 return {bytes:total,elapsed_ms:elapsed,mbps:total*8/elapsed/1000};
}
form.addEventListener('submit',async e=>{
 e.preventDefault();if(controller)return;
 const token=document.getElementById('token').value;
 controller=new AbortController();const own=controller;const timeout=setTimeout(()=>own.abort(),45000);
 start.disabled=true;cancel.disabled=false;state('running','Measuring HTTP latency, download and upload...');
 try{
  const n=validInt(document.getElementById('size').value,1,8)*1048576,streams=validInt(document.getElementById('streams').value,1,4);
  const samples=[];
  for(let i=0;i<5;i++){const t=performance.now();const r=await request('/api/latency',token,own.signal);await r.text();samples.push(performance.now()-t)}
  samples.sort((a,b)=>a-b);
  const download=await phase('download',n,streams,token,own.signal);
  const payload=new Uint8Array(n);for(let i=0;i<n;i+=65536)crypto.getRandomValues(payload.subarray(i,Math.min(n,i+65536)));
  const upload=await phase('upload',n,streams,token,own.signal,payload);
  state('done',{streams,bytes_per_stream:n,median_http_rtt_ms:samples[2],download,upload,scope:'application-payload'});
 }catch(error){own.abort();state('error',error.name==='AbortError'?'Measurement cancelled or timed out.':String(error.message||'Measurement failed'))}
 finally{clearTimeout(timeout);controller=null;start.disabled=false;cancel.disabled=true}
});
cancel.addEventListener('click',()=>{if(controller)controller.abort()});
"""
def valid_token(token):
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}",token):
        raise ValueError("access token must be 32 to 128 URL-safe ASCII characters")
    return token

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    server_version="UnlimitedBDSpeedtest"
    sys_version=""
    def log_message(self,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(5)
    def headers_only(self,status,n,content_type):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(n))
        self.send_header("Cache-Control","no-store, no-transform")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Connection","close")
        self.end_headers()
    def reply(self,status,data=b"",ctype="application/json"):
        self.headers_only(status,len(data),ctype)
        if data:self.wfile.write(data)
    def allowed_origin(self):
        host=self.headers.get_all("Host",[])
        origins=self.headers.get_all("Origin",[])
        return len(host)==1 and host[0] in self.server.allowed_hosts and (not origins or len(origins)==1 and origins[0] in self.server.allowed_origins)
    def auth(self):
        tokens=self.headers.get_all("X-Speedtest-Token",[])
        return len(tokens)==1 and bool(re.fullmatch(r"[A-Za-z0-9_-]{32,128}",tokens[0])) and hmac.compare_digest(tokens[0],self.server.access_token)
    def gate(self):
        if not self.allowed_origin():
            self.reply(403);return False
        if not self.auth():
            self.reply(401);return False
        return True
    def do_GET(self):
        if not self.allowed_origin():self.reply(403);return
        if self.path=="/":
            self.reply(200,PAGE.encode("utf-8"),"text/html; charset=utf-8");return
        if self.path=="/style.css":
            self.reply(200,CSS.encode("utf-8"),"text/css; charset=utf-8");return
        if self.path=="/app.js":
            self.reply(200,JS.encode("utf-8"),"text/javascript; charset=utf-8");return
        try:parts=urlsplit(self.path)
        except ValueError:self.reply(400);return
        if parts.scheme or parts.netloc or parts.fragment:self.reply(400);return
        if parts.path not in ("/api/download","/api/latency"):self.reply(404);return
        if not self.gate():return
        if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length"):self.reply(400);return
        if parts.path=="/api/latency":
            if parts.query:self.reply(400);return
            self.reply(200,b'{"ok":true}');return
        try:
            q=parse_qs(parts.query,strict_parsing=True,max_num_fields=1)
            if set(q)!={"bytes"} or len(q["bytes"])!=1 or not re.fullmatch(r"[0-9]{1,8}",q["bytes"][0]):raise ValueError
            n=int(q["bytes"][0])
            if not 1<=n<=MAX_BYTES:raise ValueError
        except ValueError:self.reply(400);return
        self.headers_only(200,n,"application/octet-stream")
        deadline=time.monotonic()+20
        while n:
            left=deadline-time.monotonic()
            if left<=0:return
            self.connection.settimeout(min(5,left))
            size=min(n,CHUNK);self.wfile.write(os.urandom(size));n-=size
    def do_POST(self):
        if self.path!="/api/upload":self.reply(404);return
        if not self.gate():return
        if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect"):self.reply(400);return
        content=self.headers.get_all("Content-Type",[])
        if content!=["application/octet-stream"]:self.reply(415);return
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,8}",lengths[0]):self.reply(400);return
        n=int(lengths[0])
        if n>MAX_BYTES:self.reply(413);return
        if n<1:self.reply(400);return
        remaining=n;deadline=time.monotonic()+20
        while remaining:
            left=deadline-time.monotonic()
            if left<=0:return
            self.connection.settimeout(min(5,left))
            # read1 avoids waiting for an entire block before rechecking the deadline.
            block=self.rfile.read1(min(remaining,CHUNK))
            if not block:self.reply(400);return
            remaining-=len(block)
        self.reply(200,json.dumps({"received":n}).encode("ascii"))
    def do_OPTIONS(self):self.reply(405)

class Server(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=16
    def __init__(self,port,token):
        if type(port) is not int or not 0<=port<=65535:raise ValueError("invalid port")
        self.access_token=valid_token(token);self.slots=threading.BoundedSemaphore(MAX_HANDLERS)
        super().__init__((LOOPBACK,port),Handler)
        self.allowed_hosts={f"{LOOPBACK}:{self.server_port}",f"localhost:{self.server_port}"}
        self.allowed_origins={"http://"+h for h in self.allowed_hosts}
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            try:request.settimeout(1);request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:pass
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()
    def handle_error(self,request,address):pass

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",type=int,default=8765);a=p.parse_args()
    try:
        with Server(a.port,os.environ.get("SPEEDTEST_ACCESS_TOKEN")) as server:
            print("Open http://"+LOOPBACK+":"+str(server.server_port)+"/",flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
    except (OSError,ValueError):p.error("server startup refused; check local port and access token")
if __name__=="__main__":main()
