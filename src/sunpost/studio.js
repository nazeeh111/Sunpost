(() => {
"use strict";
const $=id=>document.getElementById(id);
const d=JSON.parse($('edition').textContent),press=createPress(d);
const W=d.width,H=d.height,N=W*H,S=d.segments;
const over=d.tracks.length;
let active=Math.min(1,over-1),anchor=active,frame=0,fraction=.5;
let input=press.source(d.source),pencil=true,copy=null,pixel=Math.floor(H/2)*W+Math.floor(W/2);
let drawing=null,anim=0,timer=0,token=0,busy=false,sun=1;
const undo=[],redo=[],tabs=[],screens=[],strip=[];
const fmt=x=>x.toLocaleString('en-US',{maximumFractionDigits:0});
const series=i=>d.tracks[i];
const count=i=>i===over?1:series(i).frames.length;
const chosen=()=>active===over?0:series(active).frames[frame];
const name=i=>i===over?'Overcast':series(i).name;
const limit=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
const labels=d.tracks.map(t=>t.samples.map(t=>t.utc.slice(11,16)));
const simultaneous=d.tracks.every(t=>t.samples.length===d.tracks[0].samples.length&&
 t.samples.every((s,i)=>s.utc===d.tracks[0].samples[i].utc));
const unit=Math.max(1,Math.min(24,Math.floor(2048/Math.max(W,H))));
function el(tag,text){const a=document.createElement(tag);if(text!==undefined)a.textContent=text;return a;}
function flag(a,v){a.setAttribute('aria-pressed',String(v));}
function say(s,delay=3200){
  clearTimeout(timer);$('message').textContent=s;
  if(delay)timer=setTimeout(()=>{$('message').textContent='';},delay);
}
function save(blob,name){
  const url=URL.createObjectURL(blob),e=el('a');
  e.href=url;e.download=name;document.body.append(e);e.click();e.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
}
function present(canvas,row,scale,binary=false,pointer=-1){
  const k=canvas===$('input')?unit:Math.max(1,Math.min(12,Math.ceil(600/W)));
  if(canvas.width!==W*k||canvas.height!==H*k){canvas.width=W*k;canvas.height=H*k;}
  const g=canvas.getContext('2d',{alpha:false});
  const gutter=canvas===$('input')?Math.min(2,Math.floor(k/8)):Math.floor(k/10);
  g.fillStyle='#090909';g.fillRect(0,0,canvas.width,canvas.height);
  if(row==null){
    g.fillStyle='#dddbd5';g.font=(canvas.width/23)+'px system-ui';g.textAlign='center';
    g.fillText('Outside this model',canvas.width/2,canvas.height/2);return;
  }
  for(let i=0;i<N;i++){
    if(binary)g.fillStyle=row[i]?'#f5f2e9':'#262625';
    else{
      const y=limit(row[i]/scale,0,1),v=y<.0031308?12.92*y:1.055*y**(1/2.4)-.055;
      g.fillStyle='rgb('+Math.round(v*255)+','+Math.round(v*213)+','+Math.round(v*135)+')';
    }
    g.fillRect((i%W)*k,Math.floor(i/W)*k,k-gutter,k-gutter);
  }
  if(pointer>=0){
    g.strokeStyle='#f8ae28';g.lineWidth=Math.max(1,k/7);
    g.strokeRect((pointer%W)*k+1.5,Math.floor(pointer/W)*k+1.5,k-3,k-3);
  }
}
function focusPixel(){
  const t=press.tile(input,pixel),m=d.cells,a=$('pixel');
  a.width=a.height=m;
  const ctx=a.getContext('2d',{alpha:false});
  ctx.fillStyle='#090909';ctx.fillRect(0,0,m,m);
  let total=0;
  for(let i=0;i<t.length;i++){
    if(!t[i])continue;
    total++;
    ctx.fillStyle=Math.abs(d.roles[i])===chosen()?'#ffbd38':'#deddd7';
    ctx.fillRect(i%m,Math.floor(i/m),1,1);
  }
  const x=1+pixel%W,y=1+Math.floor(pixel/W);
  $('address').textContent='Rear film · Column '+x+', row '+y;
  $('holes').textContent=fmt(total)+' / '+fmt(m*m)+' tiles clear';
  $('pairNote').textContent=active===over?
    'The shared still sets the clear area. Amber marks open tiles it controls.':
    'The selected frame controls the amber openings. Drawing trades one group for another of the same size.';
}
function updateEditor(){
  const id=chosen(),values=input[id];
  present($('input'),values,1,true,pixel);
  const n=values.reduce((a,b)=>a+b,0);
  $('where').textContent=active===over?'Shared under cloud':
    name(active)+'  ·  '+labels[active][frame*S]+' UTC';
  $('count').textContent=W+' × '+H+'  ·  '+fmt(n)+' lit';
  $('editTitle').textContent=active===over?'Shared image':'Frame '+(frame+1)+' of '+count(active);
  $('undo').disabled=!undo.length;
  $('redo').disabled=!redo.length;
  $('paste').disabled=!copy;
  if(strip[frame])present(strip[frame].firstElementChild,values,1,true);
  focusPixel();
}
function currentTime(i){
  return Math.round(fraction*(series(i).samples.length-1));
}
function updateOutput(){
  const tracks=series(anchor),current=currentTime(anchor);
  $('time').value=current;
  $('clock').textContent=labels[anchor][current]+' UTC';
  const percent=(100*sun).toFixed(sun===0||sun===1?0:sun<.01?3:1)+'% sun';
  $('sunWeight').textContent=percent;
  $('mix').setAttribute('aria-valuetext',percent);
  const li=d.lighting,cloud=press.response(input,null,true);
  const white=sun*li.white+(1-sun)*li.skyWhite;
  $('readout').textContent=(simultaneous?'Same instant':'Relative times')+'  ·  '+
    fmt(sun*li.direct)+' lx direct  ·  '+fmt(sun*li.front+(1-sun)*li.sky)+
    ' lx diffuse  ·  '+white.toFixed(1)+' cd/m² white';
  for(let i=0;i<=over;i++){
    const box=screens[i],sky=i===over,pos=sky?0:currentTime(i);
    const row=sky?null:series(i).samples[pos].light;
    const value=sky||sun===0?cloud:row?press.response(input,row):null;
    if(value&&!sky&&sun>0&&sun<1){
      for(let p=0;p<N;p++)value[p]=sun*value[p]+(1-sun)*cloud[p];
    }
    present(box.canvas,value,sky?li.skyWhite:white);
    const id=sky||sun===0?0:series(i).frames[Math.round(pos/S)];
    const s=value?press.measure(input[id],value):null;
    const time=sky?'':labels[i][pos]+' UTC';
    const detail=s?(s.ratio!==null&&(sky||sun===0||pos%S===0&&sun===1)?s.ratio.toFixed(2)+'×':s.hi.toFixed(1)+' cd/m²'):'n/a';
    box.value.textContent=sky||simultaneous?detail:time;
    box.button.title=[name(i),time,detail].filter(Boolean).join(' · ');
    box.button.setAttribute('aria-label','Edit '+box.button.title);
    box.button.classList.toggle('selected',i===active);
  }
}
function stop(){
  if(anim)cancelAnimationFrame(anim);
  anim=0;
  $('play').lastElementChild.textContent='Play';
  $('play').firstElementChild.firstElementChild.setAttribute('d','M6 4v12l10-6z');
}
function showReel(){
  strip.length=0;$('strip').replaceChildren();
  $('reelTitle').textContent=name(active);
  $('frameNote').textContent=active===over?'One still shared by every copy':'Select a frame to edit · Times in UTC';
  $('strip').style.setProperty('--cols',String(Math.min(8,Math.max(6,count(active)))));
  for(let i=0;i<count(active);i++){
    const b=el('button'),can=el('canvas'),label=el('span');
    const stamp=active===over?'Overcast':labels[active][i*S];
    label.append(el('span',active===over?'':String(i+1).padStart(2,'0')),el('span',stamp));
    b.append(can,label);
    b.setAttribute('aria-label',active===over?'Edit the overcast image':'Edit '+name(active)+' frame '+(i+1)+' at '+stamp+' UTC');
    b.onclick=()=>select(active,i);
    $('strip').append(b);strip.push(b);
    present(can,input[active===over?0:series(active).frames[i]],1,true);
  }
}
function refresh(){
  tabs.forEach((t,i)=>flag(t,active===i));
  strip.forEach((b,i)=>flag(b,i===frame));
  updateEditor();updateOutput();
}
function move(value,snap=false){
  fraction=limit(value,0,1);
  const ix=Math.round(fraction*(count(active)-1));
  if(snap&&active!==over&&count(active)>1)fraction=ix/(count(active)-1);
  if(ix!==frame){frame=ix;refresh();}else updateOutput();
}
function seek(){
  if(active!==over&&count(active)>1)fraction=frame/(count(active)-1);
}
function select(i,n){
  stop();drawing=null;active=i;
  if(i!==over&&count(i)>1)anchor=i;
  frame=n===undefined?Math.round(fraction*(count(i)-1)):limit(n,0,count(i)-1);
  seek();
  $('time').max=series(anchor).samples.length-1;
  $('time').disabled=$('play').disabled=$('time').max==='0';
  showReel();refresh();
}
function snapshot(){
  return {active,frame,fraction,anchor,input:input.map(x=>x.slice())};
}
function saveUndo(){
  undo.push(snapshot());redo.length=0;
  if(undo.length>Math.max(2,Math.min(80,Math.floor(32000000/(input.length*N)))))undo.shift();
}
function go(from,to){
  if(!from.length)return;
  token++;to.push(snapshot());
  const step=from.pop();
  input=step.input;fraction=step.fraction;anchor=step.anchor;
  select(step.active,step.frame);
}
function change(fn){
  stop();token++;saveUndo();seek();fn(input[chosen()]);refresh();
}
function tool(on){
  pencil=on;flag($('draw'),pencil);flag($('erase'),!pencil);
}
const canvas=$('input');
function point(e){
  const box=canvas.getBoundingClientRect();
  return {x:limit(Math.floor((e.clientX-box.left)*W/box.width),0,W-1),
    y:limit(Math.floor((e.clientY-box.top)*H/box.height),0,H-1)};
}
function stroke(pt){
  const dx=pt.x-drawing.x,dy=pt.y-drawing.y,n=Math.max(1,Math.abs(dx),Math.abs(dy));
  const a=input[chosen()];
  for (let i=0;i<=n;i++)
    a[Math.round(drawing.x+dx*i/n)+W*Math.round(drawing.y+dy*i/n)]=drawing.value;
  drawing.x=pt.x;drawing.y=pt.y;pixel=pt.x+pt.y*W;
  refresh();
}
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointerdown=e=>{
  if(drawing||e.isPrimary===false)return;
  e.preventDefault();canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);
  stop();token++;seek();saveUndo();
  const pt=point(e);
  drawing={...pt,id:e.pointerId,value:Number(pencil)!==Number(e.shiftKey||e.button===2)?1:0};
  stroke(pt);
};
canvas.onpointermove=e=>{
  const pt=point(e);
  if(drawing&&e.pointerId===drawing.id)stroke(pt);
  else if(!drawing&&e.pointerType==='mouse'){
    const next=pt.x+W*pt.y;
    if(next!==pixel){pixel=next;present(canvas,input[chosen()],1,true,pixel);focusPixel();}
  }
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>{
  if(drawing&&drawing.id===e.pointerId)drawing=null;
};
canvas.onkeydown=e=>{
  const v={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(v){
    e.preventDefault();
    pixel=limit(pixel%W+v[0],0,W-1)+W*limit(Math.floor(pixel/W)+v[1],0,H-1);
    updateEditor();
  }else if(e.key===' '){e.preventDefault();change(a=>a[pixel]^=1);}
};
document.addEventListener('keydown',e=>{
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();if(e.shiftKey)go(redo,undo);else go(undo,redo);return;
  }
  if(e.altKey||e.metaKey||e.ctrlKey)return;
  if(e.key==='['||e.key===']'){e.preventDefault();select(active,frame+(e.key===']'?1:-1));}
  if(e.key.toLowerCase()==='b')tool(true);
  if(e.key.toLowerCase()==='e')tool(false);
  if(e.key==='Escape')stop();
});
$('mix').oninput=()=>{sun=(+$('mix').value/1000)**2;updateOutput();};
$('noBeam').onclick=()=>{$('mix').value=0;$('mix').oninput();};
$('fullBeam').onclick=()=>{$('mix').value=1000;$('mix').oninput();};
$('time').oninput=()=>{
  stop();move(+$('time').value/Math.max(1,+$('time').max));
};
$('play').onclick=()=>{
  if(anim){stop();return;}
  if(fraction>=1)move(0);
  $('play').lastElementChild.textContent='Pause';
  $('play').firstElementChild.firstElementChild.setAttribute('d','M7 4v12M13 4v12');
  const start=performance.now(),initial=fraction,steps=series(anchor).samples.length-1;
  const duration=Math.max(3000,1600*(count(anchor)-1));
  function tick(now){
    const progress=initial+(now-start)/duration;
    const next=Math.round(limit(progress,0,1)*steps)/steps;
    if(fraction!==next)move(next);
    if(progress>=1){stop();return;}
    anim=requestAnimationFrame(tick);
  }
  anim=requestAnimationFrame(tick);
};
$('copy').onclick=()=>{copy=input[chosen()].slice();$('paste').disabled=false;say('Frame copied in Studio.');};
$('paste').onclick=()=>copy&&change(a=>a.set(copy));
$('empty').onclick=()=>change(a=>a.fill(0));
$('invert').onclick=()=>change(a=>{for(let i=0;i<N;i++)a[i]^=1;});
$('restore').onclick=()=>change(a=>a.set(Uint8Array.from(d.source[chosen()],Number)));
$('undo').onclick=()=>go(undo,redo);$('redo').onclick=()=>go(redo,undo);
$('draw').onclick=()=>tool(true);$('erase').onclick=()=>tool(false);
$('save').onclick=()=>save(new Blob([press.draft(input)],{type:'application/json'}),'artwork.json');
$('open').onclick=()=>{$('file').click();};
$('file').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';
  if(!f)return;
  const run=++token;
  try{
    if(f.size>input.length*N*2+4096)throw new Error('That draft is too large for this plate.');
    const next=press.parse(await f.text());
    if(run!==token)return;
    saveUndo();input=next;select(active,frame);say('Draft loaded.');
  }catch(err){say('Could not open that draft. '+err.message);}
};
function linear(x){
  x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
}
async function raster(file){
  if(!['image/png','image/jpeg','image/webp'].includes(file.type))throw new Error('Choose PNG, JPEG or WebP files.');
  const im=await createImageBitmap(file);
  try{
    const off=el('canvas');off.width=W;off.height=H;
    const g=off.getContext('2d');
    const scale=Math.min(W/im.width,H/im.height);
    const w=im.width*scale,h=im.height*scale;
    g.imageSmoothingQuality='high';
    g.drawImage(im,(W-w)/2,(H-h)/2,w,h);
    const px=g.getImageData(0,0,W,H).data,a=new Uint8Array(N);
    for(let i=0;i<N;i++){
      const b=4*i;
      a[i]=(.2126*linear(px[b])+.7152*linear(px[b+1])+.0722*linear(px[b+2]))*px[b+3]/255>=.5?1:0;
    }
    return a;
  }finally{im.close();}
}
$('image').onclick=()=>{stop();$('images').click();};
$('images').onchange=async e=>{
  const files=Array.from(e.target.files).sort((a,b)=>a.name.localeCompare(b.name,'en',{numeric:true}));
  e.target.value='';
  if(!files.length)return;
  if(files.length>count(active)-frame){say('Choose up to '+(count(active)-frame)+' images starting at this frame.');return;}
  const run=++token,i=active,f=frame;
  try{
    const decoded=[];
    for(const file of files)decoded.push(await raster(file));
    if(run!==token||active!==i||frame!==f){say('Import cancelled after another edit.');return;}
    saveUndo();
    decoded.forEach((a,r)=>input[i===over?0:series(i).frames[f+r]]=a);
    select(i,f);say('Imported '+files.length+(files.length===1?' image.':' images.'));
  }catch(err){say('Could not import images. '+err.message);}
};
$('export').onclick=async()=>{
  if(busy)return;
  stop();busy=true;$('export').disabled=true;
  const frozen=input.map(a=>a.slice());
  say('Compiling the mirrored rear film…',0);
  try{
    await new Promise(r=>setTimeout(r,40));
    const bytes=press.kit(frozen);
    save(new Blob([bytes],{type:'application/zip'}),'Sunpost-print-kit.zip');
    say('Print kit prepared. Read BUILD.md before printing.');
  }catch(err){say('The kit could not be written. '+err.message);}
  finally{busy=false;$('export').disabled=false;}
};
$('title').textContent=d.title;
$('subtitle').textContent=(input.length-1)+' sun frames  ·  One shared overcast image  ·  '+d.tracks[0].samples[0].utc.slice(0,10);
if (count(anchor)<=1)anchor=Math.max(0,d.tracks.findIndex(t=>t.frames.length>1));
for(let i=0;i<=over;i++){
  const b=el('button',name(i));b.onclick=()=>select(i);
  tabs.push(b);$('cities').append(b);
  const button=el('button'),can=el('canvas'),line=el('div'),value=el('output');
  button.className='channel';button.onclick=()=>select(i);
  line.className='row';line.append(el('strong',name(i)),value);button.append(can,line);
  screens.push({button,canvas:can,value});$('outputs').append(button);
}
const li=d.lighting;
$('conditions').textContent='Sun frames use '+fmt(li.direct)+' lx direct, '+fmt(li.front)+
  ' lx diffuse and '+fmt(li.viewer)+' lx at the viewer. Overcast uses '+fmt(li.sky)+
  ' lx diffuse and '+fmt(li.room)+' lx at the viewer. Ratios compare mean bright and dark pixels at frame times.';
select(active,Math.floor(count(active)/2));
})();
