"""Waits on this Mac for the browser to come back from the OTP consent page, then ends. Started by bank_watch.connect."""
import html,http.server,sys,time,urllib.parse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import bank_watch

ROOT=Path(sys.argv[1]) if len(sys.argv)>1 else None

class Back(http.server.BaseHTTPRequestHandler):
 done=False
 def log_message(self,*args):pass
 def do_GET(self):
  url=urllib.parse.urlsplit(self.path)
  if url.path!='/bank':self.send_error(404);return
  try:
   from studio import Studio
   s=Studio(ROOT) if ROOT else Studio()
   try:text=bank_watch.callback(s,'http://localhost'+self.path)['message']+' Ezt az ablakot bezárhatod.'
   finally:s.db.close()
  except Exception as exc:
   text=str(exc)[:300]
  page=('<!doctype html><meta charset="utf-8"><title>ORBIT · Bank</title><body style="font:16px -apple-system,sans-serif;margin:15vh auto;max-width:34em;padding:0 16px"><h1>ORBIT · Bank</h1><p>'+html.escape(text)+'</p>').encode()
  self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(page)));self.end_headers();self.wfile.write(page)
  Back.done=True

def main():
 try:server=http.server.HTTPServer(('127.0.0.1',bank_watch.PORT),Back)
 except OSError:return  # an earlier login is still listening; it reads the same pending login
 server.timeout=5;end=time.time()+1800
 while not Back.done and time.time()<end:server.handle_request()
 server.server_close()

if __name__=='__main__':main()
