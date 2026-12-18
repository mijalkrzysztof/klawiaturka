"""Lokalny konfigurator USB dla macOS. Wymaga Pythona 3 i Arduino CLI."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import webbrowser, subprocess, shutil, tempfile, secrets, json, glob, os

HOST='127.0.0.1:8765'
TOKEN=secrets.token_hex(24)
FQBN='esp32:esp32:esp32c6:ZigbeeMode=ed,PartitionScheme=zigbee,CDCOnBoot=cdc'
def cli():
    return shutil.which('arduino-cli') or next((p for p in [
        '/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli',
        '/opt/homebrew/bin/arduino-cli','/usr/local/bin/arduino-cli'] if os.access(p,os.X_OK)),None)
def ports():
    return sorted(glob.glob('/dev/cu.usbmodem*')+glob.glob('/dev/cu.usbserial*')+glob.glob('/dev/cu.SLAB_USBtoUART*'))
def run(data):
    tool=cli()
    if not tool: return dict(ok=False,log='Brak Arduino CLI. Zainstaluj Arduino CLI lub użyj Arduino IDE.')
    if data['port'] not in ports(): raise ValueError('Odłączony port USB')
    src=data['src']
    if not isinstance(src,str) or len(src)>40000 or 'ZIGBEE_MODE_ED' not in src: raise ValueError('Błędny szkic')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'klawiatura_universal'
        folder.mkdir()
        (folder/'klawiatura_universal.ino').write_text(src,encoding='utf8')
        args=[tool]
        cfg=Path.home()/'.arduinoIDE/arduino-cli.yaml'
        if cfg.is_file(): args+=['--config-file',str(cfg)]
        args+=['compile','--fqbn',FQBN]
        if data['flash'] is True: args+=['--upload','--port',data['port']]
        r=subprocess.run(args+[str(folder)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=600)
        return dict(ok=r.returncode==0,log=r.stdout.decode(errors='replace')[-5000:])
class Server(BaseHTTPRequestHandler):
    def reply(self,obj,status=200,html=False):
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; default-src 'self' 'unsafe-inline' blob:; base-uri 'none'")
        self.end_headers()
        self.wfile.write((obj if html else json.dumps(obj)).encode())
    def do_GET(self):
        if self.headers.get('Host')!=HOST or self.path!='/':return self.reply({},404)
        self.reply(Path(__file__).with_name('index.html').read_text(encoding='utf8').replace('LOCAL_TOKEN_PLACEHOLDER',TOKEN),html=True)
    def do_POST(self):
        if (self.headers.get('Host')!=HOST or self.headers.get('Origin')!='http://'+HOST or
            self.headers.get('X-Local')!=TOKEN or self.path not in ('/ports','/build')):return self.reply({},403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<60000:raise ValueError('Rozmiar danych')
            data=json.loads(self.rfile.read(n))
            self.reply(dict(ports=ports(),cli=bool(cli())) if self.path=='/ports' else run(data))
        except Exception as e:self.reply(dict(ok=False,log=str(e)),400)
if __name__=='__main__':
    with HTTPServer(('127.0.0.1',8765),Server) as server:
        print('Konfigurator działa na http://'+HOST+'  •  Ctrl+C kończy pracę.')
        webbrowser.open('http://'+HOST)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
