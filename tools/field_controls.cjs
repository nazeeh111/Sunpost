/* Run the complete embedded controls against simulated DOM elements.
   Optional --canvas uses @napi-rs/canvas to exercise photograph files
   and save the actual instrument canvases. No browser or network I/O. */
'use strict';
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const page=fs.readFileSync(process.argv[2],'utf8');
const raw=page.match(/<script type="application\/json" id="job-data">([\s\S]*?)<\/script>/)[1];
const data=JSON.parse(raw);
const scripts=Array.from(page.matchAll(/<script>([\s\S]*?)<\/script>/g),v=>v[1]);
assert.equal(scripts.length,2);
const useCanvas=process.argv.includes('--canvas');
const canvas=useCanvas?require('@napi-rs/canvas'):null;
const dir=process.argv[3];
const ids=Object.create(null);
const waiting=[];
let download=null,raf=null;
class Item{
  constructor(tag){
    this.tag=tag;this.children=[];this.hidden=false;this.value='';this.checked=false;this.attrs={};
    this.dataset={};this.style={};this.classList={toggle(){}};this._text='';
  }
  set id(v){this.attrs.id=v;ids[v]=this;}
  get id(){return this.attrs.id;}
  set innerHTML(v){this._html=v;this.children=[];parse(v,this);}
  get innerHTML(){return this._html||'';}
  set textContent(v){this._text=String(v);this.children=[];}
  get textContent(){return this._text+this.children.map(a=>a.textContent).join('');}
  get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
  get firstElementChild(){return this.children[0];}
  get lastElementChild(){return this.children.at(-1);}
  setAttribute(k,v){
    this.attrs[k]=v;
    if(['value','min','max','width','height'].includes(k))this[k]=['width','height'].includes(k)?+v:v;
    if(k==='id')this.id=v;
    if(k.startsWith('data-'))this.dataset[k.slice(5)]=v;
  }
  removeAttribute(k){delete this.attrs[k];}
  append(...nodes){this.children.push(...nodes);for(const n of nodes)n.parent=this;}
  appendChild(n){this.append(n);return n;}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  querySelectorAll(tag){return this.children.flatMap(n=>[...(n.tag===tag?[n]:[]),...n.querySelectorAll(tag)]);}
  closest(tag){return (tag===this.tag||tag==='[data-view]'&&this.dataset.view)?this:null;}
  getBoundingClientRect(){return {left:0,top:0,width:this.width,height:this.height};}
  click(){if(!this.disabled&&this.onclick)return this.onclick({target:this});}
  remove(){}
  showModal(){this.open=true;}
  close(){this.open=false;}
  setPointerCapture(){}
  getContext(){
    if(canvas){
      if(!this.render)this.render=canvas.createCanvas(+this.width,+this.height);
      return this.render.getContext('2d');
    }
    return new Proxy({}, {get:()=>()=>{}});
  }
}
function parse(html,parent){
  // The harness needs elements, button groups and form values only.
  let stack=[parent];
  for(const m of html.matchAll(/<(\/?)([A-Za-z][\w-]*)\b([^>]*)>/g)){
    const [,end,tag,attr]=m;
    if(end){if(stack.length>1)stack.pop();continue;}
    const item=new Item(tag);
    for(const q of attr.matchAll(/([A-Za-z0-9-]+)="([^"]*)"/g))item.setAttribute(q[1],q[2]);
    for(const name of ['hidden','checked','readonly','disabled'])item[name]=new RegExp('(?:^|\\s)'+name+'(?:\\s|$)').test(attr);
    const p=stack.at(-1);p.append(item);
    if(tag==='option'&&(p.children.length===1||/\bselected\b/.test(attr)))p.value=item.value;
    if(!['input','br','meta','hr','img','link'].includes(tag)&&!attr.endsWith('/'))stack.push(item);
  }
}
const body=new Item('body');
parse(page.split('<body>')[1].split('<script')[0],body);
ids['job-data']=new Item('script');ids['job-data'].textContent=raw;
const document={body,createElement:t=>new Item(t),getElementById:id=>ids[id]||null,
  createTextNode:s=>{const t=new Item('text');t.textContent=s;return t;},addEventListener(){}};
const sandbox=vm.createContext({document,console,TextEncoder,Uint8Array,Blob,structuredClone,
  URL:{createObjectURL:x=>{download=x;return 'blob:local';},revokeObjectURL(){}},
  setTimeout:(f,ms)=>{if(ms<100)waiting.push(f);return 1;},clearTimeout(){},
  requestAnimationFrame:f=>{raf=f;return 1;},cancelAnimationFrame:()=>{raf=null;},
  performance:{now:()=>0},atob,btoa});
function flush(){
  while(waiting.length)waiting.shift()();
  if(ids.dialog.open&&ids.dialogError.textContent)throw Error(ids.dialogError.textContent);
}
function button(id){
  assert(ids[id]&&!ids[id].disabled,id+' unavailable');
  ids[id].click();flush();
}
function change(id,v,kind='onchange'){ids[id].value=String(v);ids[id][kind]();flush();}
function tab(id){ids.nav.onclick({target:ids.nav.querySelectorAll('button').find(b=>b.dataset.tab===id)});flush();}
function snap(id,name){
  if(!canvas)return;
  ids[id].querySelectorAll('canvas').forEach((c,i)=>fs.writeFileSync(path.join(dir,name+'-'+i+'.png'),c.render.toBuffer('image/png')));
}
function ok(){
  assert.equal(!!ids.rejected.hidden,true,ids.rejected.innerHTML.slice(0,300));
  assert.equal(!!ids.download.disabled,false);
  assert(!ids.dialog.open,ids.dialogError.textContent||ids.body.innerHTML.slice(0,200));
}
function pick(view){ids.views.onclick({target:ids.views.querySelectorAll('button').find(b=>b.dataset.view===view)});flush();}
async function run(){
  for(const script of scripts)new vm.Script(script).runInContext(sandbox);
  flush();ok();
  assert(ids.outcome.innerHTML.includes('31 days'));snap('screens','daylight');
  button('download');fs.writeFileSync(path.join(dir,'daylight.zip'),new Uint8Array(await download.arrayBuffer()));
  button('save');assert.equal(JSON.parse(await download.text()).title,data.planner.presets.daylight.title);
  button('times');assert(ids.body.innerHTML.includes('Amman'));button('close');
  button('yearSearch');assert(ids.dialog.open);
  ids.actions.lastElementChild.click();flush();
  assert(ids.seasonAnswer.innerHTML.includes('31 consecutive days'),ids.seasonAnswer.textContent);
  button('useSeason');ok();button('times');assert(ids.body.innerHTML.includes('2027-07-06'));button('close');
  button('undoProject');ok();
  button('findDates');ids.actions.lastElementChild.click();flush();
  assert(ids.destinations.innerHTML.includes('Amman')&&ids.destinations.innerHTML.includes('25 May'));
  button('travelICS');assert.equal((await download.text()).split('BEGIN:VEVENT').length-1,36);
  button('close');
  pick('cell');snap('screens','tiles');pick('dots');snap('screens','spots');pick('image');
  button('next');assert.equal(ids.dialTime.textContent,'12:27');
  button('prev');assert.equal(ids.dialTime.textContent,'12:00');
  button('play');assert(raf);raf(1300);button('play');assert(!raf);
  button('wide');button('homeDay');change('previewDate','2027-06-06');button('doScan');
  assert(ids.scanReport.innerHTML.includes('Own'));assert(!ids.scanReport.innerHTML.includes('Other site'));
  ids.sites.children[0].click();flush();assert(ids.dialog.open);
  button('invert');button('stepBack');button('duplicate');button('dropFrame');
  ids.drawCanvas.onkeydown({key:' ',preventDefault(){}});button('stepBack');
  ids.actions.lastElementChild.click();flush();ok();
  button('settings');ids.actions.lastElementChild.click();flush();ok();
  change('recipe','conflict');assert(!ids.rejected.hidden&&ids.rejected.innerHTML.includes('Tested alternative'));
  button('applyChange');ok();
  change('recipe','voyage');ok();button('pagePair');ok();
  button('guide');button('close');
  tab('clock');snap('clockScreens','annual');
  button('aics');assert.equal((await download.text()).split('BEGIN:VEVENT').length-1,5);
  button('acsv');assert((await download.text()).includes('solar_time'));
  change('timeBasis','wall');change('exposureMode','cloud');change('clockDial',721,'oninput');
  button('drawAnnual');ids.actions.children[0].click();flush();button('invert');button('stepBack');ids.actions.lastElementChild.click();flush();
  button('clockKit');fs.writeFileSync(path.join(dir,'annual.zip'),new Uint8Array(await download.arrayBuffer()));
  tab('read');assert(ids.diagnosis.innerHTML.includes('Separated'));
  change('readerMode','fault');assert(ids.diagnosis.innerHTML.includes('Separated'));
  change('readerMode','even');assert(ids.diagnosis.innerHTML.includes('No reliable'));
  if(useCanvas){
    const result=JSON.parse(fs.readFileSync('meridian/readback/readback.json','utf8'));
    const photo=Object.values(result).find(o=>o?.corners);
    const measure=vm.runInContext('measureFrame',sandbox);
    const instance=vm.runInContext('fieldModel',sandbox)(data);
    for(const [name,expected] of Object.entries(photo.tests)){
      const image=await canvas.loadImage('meridian/readback/'+name+'.png');
      const g=canvas.createCanvas(image.width,image.height).getContext('2d');
      g.drawImage(image,0,0);
      const v=measure(g.getImageData(0,0,image.width,image.height),photo.corners,18,11);
      const fit=instance.witness(v.levels.slice(-18),photo.epsilon,instance.trial(),v.levels.slice(0,-18));
      const status=v.clip>0?'clipping risk':fit.status;
      console.log('photograph',name,status,v.clip>0?null:fit.slot);
      assert.equal(status,expected.status);assert.equal(v.clip>0?null:fit.slot,expected.slot);
    }
  }
  tab('survey');button('paperPrint');assert((await download.text()).includes('297mm'));
  change('paperMode','survey');assert(ids.paperResult.innerHTML.includes('True north'),ids.paperResult.innerHTML.slice(0,220));
  snap('survey','shadow');
  change('paperMode','aim');button('calculate');assert(ids.paperResult.innerHTML.includes('True north'));
  tab('plan');ok();
  console.log('Embedded control checks passed.'+(useCanvas?' Rendered canvas instrumentation.':' Mocked drawing calls.'));
}
run().catch(e=>{console.error(e);process.exitCode=1;});
