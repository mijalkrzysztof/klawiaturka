"""Simulate incoming MQTT; NOT a real HA runtime test."""
import ast, pathlib, re, asyncio, json, types, time
from copy import deepcopy
path=pathlib.Path(__file__).parents[1]/"homeassistant/custom_components/klawiatura_manager/__init__.py"
tree=ast.parse(path.read_text())
# Load actual constants, pure functions and manager class without importing HA.
names={"DOMAIN","STATE","MODES","SERVICES","MODEL","ADDR","COLOR","EVENT"}
nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets) or isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in ("Manager","layout","rgb_code","default_config")]
class FakeStore:
 def __init__(self,*a): pass
class States:
 def __init__(self):self.data={}
 def async_set(self,k,v,attrs):self.data[k]=attrs
 def get(self,k):return self.data.get(k)
class Hass:
 def __init__(self): self.states=States();self.tasks=[]
 def async_create_task(self,c):
  t=asyncio.create_task(c);self.tasks.append(t);return t
out=[]
async def publish(hass,topic,payload,**kw):out.append((topic,json.loads(payload),kw))
ns=dict(re=re,asyncio=asyncio,json=json,time=time,deepcopy=deepcopy,Store=FakeStore,mqtt=types.SimpleNamespace(async_publish=publish))
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),"exec"),ns)
async def test():
 h=Hass();m=ns["Manager"](h,{"base_topic":"zigbee2mqtt","discovery_prefix":"homeassistant","include_legacy":False})
 async def message(topic,p,retain=False):await m.message(types.SimpleNamespace(topic=topic,payload=json.dumps(p),retain=retain))
 ieee="0x0011223344556677"
 await message("zigbee2mqtt/bridge/devices",[{"ieee_address":ieee,"friendly_name":"test","model_id":"KB2-3x4-N"}],True)
 await asyncio.gather(*h.tasks)
 assert len(out)==36
 out.clear()
 await message("zigbee2mqtt/test",{"action":"9_single","kb_event":"1","kb_frame":"action"})
 assert len(out)==1 and out[0][1]=={"event_type":"single"}
 await message("zigbee2mqtt/test",{"action":"9_single","kb_event":"1","kb_frame":"action"})
 await message("zigbee2mqtt/test",{"action":"9_single","kb_event":"2","kb_frame":"action"},True)
 await message("zigbee2mqtt/test",{"action":"9_single","kb_event":"","kb_frame":"battery","voltage":4172})
 assert len(out)==1
 await message("zigbee2mqtt/test",{"action":"9_single","kb_event":"3","kb_frame":"action"})
 assert len(out)==2
 assert m.devices[ieee]["voltage"]==4172
 assert ns["layout"]("KB2-4x6-R")== (4,6,True,False)
 assert ns["layout"]("KB2-6x6-R") is None
 assert ns["rgb_code"](1,"#ff0000")==8388608+63*4096
 assert ns["rgb_code"](24,"#ffffff")<16777216
 print("OK: 36 discovery, repeated gestures, retained/repeated-token/battery ignored, RGB packet encoding.")
asyncio.run(test())
