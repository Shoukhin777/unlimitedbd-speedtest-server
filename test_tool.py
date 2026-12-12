# Created and owned by Shoukhin.
import unittest,json,threading,socket
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from tool import Server,LOOPBACK,MAX_BYTES,MAX_HANDLERS,valid_token
TOKEN="synthetic_test_token_"+"x"*24
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=Server(0,TOKEN);cls.port=cls.server.server_port
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(5)
    def request(self,method,path,body=None,auth=True,headers=None):
        h={"X-Speedtest-Token":TOKEN} if auth else {}
        h.update(headers or {})
        c=HTTPConnection(LOOPBACK,self.port,timeout=5)
        try:
            c.request(method,path,body=body,headers=h);r=c.getresponse();return r.status,r.read(),dict(r.getheaders())
        finally:c.close()
    def test_loopback(self):self.assertEqual(self.server.server_address[0],LOOPBACK)
    def test_page(self):
        status,data,h=self.request("GET","/",auth=False);self.assertEqual(status,200);self.assertIn(b'id="form"',data);self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"]);self.assertNotIn(TOKEN.encode(),data)
    def test_assets(self):
        for path in ("/app.js","/style.css"):self.assertEqual(self.request("GET",path,auth=False)[0],200)
    def test_auth(self):
        self.assertEqual(self.request("GET","/api/latency",auth=False)[0],401)
        self.assertEqual(self.request("GET","/api/latency",headers={"X-Speedtest-Token":"x"*32})[0],401)
    def test_host(self):self.assertEqual(self.request("GET","/",headers={"Host":"untrusted.test"})[0],403)
    def test_origin(self):self.assertEqual(self.request("GET","/api/latency",headers={"Origin":"https://untrusted.test"})[0],403)
    def test_latency(self):self.assertEqual(json.loads(self.request("GET","/api/latency")[1]),{"ok":True})
    def test_download(self):
        code,data,h=self.request("GET","/api/download?bytes=65537");self.assertEqual(code,200);self.assertEqual(len(data),65537);self.assertEqual(h["Content-Length"],"65537");self.assertNotEqual(data,bytes(len(data)))
    def test_bad_download(self):
        for q in ("bytes=0","bytes=1&bytes=2","bytes=-1","bytes="+str(MAX_BYTES+1),"other=1"):
            self.assertEqual(self.request("GET","/api/download?"+q)[0],400)
    def test_upload(self):
        code,data,_=self.request("POST","/api/upload",b"x"*131073,headers={"Content-Type":"application/octet-stream"});self.assertEqual((code,json.loads(data)),(200,{"received":131073}))
    def test_oversize(self):self.assertEqual(self.request("POST","/api/upload",b"",headers={"Content-Type":"application/octet-stream","Content-Length":str(MAX_BYTES+1)})[0],413)
    def test_type(self):self.assertEqual(self.request("POST","/api/upload",b"")[0],415)
    def test_rejected_body(self):
        # A socket closed with unread request bytes may reset rather than
        # deliver the HTTP rejection on some platforms (notably Windows).
        try:self.assertEqual(self.request("POST","/api/upload",b"x"*65536)[0],415)
        except (ConnectionResetError,ConnectionAbortedError):pass
    def test_chunked(self):self.assertEqual(self.request("POST","/api/upload",b"",headers={"Content-Type":"application/octet-stream","Transfer-Encoding":"chunked"})[0],400)
    def test_parallel_download(self):
        with ThreadPoolExecutor(max_workers=4) as p:
            results=list(p.map(lambda _:self.request("GET","/api/download?bytes=131073"),range(4)))
        self.assertEqual(sum(len(r[1]) for r in results),4*131073);self.assertTrue(all(r[0]==200 for r in results))
    def test_parallel_upload(self):
        with ThreadPoolExecutor(max_workers=4) as p:
            results=list(p.map(lambda _:self.request("POST","/api/upload",b"x"*131073,headers={"Content-Type":"application/octet-stream"}),range(4)))
        self.assertTrue(all(r[0]==200 and json.loads(r[1])["received"]==131073 for r in results))
    def test_concurrency_gate(self):
        held=0
        try:
            for _ in range(MAX_HANDLERS):
                self.assertTrue(self.server.slots.acquire(timeout=2));held+=1
            # Overload rejection happens before request parsing. No request
            # body is sent, avoiding an OS-dependent unread-data TCP reset.
            with socket.create_connection((LOOPBACK,self.port),timeout=5) as connection:
                with connection.makefile("rb") as stream:
                    self.assertTrue(stream.readline(1024).startswith(b"HTTP/1.0 503 "))
        finally:
            for _ in range(held):self.server.slots.release()
    def test_unknown(self):self.assertEqual(self.request("GET","/unknown")[0],404)
    def test_invalid_token(self):
        for t in (None,"x","é"*40,"x"*129,"a b"*20):
            with self.assertRaises(ValueError):valid_token(t)
