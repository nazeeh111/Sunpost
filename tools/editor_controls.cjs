/* Unit tests for the event handlers with in-memory elements and mocked I/O.
   No browser, rendering engine, file navigation, or actual downloads. */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const page=fs.readFileSync(process.argv[2],'utf8');
const source=page.split('<script id="edition" type="application/json">')[1].split('</script>')[0];
const d=JSON.parse(source),scripts=Array.from(page.matchAll(/<script>([\s\S]*?)<\/script>/g),x=>x[1]);
assert.equal(scripts.length,2);
let blob=null,raf=null,clock=0;
class Item {
  constructor(tag) {
    this.tag=tag;this.children=[];this.textContent='';this.attrs={};this.style={setProperty:()=>{}};
    this.classList={toggle:()=>{}};this.renders=0;
  }
  append(...kids){this.children.push(...kids);}
  replaceChildren(...kids){this.children=[...kids];}
  get firstElementChild(){return this.children[0];}
  get lastElementChild(){return this.children.at(-1);}
  setAttribute(k,v){this.attrs[k]=String(v);}
  getBoundingClientRect(){return {width:d.width*10,height:d.height*10,left:0,top:0};}
  setPointerCapture(){}
  focus(){}
  remove(){}
  click(){if(!this.disabled&&this.onclick)return this.onclick();}
  getContext(){const canvas=this;return {
    fillRect(){canvas.renders++;},strokeRect(){},fillText(){},drawImage(){},
    getImageData(){const a=new Uint8Array(4*d.width*d.height).fill(255);a[3]=0;return {data:a};}
  };}
}
async function main(){
  const ids={};
  for(const item of page.matchAll(/<([A-Za-z0-9]+)\b[^>]*\sid="([A-Za-z0-9-]+)"/g)){
    assert(!ids[item[2]],'duplicate id');ids[item[2]]=new Item(item[1]);
  }
  const button=ids.play,svg=new Item('svg');
  svg.append(new Item('path'));button.append(svg,new Item('span'));ids.edition.textContent=source;
  const document={body:new Item('body'),createElement:t=>new Item(t),
    getElementById:id=>{assert(ids[id],'unknown id '+id);return ids[id];},
    addEventListener:(k,f)=>{document[k]=f;}};
  const globals={document,console,TextEncoder,Uint8Array,atob,Blob,URL:{
      createObjectURL(b){blob=b;return 'memory:';},revokeObjectURL(){}},
    createImageBitmap:async()=>({width:d.width,height:d.height,close:()=>{}}),
    requestAnimationFrame:fn=>{raf=fn;return 1;},cancelAnimationFrame:()=>{raf=null;},
    setTimeout:(f,ms)=>{if(ms===40)f();return 1;},clearTimeout(){},performance:{now:()=>clock}};
  const context=vm.createContext(globals);
  for(const code of scripts)new vm.Script(code).runInContext(context);
  const save=async()=>{ids.save.click();return JSON.parse(await blob.text());};
  const original=await save();
  assert.deepEqual(original.frames,d.source);
  assert.equal(ids.cities.children.length,4);
  assert.equal(ids.outputs.children.length,4);
  assert.equal(ids.strip.children.length,7);
  assert.equal(ids.input.width/ids.input.height,48/30);
  assert.equal(ids.clock.textContent,'13:01 UTC');
  assert(ids.input.renders>1440&&ids.pixel.renders>0);
  const selected=1+7+3;
  ids.invert.click();
  let changed=await save();
  assert.notEqual(original.frames[selected],changed.frames[selected]);
  assert.equal(original.frames[0],changed.frames[0]);
  ids.undo.click();
  assert.deepEqual(await save(),original);
  ids.redo.click();assert.deepEqual(await save(),changed);
  ids.undo.click();
  ids.cities.children[3].click();assert.equal(ids.strip.children.length,1);
  ids.empty.click();assert.equal((await save()).frames[0],'0'.repeat(1440));
  const pointer=(x,y)=>({pointerId:42,pointerType:'mouse',clientX:x,clientY:y,button:0,preventDefault(){}});
  ids.input.onpointerdown(pointer(0,0));ids.input.onpointermove(pointer(95,0));
  ids.input.onpointerup(pointer(95,0));
  assert.equal((await save()).frames[0].slice(0,11),'11111111110');
  ids.erase.click();ids.input.onpointerdown(pointer(0,0));ids.input.onpointerup(pointer(0,0));
  assert.equal((await save()).frames[0][0],'0');
  ids.input.onkeydown({key:' ',preventDefault(){}});
  assert.equal((await save()).frames[0][0],'1');
  ids.copy.click();ids.outputs.children[0].click();ids.paste.click();
  assert.equal((await save()).frames[4],(await save()).frames[0]);
  await ids.file.onchange({target:{files:[{size:100,text:async()=>JSON.stringify(original)}]}});
  assert.deepEqual(await save(),original);
  await ids.file.onchange({target:{files:[{size:1,text:async()=>'#'}]}});
  assert.deepEqual(await save(),original);
  ids.time.value='0';ids.time.oninput();assert.equal(ids.clock.textContent,'12:25 UTC');
  await ids.images.onchange({target:{files:[{name:'x.png',type:'image/png'}]}});
  assert.equal((await save()).frames[1],'0'+'1'.repeat(1439));
  ids.restore.click();assert.deepEqual(await save(),original);
  ids.play.click();assert.equal(typeof raf,'function');
  clock=4800;raf(clock);assert.equal(ids.clock.textContent,'13:01 UTC');
  clock=10000;raf(clock);assert.equal(ids.clock.textContent,'13:37 UTC');
  assert.equal(raf,null);
  ids.strip.children[1].click();
  assert.equal(ids.clock.textContent,'12:37 UTC');
  assert.deepEqual(await save(),original);
  ids.noBeam.click();
  assert.equal(ids.sunWeight.textContent,"0% sun");
  const readings=()=>ids.outputs.children.map(c=>c.lastElementChild.lastElementChild.textContent);
  assert.equal(new Set(readings()).size,1);
  ids.mix.value="500";ids.mix.oninput();
  assert.equal(ids.sunWeight.textContent,"25.0% sun");
  assert(ids.readout.textContent.includes("20,000 lx direct"));
  ids.fullBeam.click();
  assert.equal(ids.sunWeight.textContent,"100% sun");
  assert(new Set(readings()).size>1);
  assert.deepEqual(await save(),original);
  await ids.export.click();
  assert.equal(blob.type,'application/zip');
  const kit=Buffer.from(await blob.arrayBuffer());
  assert.equal(kit.readUInt32LE(0),0x04034b50);
  assert.equal(kit.readUInt32LE(kit.length-22),0x06054b50);
  if(process.argv[3])assert.deepEqual(kit,fs.readFileSync(process.argv[3]));
  console.log(JSON.stringify({mode:"Mocked event handlers only",start:"12:25 UTC",end:"13:37 UTC",export_bytes:kit.length,
    checks:["startup","all tracks","stroke interpolation","eraser","keyboard toggle","copy","paste",
      "undo","redo","draft load","bad draft","mock image","restore","scrub","play","step","light mix","ZIP export"]}));
}
main().catch(err=>{console.error(err);process.exitCode=1;});
