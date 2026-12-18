import sys,threading, json, http.client, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import usb
class USB(unittest.TestCase):
 def test_usb(self):
    with tempfile.TemporaryDirectory() as d:
        with usb.HTTPServer(('127.0.0.1',0),usb.Server) as server:
            port=server.server_port
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def call(token,flash):
                c=http.client.HTTPConnection('127.0.0.1',port)
                c.request('POST','/build',json.dumps({'src':'#define ZIGBEE_MODE_ED','port':'/dev/cu.usbmodem123','flash':flash}),{'Origin':'http://'+usb.HOST,'Host':usb.HOST,'X-Local':token})
                r=c.getresponse()
                return r.status,json.loads(r.read())
            with patch.object(usb,'cli',return_value='/mock/arduino-cli'),patch.object(usb,'ports',return_value=['/dev/cu.usbmodem123']),patch.object(usb.subprocess,'run') as cmd:
                cmd.return_value.stdout=b'OK'
                cmd.return_value.returncode=0
                self.assertEqual(call('bad',True)[0],403)
                cmd.assert_not_called()
                for flash in [False,True]:
                    self.assertTrue(call(usb.TOKEN,flash)[1]['ok'])
                    self.assertEqual('--upload' in cmd.call_args.args[0],flash)
            server.shutdown()
if __name__=='__main__':unittest.main()
