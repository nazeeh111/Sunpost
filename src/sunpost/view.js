const $=id=>document.getElementById(id);
const all=s=>Array.from(document.querySelectorAll(s));
const fmt=(n,k=2)=>n.toLocaleString('en-US',{maximumFractionDigits:k,minimumFractionDigits:k});
const money=n=>fmt(n,1)+' cd/m²';
function el(tag,cls,text){
  const e=document.createElement(tag);if(cls)e.className=cls;
  if(text!==undefined)e.textContent=text;return e;
}
function values(id,items){
  const e=$(id);e.replaceChildren();
  for(const [k,v] of items)e.append(el('dt','',k),el('dd','',v));
}
const tracks=[];
for(const e of D.events){
  e.ms=Date.parse(e.iso);
  (tracks[e.id]??=[]).push(e);
}
const shared=tracks.every(t=>t.length===tracks[0].length&&t.every((e,i)=>e.ms===tracks[0][i].ms));
const stamps=[...new Set(tracks.flatMap(t=>t.map(e=>(e.ms-t[0].ms)/Math.max(1,t.at(-1).ms-t[0].ms))))].sort((a,b)=>a-b);
const middle=stamps[Math.floor(stamps.length/2)];
const series=tracks.map(t=>t.map(e=>e.ms));
const stamp=(ms,zone='UTC',day=false)=>{
  try{
    return new Intl.DateTimeFormat('en-GB',day?{timeZone:zone,year:'numeric',month:'short',day:'numeric'}:
      {timeZone:zone,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(ms);
  }catch{return day?new Date(ms).toISOString().slice(0,10):new Date(ms).toISOString().slice(11,19)+' UTC'}
};
const coord=s=>fmt(Math.abs(s.lat),2)+'° '+(s.lat>=0?'N':'S')+'   '+fmt(Math.abs(s.lon),2)+'° '+(s.lon>=0?'E':'W');
const timeAt=(i,t)=>Math.round(series[i][0]+(series[i].at(-1)-series[i][0])*t);
let view='compare',running=false,raf=0,last=0,track=0,pixel=Math.floor(H/2)*W+Math.floor(W/2);
let events=[],geoSite,geoMs,mode='sun',request=0;
const base={direct:D.light.direct_lux,sky:D.light.diffuse_lux,room:D.light.viewer_lux,dx:0,dy:0,day:0,cloudy:false,mixed:false};
let controls={...base};
const knobs=[
 ['direct','Direct sun',0,Math.max(120000,base.direct),1000,' lx'],
 ['sky','Diffuse light',0,Math.max(40000,base.sky,D.cloud?.diffuse_lux||0),250,' lx'],
 ['room','Viewer light',0,Math.max(5000,base.room),1,' lx'],
 ['dx','Horizontal shift',-P.pitch*.5,P.pitch*.5,.005,' mm'],
 ['dy','Vertical shift',-P.pitch*.5,P.pitch*.5,.005,' mm'],
 ['day','Date offset',-25,25,1,' d']
];
function sliders(){
  for(const [id,label,lo,hi,step,unit] of knobs){
    const l=el('label'),cap=el('div'),out=el('output'),r=el('input');
    l.htmlFor=id;out.id=id+'val';out.setAttribute('for',id);
    cap.append(el('span','',label),out);
    r.type='range';r.id=id;r.min=lo;r.max=hi;r.step=step;
    r.setAttribute('aria-label',label);
    r.addEventListener('input',()=>{
      stop();controls[id]=Number(r.value);
      if(id==='direct'||id==='room'||id==='sky')mode='custom';
      if(id==='direct'&&controls.direct>0)controls.cloudy=false;
      updateSliders();paintLater();
    });
    l.append(cap,r);$('knobs').append(l);
  }
}
function updateSliders(){
  for(const [id,label,lo,hi,step,unit] of knobs){
    const n=controls[id],s=((id==='day'&&n>0)?'+':'')+fmt(n,step<1?3:0)+unit;
    $(id).value=n;$(id+'val').textContent=s;$(id).setAttribute('aria-valuetext',s);
  }
  all('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode));
  const sky=fmt(controls.sky,0)+' lx';
  const advice=controls.direct===0?(D.cloud?'The film’s clear area carries a separate, still image under diffuse light.':'Without a direct beam, the faint stationary pattern comes from the open area of each pixel.') :
      controls.room>=500?'Light reaching the viewer’s side washes out the image. A shaded diffuser improves contrast.':
      'The display moves in real solar time. Use Play to speed it up or choose a marked instant.';
  $('hint').textContent=advice+' Diffuse light on the front is '+sky+'.';
  if(WELL){
    all('[data-screen]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.screen===(controls.mixed?'well':'contact')));
    const m=WELL.model,summary=controls.mixed?WELL.summary:D.summary;
    $('screen-note').textContent=(controls.mixed?fmt(m.height,2)+' mm mirror cells spread each spot and lose light. ':'The first diffuser receives a moving spot. ')+
      'Lowest design contrast '+fmt(summary.min_contrast)+' to 1. Inspect a pixel for a close view.';
    $('numbers').lastElementChild?.querySelector('strong')?.replaceChildren(fmt(summary.min_contrast)+' ∶ 1');
  }
}
function preset(key){
  stop();mode=key;controls={...controls,direct:base.direct,sky:base.sky,room:base.room,cloudy:false};
  if(key==='sky')Object.assign(controls,{direct:0,sky:D.cloud?D.cloud.diffuse_lux:20000,room:D.cloud?D.cloud.viewer_lux:base.room,cloudy:true});
  if(key==='glare')controls.room=5000;
  updateSliders();paint();
}
function jump(t){
  stop();$('time').value=clip(t,0,1);paint();
}
function togglePlay(){
  running=!running;
  $('play').querySelector('span').textContent=running?'Pause':'Play';
  $('play').querySelector('path').setAttribute('d',running?'M5 4h3v12H5zM12 4h3v12h-3z':'m6 4 10 6-10 6z');
  if(running){
    if(Number($('time').value)>=.99999)$('time').value=0;
    last=performance.now();raf=requestAnimationFrame(tick);
  }else cancelAnimationFrame(raf);
}
function stop(){if(running)togglePlay()}
function tick(now){
  if(!running)return;
  const elapsed=(now-last)/1000;
  if(elapsed>.045){
    last=now;
    const f=Number($('time').value)+Math.min(.3,elapsed)/Number($('speed').value);
    $('time').value=f>1?0:f;paint();
  }
  raf=requestAnimationFrame(tick);
}
function paintLater(){if(!request)request=requestAnimationFrame(()=>{request=0;paint()})}
function step(delta){
  const t=+$('time').value;
  if(delta===1)jump(stamps.find(x=>x>t+1e-6)??0);
  else jump(stamps.slice().reverse().find(x=>x<t-1e-6)??1);
}
function marks(){
  $('marks').replaceChildren();
  const max=Math.max(2,Math.floor($('time').clientWidth/57));
  let last=-1;
  stamps.forEach((t,i)=>{
    if(i>0&&i<stamps.length-1&&(t-last<1/(max-1)-.0001||1-t<1/(max-1)-.0001))return;
    const text=shared?stamp(timeAt(0,t)).slice(0,5):Math.round(t*100)+'%';
    const b=el('button','',text);
    b.style.left=t*100+'%';b.onclick=()=>jump(t);b.dataset.t=t;
    b.setAttribute('aria-label','Jump to '+text+(shared?' UTC':''));
    $('marks').append(b);last=t;
  });
}
function plateUI(parent,selectable=true){
  const card=el('article','plate'),head=el('div','phead'),city=el('h2','city'),local=el('time','local');
  const location=el('div','location'),screen=el('div','screen'),canvas=el('canvas'),overlay=el('div','blank');
  const bar=el('div','bottombar'),caption=el('span'),power=el('span');
  const size=Math.max(1,Math.min(28,Math.floor(1450/Math.max(W,H))));
  canvas.width=W*size;canvas.height=H*size;
  if(selectable){
    canvas.tabIndex=0;
    canvas.setAttribute('role','button');
    canvas.addEventListener('click',event=>{
      const b=canvas.getBoundingClientRect();
      pixel=clip(Math.floor((event.clientY-b.top)*H/b.height),0,H-1)*W+clip(Math.floor((event.clientX-b.left)*W/b.width),0,W-1);
      track=Number(canvas.dataset.track);
      changeView('film');enlarged.canvas.focus({preventScroll:true});
    });
    canvas.addEventListener('keydown',e=>{
      if(e.key==='Enter'||e.key===' '){
        e.preventDefault();track=Number(canvas.dataset.track);changeView('film');
        enlarged.canvas.focus({preventScroll:true});
      }
      if(view==='film'&&e.key.startsWith('Arrow')){
        e.preventDefault();
        pixel=clip(pixel+({ArrowUp:-W,ArrowDown:W,ArrowLeft:-1,ArrowRight:1}[e.key]||0),0,W*H-1);
        paint();
      }
    });
  }else canvas.style.cursor='default';
  head.append(city,local);screen.append(canvas,overlay);bar.append(caption,power);
  card.append(head,location,screen,bar);parent.append(card);
  return {card,city,local,location,canvas,overlay,caption,power,size};
}
const ui=tracks.map(()=>plateUI($('grid'))),enlarged=plateUI($('enlarged')),custom=plateUI($('single'),false);
function drawScreen(item,site,e,line,i,highlight=false){
  item.city.textContent=site.name;
  item.local.textContent=stamp(e.ms,site.zone).slice(0,5);
  item.local.dateTime=new Date(e.ms).toISOString();
  item.location.textContent=coord(site)+'  ·  '+stamp(e.ms,site.zone,true);
  item.canvas.dataset.track=i;
  item.canvas.setAttribute('aria-label',site.name+' simulated screen'+(item===custom?'':'. Select a pixel to inspect it'));
  item.caption.textContent=line;
  item.power.textContent=e.notice?'':money(e.high);
  item.overlay.hidden=!e.notice;item.overlay.textContent=e.notice;
  const g=item.canvas.getContext('2d'),s=item.size;
  g.fillStyle='#030303';g.fillRect(0,0,W*s,H*s);
  if(e.notice)return;
  // One exposure for all panels. Meter against an all-open pixel at normal incidence.
  const l=D.light;
  const white=Math.max(1,(l.reflect*controls.room+l.transmit*l.clear*l.clear*
    ((P.aperture/P.pitch)**2+l.black/l.clear)*(controls.direct+controls.sky))/pi);
  const inset=s>=8?1:0;
  for(let k=0;k<W*H;k++){
    const L=clip(e.Y[k]/white,0,1);
    const b=L<.0031308?12.92*L:1.055*L**(1/2.4)-.055;
    g.fillStyle='rgb('+Math.round(255*b)+','+Math.round(213*b)+','+Math.round(135*b)+')';
    g.fillRect(k%W*s+inset,Math.floor(k/W)*s+inset,s-inset*2,s-inset*2);
  }
  if(highlight){
    g.lineWidth=Math.max(1,s*.13);g.strokeStyle='white';
    g.strokeRect(pixel%W*s+1,Math.floor(pixel/W)*s+1,s-2,s-2);
  }
}
function inspect(e){
  const selected=D.index[pixel],peak=e.K.reduce((x,y)=>Math.max(x,y),0);
  const power=e.state?null:100*e.T[selected];
  showDetail(e);
  $('pixel').textContent='Column '+(pixel%W+1)+', row '+(Math.floor(pixel/W)+1);
  for(const id of ['rear','spot']){
    const canvas=$(id),g=canvas.getContext('2d');
    const s=Math.max(2,Math.floor(480/M));
    canvas.width=canvas.height=s*M;
    for(let i=0;i<N;i++){
      const n=selected*N+i;
      const value=id==='rear'?((bits[n>>3]>>(n&7))&1):peak&&controls.direct>0?sqrt(e.K[i]/peak):0;
      g.fillStyle=id==='rear'?(value?'#efefef':'#191919'):
        'rgb('+Math.round(21+234*value)+','+Math.round(21+177*value)+','+Math.round(21+73*value)+')';
      g.fillRect(i%M*s,Math.floor(i/M)*s,s-1,s-1);
    }
  }
  values('pixelvalues',[
    ['Clear area',fmt(100*area[selected],1)+'%'],
    ['Direct fraction of clear pixel',power==null||controls.direct===0?'—':fmt(power,1)+'%'],
    ['Pixel luminance',e.state?'—':money(e.Y[pixel])],
    ['Spot centre in cell',e.state||controls.direct===0?'—':e.phase.map(x=>fmt(x)).join(', ')+' mm']]);
}
function showDetail(e){
  const field=detail(e,pixel,controls);
  $('magnify').hidden=!field;
  if(!field)return;
  $('wellwrap').hidden=!WELL;
  $('detailpair').classList.toggle('solo',!WELL);
  function paintMap(id,A,rim){
    const n=Math.round(sqrt(A.length));
    const c=$(id),g=c.getContext('2d');
    const peak=A.reduce((x,y)=>Math.max(x,y),0);
    c.width=c.height=360;g.fillStyle='#050505';g.fillRect(0,0,360,360);
    const left=rim*360/M,s=(360-2*left)/n;
    for(let i=0;i<A.length;i++){
      const power=peak>0?Math.pow(A[i]/peak,.45):0;
      g.fillStyle='rgb('+Math.round(255*power)+','+Math.round(213*power)+','+Math.round(135*power)+')';
      const x=i%n,y=Math.floor(i/n);
      const x0=Math.round(left+s*x),y0=Math.round(left+s*y);
      g.fillRect(x0,y0,Math.round(left+s*(x+1))-x0,Math.round(left+s*(y+1))-y0);
    }
    return peak;
  }
  const top=paintMap('contact',field.input,0);
  const rows=[['Contact mean',money(field.mean)],['Brightest contact tile',money(top)]];
  if(WELL){
    const pk=paintMap('wells',field.output,WELL.model.rim);
    const minimum=field.output.reduce((a,b)=>Math.min(a,b),Infinity);
    rows.push(['Exit mean including walls',money(field.wellMean)],['Darkest to brightest interior bin',pk?fmt(100*minimum/pk,1)+'%':'—'],
      ['Light retained',field.mean?fmt(100*field.wellMean/field.mean,1)+'%':'—']);
  }
  values('detailtext',rows);
}
function showCustom(){
  const e=project(geoSite,geoMs+controls.day*86400000,controls);
  drawScreen(custom,geoSite,e,'Selected coordinates',0);
  $('read').textContent=stamp(e.ms)+' UTC';$('date').textContent=stamp(e.ms,'UTC',true);
  $('geonote').textContent=e.notice?e.notice+'. The simulator withholds the image outside its supported range.':
    'This is a new reading of the compiled film. The apparent Sun is '+fmt(e.s.el,1)+'° above the horizon.';
  values('geovalues',[
    ['Azimuth from true north',fmt(e.s.az,2)+'°'],['Solar elevation',fmt(e.s.el,2)+'°'],
    ['Incidence from normal',fmt(Math.acos(clip(e.s.mu,-1,1))/rad,2)+'°'],
    ['Dim to bright',e.state?'—':fmt(e.low,1)+' – '+money(e.high)],
    ['Spot centre',e.state?'—':e.phase.map(x=>fmt(x)).join(', ')+' mm']]);
  events=[e];positionCanvas();
}
function paint(){
  if(view==='method')return;
  if(view==='location'){showCustom();return}
  const t=Number($('time').value);
  const i=view==='film'?track:0;
  const now=timeAt(i,t)+controls.day*86400000;
  const grouped=shared||view==='film';
  $('read').textContent=grouped?stamp(now)+' UTC':fmt(t*100,0)+'% of each reel';
  $('date').textContent=grouped?stamp(now,'UTC',true):'Each track uses its own date';
  $('time').setAttribute('aria-valuetext',$('read').textContent);
  $('handle').style.left=t*100+'%';$('fill').style.width=t*100+'%';
  all('.ticks button').forEach(b=>b.classList.toggle('current',abs(t-Number(b.dataset.t))<.01));
  events=[];
  for(let k=0;k<tracks.length;k++){
    if(view==='film'&&k!==track)continue;
    const tr=tracks[k],s=tr[0].site;
    const e=project(s,timeAt(k,t)+controls.day*86400000,controls);
    const label=controls.cloudy&&controls.direct===0?(D.cloud?'Diffuse image':'Diffuse light'):tr[0].label;
    events.push(e);
    if(view==='film'){drawScreen(enlarged,s,e,label,k,true);inspect(e)}
    else drawScreen(ui[k],s,e,label,k);
  }
}
function seedGeo(){
  const items=tracks[track];
  const t=timeAt(track,+$('time').value);
  const pick=items.reduce((a,b)=>abs(a.ms-t)<abs(b.ms-t)?a:b);
  setAppointment(D.events.indexOf(pick));
}
function changeView(name){
  stop();view=name;
  for(const v of ['compare','location','film','method'])$(v).hidden=name!==v;
  $('studio').hidden=name==='method';
  $('timeline').hidden=name==='location'||stamps.length===1;
  $('clockbox').hidden=name==='method';
  $('facts').hidden=name==='method';
  all('[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===name));
  const content={
    compare:[D.title,(shared?'One fixed display seen at the same UTC instant.':'One fixed display at corresponding points in each reel.')+(D.cloud?' Try Overcast to reveal the shared still image.':' Select any pixel to trace its light.')],
    location:['Try a location','Move the same plate without changing its orientation relative to true north and level.'],
    film:['Inside one pixel','Trace the moving spot across a '+M+' × '+M+' grid of clear and opaque tiles.'],
    method:['How it works','A physical flipbook driven by the direction of sunlight.']
  }[name];
  $('title').textContent=content[0];$('description').textContent=content[1];
  $('site').value=track;
  if(name==='location'&&!geoSite)seedGeo();
  if(name==='film'||name==='compare')marks();
  paint();
}
function init(){
  document.title='Sunpost · '+D.title;
  $('grid').style.setProperty('--cols',Math.min(tracks.length,3));
  if(tracks.length===1)ui[0].card.classList.add('largeplate');
  for(let i=0;i<tracks.length;i++){
    const e=tracks[i][0],label=e.site.name+(tracks.filter(t=>t[0].site.name===e.site.name).length>1?' · '+e.label:'');
    $('site').add(new Option(label,i));
  }
  $('accessory').hidden=!WELL;
  all('[data-screen]').forEach(b=>b.onclick=()=>{stop();controls.mixed=b.dataset.screen==='well';updateSliders();paint()});
  sliders();updateSliders();setupLibrary();setupMap();
  $('time').value=middle;
  $('play').onclick=togglePlay;$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);
  $('time').oninput=()=>{stop();paintLater()};
  $('reset').onclick=()=>{controls={...base};preset('sun')};
  $('starting').onchange=()=>{setAppointment(+$('starting').value);paint()};
  $('geo').onsubmit=event=>{
    event.preventDefault();
    const ms=Date.parse($('utc').value+'Z');if(!Number.isFinite(ms))return;
    geoSite={name:'Custom site',lat:+$('lat').value,lon:+$('lon').value,zone:'UTC',pressure:1010,temperature:15};
    geoMs=ms;$('other').value=-2;paint();
  };
  for(const [id,s] of [['earlier',-1],['later',1]])$(id).onclick=()=>{
    geoMs=clip(geoMs+s*300000,Date.UTC(1901,0,1),Date.UTC(2099,11,31,23,59));
    $('utc').value=new Date(geoMs).toISOString().slice(0,19);paint()
  };
  $('site').onchange=()=>{track=Number($('site').value);paint()};
  all('[data-view]').forEach(b=>b.onclick=()=>changeView(b.dataset.view));
  all('[data-mode]').forEach(b=>b.onclick=()=>preset(b.dataset.mode));
  window.addEventListener('resize',marks);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  const ca=D.capacity,ratio=D.summary.min_contrast;
  for(const [label,val] of [
    ['Image pixels',W+' × '+H],['Dated frames',D.events.length],['Air gap',fmt(P.gap,3)+' mm'],
    ['Square opening',fmt(P.aperture,3)+' mm'],['Pupil area',fmt(100*(P.aperture/P.pitch)**2,2)+'%'],
    ['Lowest design contrast',ratio==null?'—':fmt(ratio,2)+' ∶ 1']]){
    const node=el('div','small',label);node.append(el('strong','',val));$('numbers').append(node);
  }
  $('limits').textContent='For these '+D.events.length+' appointments, the model bounds independent binary frames between '+ca[0]+' and '+ca[1]+' at '+fmt(100*D.allowed,1)+'% direct-light error. This uses the directional response averaged over the assumed assembly errors and hold samples. It does not bound the number of cities worldwide.';
  $('cloudmethod').hidden=!D.cloud;
  if(D.cloud)$('cloudmethod').textContent='Overcast mode uses a separate calculation of diffuse light through the finite aperture sheet. The compiler adjusts the number of open tiles in each pixel to encode a still image while keeping the direct pictures legible. All copies use this same extra coverage.';
  values('setup',[
    ['Front normal',fmt(P.mount.az,2)+'° azimuth, '+fmt(P.mount.el,2)+'° elevation'],
    ['Roll from diffuser side',fmt(P.mount.roll,2)+'°'],['Pixel pitch',fmt(P.pitch,3)+' mm'],
    ['Rear tile',fmt(1000*P.pitch/M,2)+' µm'],['Front to rear spacing',fmt(P.gap,3)+' mm'],
    ['Direct / diffuse light',fmt(base.direct,0)+' / '+fmt(base.sky,0)+' lx'],
    ['Clear / opaque film',fmt(D.light.clear*100,0)+'% / OD '+D.light.optical_density],
    ['Diffuser transmission',fmt(D.light.transmit*100,0)+'%']
  ]);
  $('footer').textContent='Pixel-average light in amber. Below each screen is its brightest pixel. One exposure per lighting setup, shared across all screens. No hardware measurements.';
  changeView('compare');
}
init();
