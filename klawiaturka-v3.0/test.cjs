const fs=require('fs'),assert=require('assert'),js=fs.readFileSync('docs/index.html','utf8').split('<script>')[1].split('</script>')[0];
const elements={},document={getElementById:id=>elements[id]??={checked:false}};
new Function('document','assert','fs',js.split('const token=')[0]+`
size=[3,4];pins=[[21,22,23],[20,19,16,17]];
assert.equal(generate(config()),fs.readFileSync('firmware/klawiatura_universal/klawiatura_universal.ino','utf8'));
$('flip').checked=true;assert(generate(config()).includes('colPins[]={17,16,19,20}'));$('flip').checked=false;
pins[0][0]=20;assert(config().error);pins[0][0]=6;$('rgb').checked=true;$('confirm').checked=true;assert(config().error);pins[0][0]='';assert(config().error);
let n=0;
for(let r=1;r<=6;r++)for(let c=1;c<=6;c++)if(r*c<=24)for(const rgb of [true,false]){
size=[r,c];pins=[[21,22,23,1,2,3],[20,19,16,17,18,6]];
if(c===6){pins[1][5]=3}
$('rgb').checked=rgb;const code=generate(config());
assert(code.includes('ROWS='+r+', COLS='+c));assert(code.includes('#define HAS_RGB '+Number(rgb)));
assert(code.includes('rowPins[]={'+pins[0].slice(0,r).join(',')+'}'));assert(code.includes('colPins[]={'+pins[1].slice(0,c).join(',')+'}'));n++
}
assert.equal(n,64);console.log(n,'OK');
`)(document,assert,fs)
new Function('document','assert',js.split('const token=')[0]+js.slice(js.indexOf('const options='),js.indexOf('let busy='))+`
const p={version:3,size:[3,4],pins:[[21,22,23],[20,19,16,17]],fx:4,sleep:false,after:false,flip:true,rgb:true,low:false,dbl:425,hold:950,idle:10,period:120,bright:15,off:5,color:'#ff0022'};
for(const id of options)Object.assign($(id),{min:0,max:5000});
const result=tune(source,JSON.parse(JSON.stringify(p)));
for(const term of ['DOUBLE_MS=425','HOLD_MS=950','IDLE_MS=10000','120UL*60UL','if (false && pendingBattery','ENABLE_LOW_POWER=false','effect=4','c=0xff0022','rgbEnabled=true'])assert(result.includes(term),term);
assert.throws(()=>validate({...p,size:[6,6]}));
console.log('Profile OK');
`)(document,assert)
