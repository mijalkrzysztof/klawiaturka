import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const source=await fs.readFile(new URL('../zigbee2mqtt/klawiatura_universal.mjs',import.meta.url),'utf8');
// Mock only the exposes builders; execute actual converter logic.
const obj={withUnit(){return this},withValueMin(){return this},withValueMax(){return this}};
const stub="const exposes={presets:new Proxy({}, {get:()=> (...args)=>("+JSON.stringify({})+")}),access:{STATE:1,STATE_SET:3}};";
const mock="const b={withUnit(){return this},withValueMin(){return this},withValueMax(){return this}};const exposes={presets:new Proxy({}, {get:()=>()=>b}),access:{STATE:1,STATE_SET:3}};";
const code=source.replace(/^import .*;$/m,mock);
const {default:defs}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
assert(defs.length>30);
for(const d of defs){
 const [,r,c,led]=/^KB2-(\d)x(\d)-([NR])$/.exec(d.model);
 const call=n=>d.fromZigbee[0].convert(d,{device:{modelID:d.model},data:{presentValue:n}});
 for(let k=1;k<=r*c;k++)for(let a=1;a<=3;a++){
  const out=call(k*10+a);
  assert.equal(out.action,k+'_'+['','single','double','hold'][a]);assert.equal(out.kb_frame,'action');assert(out.kb_event);
 }
 assert.equal(call((r*c+1)*10+1),undefined);
 assert.equal(call(4172).battery,97);
 assert.equal(call(4172).voltage,4172);
 assert.equal(call(4172).kb_event,'');
 assert.equal(call(6000).kb_frame,'boot');
 assert.equal(d.toZigbee.length,led==='R'?1:0);
}
const d=defs.find(d=>d.model==='KB2-3x4-R');
let wrote;
await d.toZigbee[0].convertSet({write:async(...a)=>{wrote=a}},'rgb_command',8388608,{device:{modelID:d.model}});
assert.deepEqual(wrote,['genAnalogOutput',{presentValue:8388608}]);
let bind;
await d.configure({getEndpoint:()=>({bind:async(...a)=>{bind=a}})},1);
assert.deepEqual(bind,['genAnalogInput',1]);
console.log('OK:',defs.length,'wariantów, wszystkie akcje, bateria, boot, RGB write i binding (mock).');
