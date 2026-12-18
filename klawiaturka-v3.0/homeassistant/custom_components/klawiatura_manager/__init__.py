"""Local manager for KB2 keypads. No accounts or external services."""
import asyncio
import json
import logging
import re
import time
from copy import deepcopy
import voluptuous as vol
from homeassistant.components import mqtt
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP, EVENT_STATE_CHANGED
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers import config_validation as cv

DOMAIN = "klawiatura_manager"
STATE = "sensor.klawiatura_manager"
LOGGER = logging.getLogger(__name__)
MODES = ("single", "double", "hold")
SERVICES = {
    "light": ("toggle", "turn_on", "turn_off"), "switch": ("toggle", "turn_on", "turn_off"),
    "cover": ("open_cover", "close_cover", "stop_cover", "toggle"),
    "script": ("turn_on", "turn_off"), "scene": ("turn_on",),
    "fan": ("toggle", "turn_on", "turn_off"), "button": ("press",),
    "input_boolean": ("toggle", "turn_on", "turn_off"),
    "media_player": ("media_play_pause", "turn_on", "turn_off"),
    "automation": ("trigger", "turn_on", "turn_off"),
}
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({
    vol.Optional("base_topic", default="zigbee2mqtt"): cv.string,
    vol.Optional("discovery_prefix", default="homeassistant"): cv.string,
    vol.Optional("include_legacy", default=False): cv.boolean,
})}, extra=vol.ALLOW_EXTRA)
MODEL = re.compile(r"^KB2-([1-6])x([1-6])-([NR])$")
ADDR = re.compile(r"^0x[0-9a-f]{16}$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
EVENT = re.compile(r"^([1-9][0-9]*)_(single|double|hold)$")
def layout(model, legacy=False):
    m = MODEL.fullmatch(model or "")
    if m:
        r,c = int(m[1]), int(m[2])
        if r*c <= 24:
            return r,c,m[3]=="R",False
    if legacy and model in ("KLAWIATURKA-12","BeetleKeyboard12"):
        return 3,4,False,True
    return None

def rgb_code(key, color):
    n=int(color[1:],16)
    return 8388608 + (key-1)*262144 + ((n>>18)&63)*4096 + ((n>>10)&63)*64 + ((n>>2)&63)

def default_config():
    return {"actions":{}, "keys":{}, "rgb":{"enabled":False,"brightness":15,"effect":0,"timeout":5}}

class Manager:
    def __init__(self,hass,cfg):
        self.hass=hass
        self.base=cfg["base_topic"].strip("/")
        self.prefix=cfg["discovery_prefix"].strip("/")
        self.legacy=cfg["include_legacy"]
        self.devices={}
        self.config={}
        self.store=Store(hass,1,DOMAIN)
        self.lock=asyncio.Lock()
        self.tokens={}
        self.boot_tokens={}
        self.last_wake={}
        self.rgb_tasks={}
        self.rgb_dirty=set()
        self.ack={}
        self.sent={}
        self.subs=[]
    async def publish(self,topic,payload,retain=False):
        await mqtt.async_publish(self.hass,topic,json.dumps(payload,ensure_ascii=False) if not isinstance(payload,str) else payload,qos=0,retain=retain)
    def settings(self,ieee):
        return self.config.setdefault(ieee,default_config())
    def update_state(self):
        items=[]
        for ieee,dev in sorted(self.devices.items()):
            items.append({**dev,"id":ieee,"config":deepcopy(self.settings(ieee))})
        self.hass.states.async_set(STATE,str(len(items)),{"friendly_name":"Menedżer klawiatur Zigbee","devices":items,"services":SERVICES,"icon":"mdi:keyboard"})
    async def start(self,_event=None):
        data=await self.store.async_load()
        if isinstance(data,dict): self.config=data
        self.update_state()
        self.subs.append(await mqtt.async_subscribe(self.hass,self.base+"/#",self.message,qos=0))
        self.subs.append(self.hass.bus.async_listen(EVENT_STATE_CHANGED,self.state_changed))
        self.subs.append(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,self.stop))
    async def stop(self,_event):
        for task in self.rgb_tasks.values(): task.cancel()
    async def discover(self,ieee,d):
        # One distinct topic per gesture; no retained button presses.
        dev={"identifiers":["kb2_"+ieee],"name":d["name"],"manufacturer":"CustomDIY","model":d["model"]}
        for k in range(1,d["rows"]*d["cols"]+1):
            for mode in MODES:
                name=f"{k}_{mode}"
                oid=f"kb2_{ieee[2:]}_{name}"
                await self.publish(f"{self.prefix}/event/{oid}/config",{
                    "name":f"K{k:02} {mode}","unique_id":oid,"default_entity_id":"event."+oid,
                    "state_topic":f"kb2_manager/{ieee}/event/{name}","event_types":[mode],
                    "device_class":"button","device":dev},True)
    async def message(self,msg):
        if msg.topic==self.base+"/bridge/devices":
            try: raw=json.loads(msg.payload)
            except (ValueError,TypeError): return
            if not isinstance(raw,list): return
            seen={}
            for item in raw:
                if not isinstance(item,dict): continue
                ieee=item.get("ieee_address","").lower()
                model=item.get("model_id") or (item.get("definition") or {}).get("model","")
                dims=layout(model,self.legacy)
                if not ADDR.fullmatch(ieee) or not dims: continue
                r,c,rgb,legacy=dims
                name=item.get("friendly_name") or ieee
                before=self.devices.get(ieee,{})
                d={**before,"name":name,"model":model,"rows":r,"cols":c,"rgb":rgb,"legacy":legacy}
                seen[ieee]=d
                if before.get("name")!=name or before.get("model")!=model:
                    self.rgb_dirty.add(ieee)
                    self.hass.async_create_task(self.discover(ieee,d))
            self.devices=seen
            self.update_state()
            return
        ieee=next((i for i,d in self.devices.items() if msg.topic==self.base+"/"+d["name"]),None)
        if not ieee: return
        try: p=json.loads(msg.payload)
        except (ValueError,TypeError): return
        if not isinstance(p,dict): return
        d=self.devices[ieee]
        for field in ("battery","voltage","battery_low","linkquality"):
            if field in p: d[field]=p[field]
        # Never execute retained actions; new firmware adds an event token.
        if getattr(msg,"retain",False):
            self.update_state()
            return
        if "rgb_command" in p:
            self.ack[ieee]=p["rgb_command"]
        boot=p.get("kb_boot")
        if boot and boot!=self.boot_tokens.get(ieee):
            self.boot_tokens[ieee]=boot
            self.sent.pop(ieee,None)
            self.rgb_dirty.add(ieee)
        action=p.get("action")
        m=EVENT.fullmatch(action) if isinstance(action,str) else None
        token=p.get("kb_event")
        valid=bool(m and int(m[1])<=d["rows"]*d["cols"])
        if valid and not d["legacy"]:
            valid=bool(p.get("kb_frame")=="action" and token and token!=self.tokens.get(ieee))
        if valid:
            if token: self.tokens[ieee]=token
            d["last_action"]=action
            d["last_seen"]=time.time()
            self.last_wake[ieee]=time.monotonic()
            await self.publish(f"kb2_manager/{ieee}/event/{action}",{"event_type":m[2]})
            mapping=self.settings(ieee)["actions"].get(action,{})
            if mapping: self.hass.async_create_task(self.execute(mapping))
            if d["rgb"]: self.schedule_rgb(ieee)
        elif p.get("kb_frame") in ("battery","boot") and not p.get("kb_event"):
            # Battery update may be the only frame at periodic wake.
            d["last_seen"]=time.time()
            if d["rgb"] and ieee in self.rgb_dirty:
                self.last_wake[ieee]=time.monotonic()
                self.schedule_rgb(ieee)
        self.update_state()
    async def execute(self,m):
        entity=m.get("entity","")
        service=m.get("service","")
        domain=entity.split(".")[0]
        if service not in SERVICES.get(domain,()) or self.hass.states.get(entity) is None:
            return
        try:
            await self.hass.services.async_call(domain,service,{"entity_id":entity},blocking=True)
        except Exception:
            LOGGER.exception("Blad akcji %s.%s",domain,service)
    def target_color(self,ieee,key):
        cfg=self.settings(ieee)
        k=cfg["keys"].get(str(key),{})
        color=k.get("color","#168aff")
        if cfg["rgb"]["effect"]==2:
            entity=k.get("state_entity") or cfg["actions"].get(f"{key}_single",{}).get("entity")
            st=self.hass.states.get(entity) if entity else None
            if not st or st.state in ("unavailable","unknown"): return k.get("unknown_color","#ff9900")
            return color if st.state==k.get("active_state","on") else k.get("off_color","#000000")
        return color
    def state_changed(self,event):
        entity=event.data.get("entity_id","")
        if entity==STATE: return
        for ieee,d in self.devices.items():
            cfg=self.settings(ieee)
            if not d["rgb"] or cfg["rgb"]["effect"]!=2: continue
            if any(k.get("state_entity")==entity for k in cfg["keys"].values()) or any(a.get("entity")==entity for a in cfg["actions"].values()):
                self.rgb_dirty.add(ieee)
                if time.monotonic()-self.last_wake.get(ieee,-100)>4: continue
                self.schedule_rgb(ieee)
    def schedule_rgb(self,ieee):
        task=self.rgb_tasks.get(ieee)
        if task and not task.done():
            return
        self.rgb_tasks[ieee]=self.hass.async_create_task(self.sync_rgb(ieee))
    async def sync_rgb(self,ieee):
        # Sleepy devices may not receive a set immediately. Reattempt at next key wake.
        d=self.devices.get(ieee)
        if not d or not d["rgb"]: return
        cfg=self.settings(ieee)["rgb"]
        commands={"enabled":int(cfg["enabled"]),"brightness":1000+cfg["brightness"],"effect":2000+cfg["effect"],"timeout":3000+cfg["timeout"]}
        for key in range(1,d["rows"]*d["cols"]+1):
            commands[str(key)]=rgb_code(key,self.target_color(ieee,key))
        # Disable immediately; enable only after settings have been sent.
        order=["enabled"] if not cfg["enabled"] else [k for k in commands if k!="enabled"]+["enabled"]
        known=self.sent.setdefault(ieee,{})
        self.rgb_dirty.discard(ieee)
        for k in order:
            value=commands[k]
            if known.get(k)==value: continue
            # Acknowledgement from Z2M confirms the write, not physical LED output.
            self.ack.pop(ieee,None)
            await self.publish(self.base+"/"+d["name"]+"/set",{"rgb_command":value})
            for _ in range(12):
                await asyncio.sleep(.1)
                if self.ack.get(ieee)==value: break
            else:
                self.rgb_dirty.add(ieee)
                d["rgb_status"]="oczekuje na wybudzenie"
                self.update_state()
                return
            known[k]=value
        d["rgb_status"]="wysłano ustawienia"
        self.update_state()
    async def configure(self,call):
        user=await self.hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if not user or not user.is_admin: raise HomeAssistantError("Wymagany administrator HA")
        data=call.data
        ieee=data.get("device")
        d=self.devices.get(ieee)
        if not d: raise HomeAssistantError("Nieznana klawiatura")
        kind=data.get("kind")
        async with self.lock:
            cfg=self.settings(ieee); new=deepcopy(cfg)
            if kind in ("action","key"):
                key=data.get("key")
                if type(key) is not int or not 1<=key<=d["rows"]*d["cols"]: raise HomeAssistantError("Nieprawidłowy klawisz")
                if kind=="action":
                    mode=data.get("mode")
                    if mode not in MODES: raise HomeAssistantError("Nieprawidłowa akcja")
                    entity=data.get("entity","").strip(); svc=data.get("service","")
                    if entity and (self.hass.states.get(entity) is None or svc not in SERVICES.get(entity.split(".")[0],())): raise HomeAssistantError("Nieprawidłowa encja lub usługa")
                    name=f"{key}_{mode}"
                    if entity: new["actions"][name]={"entity":entity,"service":svc}
                    else: new["actions"].pop(name,None)
                else:
                    k={}
                    for attr in ("name","icon","state_entity","active_state"):
                        k[attr]=str(data.get(attr,""))[:150]
                    for attr,default in (("color","#168aff"),("off_color","#000000"),("unknown_color","#ff9900")):
                        color=data.get(attr,default)
                        if not isinstance(color,str) or not COLOR.fullmatch(color): raise HomeAssistantError("Nieprawidłowy kolor")
                        k[attr]=color
                    new["keys"][str(key)]=k
            elif kind=="rgb":
                if not d["rgb"]: raise HomeAssistantError("Brak RGB")
                vals={k:data.get(k) for k in ("enabled","brightness","effect","timeout")}
                if type(vals["enabled"]) is not bool or any(type(vals[k]) is not int or not 0<=vals[k]<=n for k,n in (("brightness",25),("effect",5),("timeout",60))): raise HomeAssistantError("Nieprawidłowe RGB")
                new["rgb"]=vals
            else: raise HomeAssistantError("Nieznany rodzaj konfiguracji")
            self.config[ieee]=new
            try:
                await self.store.async_save(self.config)
            except Exception:
                self.config[ieee]=cfg
                raise
        self.update_state()
        if d["rgb"]:
            self.rgb_dirty.add(ieee)
            self.schedule_rgb(ieee)
    async def resync(self,call):
        user=await self.hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if not user or not user.is_admin: raise HomeAssistantError("Wymagany administrator HA")
        ieee=call.data.get("device")
        if ieee in self.devices and self.devices[ieee]["rgb"]:
            self.sent.pop(ieee,None);self.rgb_dirty.add(ieee);self.schedule_rgb(ieee)

async def async_setup(hass,config):
    manager=Manager(hass,config[DOMAIN]);hass.data[DOMAIN]=manager
    hass.services.async_register(DOMAIN,"configure",manager.configure)
    hass.services.async_register(DOMAIN,"resync_rgb",manager.resync)
    if hass.is_running: await manager.start()
    else: hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED,manager.start)
    return True
