import * as exposes from 'zigbee-herdsman-converters/lib/exposes';
const e=exposes.presets, ea=exposes.access;
const models=[];
for(let r=1;r<=6;r++) for(let c=1;c<=6;c++) if(r*c<=24)
  for(const led of ['N','R']) models.push('KB2-'+r+'x'+c+'-'+led);
const parse=(model)=>{const m=/^KB2-([1-6])x([1-6])-([NR])$/.exec(model||'');return m?{rows:+m[1],cols:+m[2],rgb:m[3]==='R'}:null;};
let sequence=0;
const fz={cluster:'genAnalogInput',type:['attributeReport'],convert:(model,msg)=>{
  const n=Number(msg.data.presentValue);
  if(!Number.isInteger(n))return;
  if(n===6000)return {kb_frame:'boot',kb_boot:Date.now()+'-'+(++sequence),kb_event:''};
  if(n>=2500&&n<=4500){const pct=Math.max(0,Math.min(100,Math.round((n-3300)/9)));return {battery:pct,voltage:n,battery_low:pct<=20,kb_frame:'battery',kb_event:''};}
  const cfg=parse(msg.device?.modelID||model?.model);
  const k=Math.floor(n/10), t={1:'single',2:'double',3:'hold'}[n%10];
  if(cfg&&k>=1&&k<=cfg.rows*cfg.cols&&t)return {action:k+'_'+t,key_code:n,kb_frame:'action',kb_event:Date.now()+'-'+(++sequence)};
}};
const tz={key:['rgb_command'],convertSet:async(entity,key,value,meta)=>{
  if(!Number.isInteger(value)||value<0||value>16777215)throw new Error('Nieprawidlowe polecenie RGB');
  if(!parse(meta.device?.modelID)?.rgb)throw new Error('Brak RGB');
  await entity.write('genAnalogOutput',{presentValue:value});
  return {state:{rgb_command:value}};
}};
export default models.map(model=>{
  const c=parse(model);
  const actions=Array.from({length:c.rows*c.cols},(_,i)=>['single','double','hold'].map(t=>(i+1)+'_'+t)).flat();
  return {zigbeeModel:[model],model,vendor:'CustomDIY',description:'Klawiatura Zigbee Universal '+c.rows+'x'+c.cols,
    fromZigbee:[fz],toZigbee:c.rgb?[tz]:[],
    exposes:[e.action(actions),e.battery(),e.numeric('voltage',ea.STATE).withUnit('mV'),e.binary('battery_low',ea.STATE,true,false),e.numeric('key_code',ea.STATE),...(c.rgb?[e.numeric('rgb_command',ea.STATE_SET).withValueMin(0).withValueMax(16777215)]:[])],
    configure:async(device,coordinatorEndpoint)=>{const ep=device.getEndpoint(1);await ep.bind('genAnalogInput',coordinatorEndpoint);}
  };
});
