from pathlib import Path
import json, base64, io, zipfile
root=Path(__file__).parent
src=next(root.glob('firmware/*/*.ino')).read_text()
for marker in ['ROWS=3, COLS=4','rowPins[]={21,22,23}','colPins[]={20,19,16,17}','#define HAS_RGB 0','#define LED_POWER_ACTIVE_HIGH 1']:
    assert src.count(marker)==1, marker
out=io.BytesIO()
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
    for folder in ['homeassistant','zigbee2mqtt']:
        for p in sorted((root/folder).rglob('*')):
            if p.suffix in ('.js','.mjs','.py','.json','.yaml'):
                z.write(p,p.relative_to(root))
    z.write(root/'INSTRUKCJA.md','INSTRUKCJA.md')
(root/'docs').mkdir(exist_ok=True)
page=((root/'page.html').read_text().replace('__SKETCH__',json.dumps(src).replace('<',r'\u003c')).replace('__ZIP__',base64.b64encode(out.getvalue()).decode()))

usb=io.BytesIO()
with zipfile.ZipFile(usb,'w',zipfile.ZIP_DEFLATED) as z:
    z.writestr('index.html',page.replace('__HELPER__',''))
    for f in ['USB.txt','usb.py']:z.write(root/f,f)
(root/'docs/index.html').write_text(page.replace('__HELPER__',base64.b64encode(usb.getvalue()).decode()))
(root/'Klawiaturka-USB.zip').write_bytes(usb.getvalue())
