/* Local-only Fieldbook. All images, dates, coordinates and measurements stay in memory. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($('job-data').textContent),F=fieldModel(data);
const P=routeModel(F,data.planner),V=routeViewer(F,data,P);
const {abs,min,max,sqrt,round,ceil,floor,PI}=Math;
const seq=F.seq,copy=o=>JSON.parse(JSON.stringify(o));
const clamp=(v,l,h)=>max(l,min(h,v)),mod=(v,n)=>(v%n+n)%n;
const escape=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
  .replaceAll('"','&quot;').replaceAll("'",'&#39;');
const text=(id,s)=>{$(id).textContent=s;},html=(id,s)=>{$(id).innerHTML=s;},show=(id,v)=>{$(id).hidden=!v;};
const num=id=>{const n=$(id).valueAsNumber;if(!Number.isFinite(n))throw Error('Enter a number for '+id+'.');return n;};
const short=d=>new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(F.dayUTC(d));
const pretty=v=>Number.isFinite(v)?v.toLocaleString('en',{maximumFractionDigits:2}):'—';
const signed=n=>n===0?'0':(n>0?'+':'−')+abs(n);
const el=(tag,classes,s)=>{const e=document.createElement(tag);if(classes)e.className=classes;if(s!==undefined)e.textContent=s;return e;};
const check=(ok,why)=>{if(!ok)throw Error(why);};
const action=(id,fn)=>{$(id).onclick=guarded(fn);};
const palette=['#ffbc58','#71d8c5','#a0b9ff','#fba4a3','#c0d987','#deb6eb'];
const ink=(i)=>palette[i%palette.length];
const metrics=rows=>'<div class="cards">'+rows.map(([title,value,hint])=>'<div class="metric"><span class="kicker">'+
 escape(title)+'</span><b>'+escape(value)+'</b><p class="hint">'+escape(hint)+'</p></div>').join('')+'</div>';
const fields=values=>values.map(([k,v])=>'<span>'+escape(k)+'</span><b>'+escape(v)+'</b>').join('');
const table=(header,rows)=>'<div class="scroll tables"><table><thead><tr>'+header.map(s=>'<th>'+escape(s)+'</th>').join('')+
  '</tr></thead><tbody>'+rows.map(a=>'<tr>'+a.map(s=>'<td>'+escape(s)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const input=(label,id,value,type='text',extra='')=>'<label>'+escape(label)+'<input id="'+id+'" type="'+type+
  '" value="'+escape(value)+'" '+extra+'></label>';
const select=(label,id,items,value)=>'<label>'+escape(label)+'<select id="'+id+'">'+items.map(([k,v])=>
  '<option value="'+escape(k)+'"'+(String(value)===String(k)?' selected':'')+'>'+escape(v)+'</option>').join('')+'</select></label>';
const pair=(...items)=>'<div class="pair">'+items.join('')+'</div>';
const checkbox=(label,id,value)=>'<label class="check"><input type="checkbox" id="'+id+'"'+(value?' checked':'')+'>'+escape(label)+'</label>';
const button=(title,id,cls='')=>'<button class="'+cls+'" id="'+id+'">'+escape(title)+'</button>';
const notify=s=>text('notice',s);
const D=$('dialog');
let page='plan', job=copy(data.planner.presets.daylight), current=null, screen=null,worker=null,run=0,revision=0;
let pairOffset=0,view='image',wide=false,shiftDays=0,sites=[],animation=0,playing=null,scene=720;
let annual=F.trial(),annualSites=[copy(data.sites[0]),copy(data.sites[4])],station=copy(data.sites[0]);
const cache=[],sweeps=new Map();
const locationBook=[...data.sites,...data.planner.presets.voyage.tracks,
  {name:'Austin',lat:30.2672,lon:-97.7431,zone:'America/Chicago'},
  {name:'Osaka',lat:34.69,lon:135.5,zone:'Asia/Tokyo'},
  {name:'Cairo',lat:30.044,lon:31.236,zone:'Africa/Cairo'},
  {name:'Quito',lat:-.1807,lon:-78.4678,zone:'America/Guayaquil'},
  {name:'Nairobi',lat:-1.2921,lon:36.8219,zone:'Africa/Nairobi'},
  {name:'Kathmandu',lat:27.7172,lon:85.324,zone:'Asia/Kathmandu'},
  {name:'Honolulu',lat:21.3099,lon:-157.8581,zone:'Pacific/Honolulu'},
  {name:'Auckland',lat:-36.8509,lon:174.7645,zone:'Pacific/Auckland'},
  {name:'Helsinki',lat:60.1699,lon:24.9384,zone:'Europe/Helsinki'},
  {name:'Lisbon',lat:38.7223,lon:-9.1393,zone:'Europe/Lisbon'},
  {name:'São Paulo',lat:-23.55,lon:-46.63,zone:'America/Sao_Paulo'},
  {name:'Mexico City',lat:19.4326,lon:-99.1332,zone:'America/Mexico_City'}];
function save(name,data,type='application/octet-stream'){
  const blob=new Blob([data],{type}),a=document.createElement('a'),url=URL.createObjectURL(blob);
  a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),20000);
}
function openDialog(title,body,actions){
  stop();
  text('dialogTitle',title);html('body',body);text('dialogError','');
  $('actions').replaceChildren();
  for(const [name,fn,cls] of actions){
    const b=el('button',cls,name);b.onclick=guarded(fn);$('actions').appendChild(b);
  }
  if(!D.open)D.showModal();D.scrollTop=0;
}
function closeDialog(){D.close();}
function error(e){
  const s=e instanceof Error?e.message:String(e);
  if(D.open)text('dialogError',s);
  else openDialog('Check this input','<p>'+escape(s)+'</p>',[['Close',closeDialog]]);
}
function guarded(fn){return function(...args){try{const x=fn.apply(this,args);if(x&&x.catch)x.catch(error);}catch(e){error(e);}};}
action('close',closeDialog);
action('guide',()=>openDialog('A first screening',
 '<h3>1. Start with Daylight</h3><p>The two screens read one design. Select 11:33, noon or 12:27. Switch to <strong>Inside a pixel</strong> to see where the Sun lands. A bright outline is the current aperture. Both copies face the same way.</p>'+
 '<h3>2. Make it yours</h3><p>Open either site to paint new frames or import images. The dates, solar times and location are editable. Under <strong>Adjust</strong>, choose a sheet, allowed time shift and light level. The search first maximizes seasonal coverage, then minimizes the largest move and the total movement.</p>'+
 '<h3>3. Check other appearances</h3><p>Scan a full day. An ordinary plate can show images in other places. A protected interval keeps other sites’ codes out of reach for those hours. The optional fins reject the rest of the day in a ray model. Scatter and diffraction need physical testing.</p>'+
 '<h3>4. Take the kit offline</h3><p>Save the project before closing this page. The print ZIP contains two positive SVG masks, a portable request, appointments, build notes and any wall templates. Run <code>sunpost plan Sunpost-film-kit.zip -o checked</code> to compare the masks and generate a PDF. Add Rattle for integer replay. The browser makes no network requests.</p>'+
 '<h3>5. Try the field instruments</h3><p>The annual clock is a different, two-band design. Its 18-cell strip can estimate which image is visible. The shadow tools work without a plate.</p>'+
 '<p class="banner warn">Look at the diffuser from underneath. Never look through a film or directly at the Sun.</p>',
 [['Start exploring',closeDialog,'primary']]));
function stop(){
  if(animation)cancelAnimationFrame(animation);
  animation=0;if(playing){text(playing,'▶');$(playing).setAttribute('aria-label','Play');playing=null;}
}
function play(buttonId,sliderId,paint){
  if(playing){stop();return;}
  const slider=$(sliderId),l=+slider.min,h=+slider.max;
  playing=buttonId;text(playing,'Ⅱ');$(playing).setAttribute('aria-label','Pause');
  const t0=performance.now(),v0=+slider.value;
  let last=-1;
  function frame(t){
    if(!playing)return;
    const m=round(l+mod(v0-l+(h-l)*(t-t0)/26000,h-l));
    if(m!==last&&t-lastPaint>38){
      slider.value=m;last=m;lastPaint=t;
      try{paint();}catch(e){stop();error(e);return;}
    }
    animation=requestAnimationFrame(frame);
  }
  let lastPaint=-Infinity;
  animation=requestAnimationFrame(frame);
}
function go(tab){
  stop();
  if(!['plan','clock','read','survey'].includes(tab))return;
  page=tab;
  for(const b of $('nav').querySelectorAll('button')){
    const name=b.dataset.tab;show(name,name===tab);
    if(name===tab)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
  }
  if(tab==='clock')showClock();
  if(tab==='read')readExample();
  if(tab==='survey')paperMode();
}
$('nav').onclick=guarded(e=>{const b=e.target.closest('button');if(b)go(b.dataset.tab);});
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});

function canvas(w,h,label){
  const c=el('canvas');c.width=w;c.height=h;c.setAttribute('role','img');c.setAttribute('aria-label',label);return c;
}
function path(ctx,x,y,w,h,r){
  ctx.beginPath();
  if(ctx.roundRect)ctx.roundRect(x,y,w,h,r);else ctx.rect(x,y,w,h);
}
function square(ctx,x,y,w,h,r,c){
  ctx.fillStyle=c;path(ctx,x,y,w,h,r);ctx.fill();
}
function thumb(c,word,w,h,light='#ffcd75'){
  const g=c.getContext('2d'),pitch=min(c.width/(w+1.6),c.height/(h+1.6));
  g.fillStyle='#163632';g.fillRect(0,0,c.width,c.height);
  g.fillStyle=light;
  for(let i=0;i<w*h;i++)if(Number(word[i]))g.fillRect((c.width-pitch*w)/2+i%w*pitch,
     (c.height-pitch*h)/2+floor(i/w)*pitch,pitch*.93,pitch*.93);
}
function diffuser(c,w,h,values,exposure,dot=false,spot=null,stock=null){
  const g=c.getContext('2d'),pitch=min((c.width-70)/w,(c.height-60)/h);
  const x=(c.width-pitch*w)/2,y=(c.height-pitch*h)/2;
  g.clearRect(0,0,c.width,c.height);
  g.save();
  g.shadowBlur=25;g.shadowOffsetY=9;g.shadowColor='rgba(0,0,0,.26)';
  square(g,x-15,y-15,w*pitch+30,h*pitch+30,18,'#4b6358');g.restore();
  square(g,x-13,y-13,w*pitch+26,h*pitch+26,17,'#263d36');
  square(g,x-4,y-4,w*pitch+8,h*pitch+8,9,'#091d1d');
  const minimum=dot?min(...values):0;
  for(let i=0;i<w*h;i++){
    const a=x+i%w*pitch,b=y+floor(i/w)*pitch,t=clamp((values[i]-minimum)/max(.0001,exposure),0,1);
    const q=Math.pow(t,.62);
    const color='rgb('+round(12+243*q)+','+round(33+183*q)+','+round(32+96*q)+')';
    if(dot){
      square(g,a+1,b+1,pitch-2,pitch-2,2,'#122c2a');
      if(q>.008&&spot&&stock){
        const tx=(mod(spot[0]/stock.pitch+.5,1)*pitch),ty=(mod(spot[1]/stock.pitch+.5,1)*pitch);
        const dx=2*stock.half/stock.pitch*pitch,dy=2*stock.hy/stock.pitch*pitch;
        g.fillStyle=color;g.fillRect(a+tx-dx/2,b+ty-dy/2,dx,dy);
      }
    }else{
      const gap=min(1.5,pitch*.06);
      if(q>.2){g.shadowBlur=pitch*.38;g.shadowColor='rgba(255,176,64,'+(.22*q)+')';}
      square(g,a+gap/2,b+gap/2,pitch-gap,pitch-gap,min(4,pitch*.085),color);
      if(q>.2)g.shadowBlur=0;
    }
  }
}
function cellMap(c,model,beam,i){
  const {n,tags,lookup,p,r}=model,g=c.getContext('2d');
  const side=min(c.height-62,c.width-56),x=(c.width-side)/2,y=(c.height-side)/2,a=side/n;
  g.clearRect(0,0,c.width,c.height);
  square(g,x-1,y-1,side+2,side+2,3,'#63776b');g.fillStyle='#092222';g.fillRect(x,y,side,side);
  const owner=model.keys.map((_,k)=>r.frames[lookup.indexOf(k)].track);
  for(let j=0;j<n*n;j++){
    const k=tags[j];if(k<0)continue;
    g.globalAlpha=owner[k]===i?.8:.54;g.fillStyle=ink(owner[k]);
    g.fillRect(x+j%n*a,y+floor(j/n)*a,a+.18,a+.18);
  }
  g.globalAlpha=1;g.lineWidth=1;g.strokeStyle='#ffffff1a';
  for(let k=0;k<=8;k++){
    const v=k*side/8;
    g.beginPath();g.moveTo(x,y+v);g.lineTo(x+side,y+v);g.moveTo(x+v,y);g.lineTo(x+v,y+side);g.stroke();
  }
  if(beam.spot&&beam.passed>.005){
    const [u,v]=beam.spot.map(q=>mod(q/p.pitch+.5,1)*side);
    const w=side*p.half/p.pitch,h=side*p.hy/p.pitch;
    g.save();g.beginPath();g.rect(x,y,side,side);g.clip();g.lineWidth=4;g.strokeStyle='#fffdeb';g.fillStyle='#fff9';
    for(let dx=-1;dx<2;dx++)for(let dy=-1;dy<2;dy++){
      const X=x+u+dx*side-w,Y=y+v+dy*side-h;
      g.fillRect(X,Y,2*w,2*h);g.strokeRect(X,Y,2*w,2*h);
    }
    g.restore();
  }
  g.fillStyle='#bad0c8';g.font='18px monospace';g.textAlign='center';g.fillText('N',x+side/2,y+side+19);g.fillText('E',x+side+16,y+side/2);
}
function monitor(parent,title,legend){
  const card=el('div','view');
  const top=el('div','spread'),block=el('div','grow'),id=el('span','kicker',legend),name=el('h3','',title);
  const wall=el('div','viewtime'),s=el('time'),day=el('small');
  block.append(id,name);wall.append(s,el('br'),day);top.append(block,wall);
  const c=canvas(720,535,'Optical simulation for '+title),bottom=el('div','sunline spread'),line=el('strong'),level=el('span');
  bottom.append(line,level);card.append(top,c,bottom);parent.appendChild(card);
  return {c,s,localDay:day,line,level,name,id};
}
function markTime(host,slider,minutes,fn){
  host.replaceChildren();
  const unique=[...new Set(minutes.map(round))].sort((a,b)=>a-b);
  let previous=-1;
  for(const x of unique){
    const pos=(x-Number(slider.min))/(Number(slider.max)-Number(slider.min));
    if(pos<0||pos>1||pos-previous<.15)continue;
    const button=el('button','mark',F.clock(x));button.style.left=pos*100+'%';
    button.onclick=guarded(()=>{stop();slider.value=x;fn();});
    host.appendChild(button);previous=pos;
  }
}
function slide(slider,fn){$(slider).oninput=guarded(()=>{stop();fn();});}
function sidebar(){
  text('projectName',job.title);
  text('projectSummary',job.size.join(' × ')+' pixels · '+job.tracks.length+' '+(job.tracks.length===1?'site':'sites')+' · One shared design');
  $('sites').replaceChildren();
  job.tracks.forEach((t,i)=>{
    const b=el('button','station'),c=canvas(125,100,t.name+' film thumbnail');
    thumb(c,t.frames[floor(t.frames.length/2)],...job.size,ink(i));
    const block=el('div','grow');
    block.append(el('b','',t.name),el('small','',(t.date==='annual'?'All year':short(t.date))+' · '+t.frames.length+' frame'+(t.frames.length===1?'':'s')));
    b.append(c,block,el('span','quiet','Edit'));b.onclick=guarded(()=>filmEditor(i));$('sites').appendChild(b);
  });
  const flex=max(...job.tracks.map(t=>t.move));
  html('limits',fields([
    ['Screening',job.guard?job.guard.join(' – '):'Appointments only'],
    ['Time flexibility',flex?'Up to ±'+flex+' min':'Fixed'],
    ['Minimum hold','±'+job.hold+' min'],
    ['Sheet limit',job.max_mm.join(' × ')+' mm'],
    ['Viewer',({hood:'Dark hood',booth:'Shaded',outdoor:'Open air',optics:'Optics only'})[job.light]],
    ['Optics',job.fins?'Films + fins':job.family==='periodic'?'Repeating array':'Isolated cells']
  ]));
  if(revision)$('recipe').value='custom';
  show('undoProject',cache.length>0);
}
function update(d,saveOld=true){
  P.valid(d);
  if(saveOld){cache.push(copy(job));if(cache.length>12)cache.shift();}
  job=copy(d);revision++;sidebar();solve();
}
function planWorker(payload){
  const F=fieldModel(payload.data),P=routeModel(F,payload.data.planner);
  const result=P.compile(payload.job);
  if(!result.ok)result.proposal=P.alternatives(result);
  return result;
}
function solve(){
  stop();const token=++run;current=null;screen=null;pairOffset=0;wide=false;shiftDays=0;sweeps.clear();
  if(worker){worker.terminate();worker=null;}
  for(const id of ['theatre','outcome','otherTimes','rejected'])show(id,false);
  show('pending',true);$('download').disabled=true;
  text('solve','Checking…');$('solve').disabled=true;
  text('solveHint','Testing the requested times before moving any frame.');
  function finish(r,err){
    if(token!==run)return;
    if(worker){worker.terminate();worker=null;}
    show('pending',false);$('solve').disabled=false;text('solve','Find a plate');
    try{
      if(err)throw Error(err);
      current=r;
      if(!r.ok){reject(r);return;}
      screen=V.layout(r);$('download').disabled=false;
      text('solveHint',r.profiles+' stock options fit the sheet. Masks use 200 µm tiles.');
      show('theatre',true);show('outcome',true);show('otherTimes',true);
      firstScene();summary();appearances();
      notify('Plate found. '+r.drawings.length+' scheduled frames.');
    }catch(e){
      $('download').disabled=true;
      for(const id of ['theatre','outcome','otherTimes'])show(id,false);
      show('rejected',true);html('rejected','<h2>Calculation incomplete</h2><p class="error">'+escape(e.message)+'</p><p>Adjust the design limits or try a smaller time range.</p>');
      text('solveHint','No print files were generated.');
    }
  }
  const payload={job,data};
  const local=()=>setTimeout(()=>{if(run!==token)return;try{finish(planWorker(payload));}catch(e){finish(null,e.message);}},20);
  if(typeof Worker==='undefined'){local();return;}
  let url;
  try{
    const body=[fieldModel.toString(),routeModel.toString(),planWorker.toString(),
      'onmessage=function(e){try{postMessage({value:planWorker(e.data)});}catch(x){postMessage({error:x.message});}};'].join('\n');
    url=URL.createObjectURL(new Blob([body],{type:'text/javascript'}));
    worker=new Worker(url);
    worker.onmessage=e=>finish(e.data.value,e.data.error);
    worker.onerror=e=>{e.preventDefault();if(token===run){worker.terminate();worker=null;local();}};
    worker.postMessage(payload);
  }catch(_){local();}finally{if(url)URL.revokeObjectURL(url);}
}
function reject(r){
  show('rejected',true);
  const labels=r.core.map(i=>{
    const f=r.frames[i];return job.tracks[f.track].name+' · frame '+(f.index+1)+' at '+F.clock(f.target);
  });
  let s='<span class="status warn">No masks generated</span><h2>'+escape(r.reason)+'</h2>';
  if(labels.length)s+='<div><h3>Conflicting requests</h3><ul>'+labels.map(v=>'<li>'+escape(v)+'</li>').join('')+
    '</ul><p class="quiet">Removing any one of these from this group lets the remainder fit under the same site constraints.</p></div>';
  if(r.rays.length){
    const a=r.rays[0],names=a.slots.map(k=>job.tracks[r.frames[k].track].name);
    s+='<div class="banner warn">At '+F.clock(a.time)+' solar time, '+escape(names.join(' and '))+
       ' can see the same direction at '+a.el.toFixed(2)+'° elevation on different days. '+(a.different?'One pixel would need to be both light and dark.':'These identical images can share an address if linked.')+'</div>';
  }
  if(r.proposal){
    const q=r.proposal.design;
    s+='<div class="panel pad"><span class="status ok">Tested alternative</span><h2 class="vspace">'+escape(r.proposal.name)+'</h2><p class="hint">'+
      q.profile.z/1000+' mm stock · largest shift '+q.cost[0]+' min · '+q.cost[1]+' minutes moved in total.</p>'+
      button('Use this alternative','applyChange','primary spaced')+'</div>';
  }
  html('rejected',s);
  if(r.proposal)action('applyChange',()=>update(r.proposal.design.job));
  text('solveHint','The original request is unchanged. A failed catalogue search alone cannot rule out other optical designs.');
  notify(r.reason);
}

function showSites(){
  const frames=current.frames;
  const list=job.tracks.map((_,i)=>i);
  const group=list.length<3?list:[pairOffset,(pairOffset+1)%list.length];
  show('pagePair',list.length>2);
  $('screens').classList.toggle('single',group.length===1);
  $('screens').replaceChildren();
  sites=group.map(i=>{
    const site=job.tracks[i],day=F.add(V.stampDay(current,i),shiftDays);
    const mid=F.noon(site,day);
    const shots=frames.flatMap((f,j)=>f.track===i?[j]:[]);
    const v=monitor($('screens'),site.name,'');
    const dot=el('i','dot');dot.style.background=ink(i);
    v.id.append(dot,document.createTextNode(short(day)+' · local time'));
    return {...v,i,site,mid,day,shots};
  });
  $('previewDate').value=sites[0].day;
  const moments=sites.flatMap(({shots,site})=>shots.map(k=>{
    const d=current.drawings[k];
    return site.clock==='solar'?d.time:round(720+F.angle(site,d.stamp));
  })).sort((a,b)=>a-b);
  const l=min(...moments),h=max(...moments);
  const extra=max(12,round((h-l)*.16));
  const slider=$('dial');
  slider.min=wide?1:max(1,l-extra);
  slider.max=wide?1439:min(1439,h+extra);
  slider.value=clamp(scene,+slider.min,+slider.max);
  markTime($('marks'),slider,wide?[180,360,720,1080,1260]:moments,paint);
  text('wide',wide?'Show times':'Full day');
  paint();
}
function firstScene(){
  const i=current.frames.findIndex(f=>f.track===0&&f.index===floor(job.tracks[0].frames.length/2));
  const o=current.drawings[i],s=job.tracks[0];
  scene=s.clock==='solar'?o.time:round(F.angle(s,o.stamp)+720);
  showSites();
}
function paint(){
  if(!screen)return;
  scene=+$('dial').value;
  text('dialTime',F.clock(scene));
  let note='Simulated cell averages · shared exposure';
  const p=screen.p,base=V.stockLight(job),scale=base[0]*4*p.half*p.hy/p.pitch**2*.48*.88**2/PI;
  for(const v of sites){
    const ms=F.utc(v.site,v.mid,scene-720),t=F.parts(ms,v.site.zone),a=V.expose(screen,v.site,ms);
    v.s.textContent=t.time;v.localDay.textContent=' '+v.site.zone.split('/').at(-1).replaceAll('_',' ');
    const b=a.slots.find(k=>current.frames[k].track===v.i)??a.slots[0];
    const f=current.frames[b],own=f.track===v.i;
    const label=own?'Frame '+(f.index+1):job.tracks[f.track].name+' · '+(f.index+1);
    const inRange=v.site.date==='annual'||shiftDays>=-current.days&&shiftDays<=(job.run_days?job.run_days-1:current.days);
    v.line.textContent=a.partial?'Partial end shadow':a.s.el<=a.s.radius?'Below horizon':a.passed<.01?'Fins block the beam':
      a.peak<.01?'Between frames':a.peak<.9?'Transition':label+(inRange?'':' · outside dates');
    v.level.textContent=a.peak>=.9&&a.ratio!==null?pretty(a.ratio)+'∶1 contrast':round(100*a.peak)+'% slot light';
    if(view==='cell')cellMap(v.c,screen,a,v.i);
    else diffuser(v.c,screen.W,screen.H,a.levels,scale,view==='dots',a.spot,p);
    v.c.setAttribute('aria-label',v.site.name+' at '+t.time+', '+v.line.textContent+', '+v.level.textContent);
  }
  if(view==='cell')note='Colored areas belong to sites. White shows the nominal aperture. North is down.';
  if(view==='dots')note='Approximate spot sizes and positions · diffraction and diffuser blur omitted';
  if(shiftDays)note+=' · preview shifted '+signed(shiftDays)+' days';
  text('legend',note);
}
function jump(sign){
  stop();
  const t=sites.flatMap(({shots,site})=>shots.map(k=>site.clock==='solar'?current.drawings[k].time:
      round(720+F.angle(site,current.drawings[k].stamp)))).sort((a,b)=>a-b);
  $('dial').value=sign<0?t.filter(v=>v<scene).at(-1)??t.at(-1):t.find(v=>v>scene)??t[0];paint();
}
function summary(){
  const r=current,p=r.profile;
  const span=job.tracks.findIndex(t=>t.date!=='annual');
  const length=job.run_days||2*r.days+1;
  const total=span<0?'All year':length+(length>1?' days':' day');
  const dates=span<0?'Solar time at every longitude':length>1?
    short(V.stampDay(r,span,-r.days))+' – '+short(V.stampDay(r,span,length-r.days-1))+' · site '+(span+1):
    (job.tracks.every(t=>t.date===job.tracks[0].date)?job.tracks[0].date:'Each site’s listed date');
  const moved=!!r.cost[0],bound=floor((1-p.miss/1e9)*1e4)/100;
  const light=V.stockLight(job);
  const title=(moved?'Retimed within the allowed range':'All requested times fit');
  let info='<div class="spread wrap"><strong class="status ok">'+title+'</strong>'+button('View timetable','times','text')+'</div>';
  info+=metrics([['Coverage',total,dates],['Sheet',p.z/1000+' mm',r.dimensions.map(x=>pretty(x/1000)).join(' × ')+' mm'],
    [moved?'Largest shift':'Direct light',moved?r.cost[0]+' min':'≥ '+bound.toFixed(2)+'%',moved?r.cost[1]+' min moved in total':'Modeled fraction in target']]);
  const guardText=r.stop?'The '+(r.stop.depth/1000).toFixed(1)+' mm fins block direct paths outside '+job.guard.join(' – ')+'. Inside those hours, the light misses every other site’s code.':
    job.guard?'Protected from other tracks during '+job.guard.join(' – ')+' solar time. Other hours can show either film.':
    'Only the assigned windows are checked. Other places and times can show the same or another story.';
  info+='<p class="hint eyeline">'+guardText+' '+(r.stop?'These are geometric checks. ':'')+
      'Each frame holds for ±'+job.hold+' minutes.</p>';
  if(moved||r.rays.length){
    const pairs=r.frames.map((f,i)=>[job.tracks[f.track].name,f.index+1,F.clock(f.target),F.clock(r.drawings[i].time),signed(r.drawings[i].shift)+' min']);
    info+='<details class="spaced" open><summary>Requested and assigned times</summary>'+table(['Site','Frame','Request','Assigned','Change'],pairs)+'</details>';
    if(r.rays.length)info+='<p class="hint">The original program has '+r.rays.length+' pair(s) sharing a possible annual direction. Moving the frames separates their appointments. It cannot guarantee that each story plays at only one site.</p>';
  }
  if(r.calendarLimits.length)info+='<p class="hint">'+escape(r.calendarLimits.join(' '))+'</p>';
  const stats=[['Pupil',p.half/500+' × '+p.hy/500+' mm'],['Pitch',p.pitch/1000+' mm'],['Extra entrance rows per side',String(p.pad)],
    ['Direct power in the intended code','≥ '+bound.toFixed(2)+'%'],['Interval boxes',r.drawings.reduce((s,b)=>s+b.boxes,0)+r.sweep],
    ['Time search step',job.step+' min']];
  if(r.stop)stats.push(['Ribs, plus two end caps',screen.W+2*p.pad+1],['Smallest additional clearance',r.stop.least+' µm']);
  if(r.tests.length)stats.push(['Season attempts',r.tests.map(([k,t])=>k+(t?'✓':'×')).join(' ')]);
  info+='<details class="spaced"><summary>Build assumptions and limits</summary><div class="keyvals">'+fields(stats)+'</div>'+
    '<p class="quiet">The search maximizes consecutive days on each side of the selected date, then minimizes the largest time change and their total. It compares the listed stock and time grid only.</p>'+
    '<p class="hint">The power bound assumes a uniform rectangular pupil, independent apertures, quadratic scalar diffraction and a contact screen. Wall scatter and wall diffraction are outside the bound. The live screen uses finite-disk ray overlap, a uniform sky estimate and one shared exposure.</p>'+
    '<p class="hint">'+(job.light==='optics'?'Light is illustrative. Contrast is not required for this job.':'Conservative '+light[3]+'∶1 test under the stated radiance and ink assumptions.')+
    ' Preview in lux, direct / diffuse / viewer, '+light.slice(0,3).map(pretty).join(' / ')+'. The hood, material, printer and alignment need physical tests.</p>'+
    (cache.length?button('Undo last project change','undo','small spaced'):'')+'</details>';
  html('outcome',info);
  if($('undo'))action('undo',()=>update(cache.pop(),false));
  action('times',timetable);
}
function timetable(){
  const t=V.table(current);
  openDialog('Viewing windows', '<p class="quiet">Each window gives the local clock start and end. Annual tracks list one reference date. Download the full table for zone and UTC readings.</p>'+
    table(['Site','Date','Frame','Target','Assigned','Start','End'],t.rows.slice(0,400).map(a=>[job.tracks[a[0]-1].name,a[2],a[1],a[5],a[6],a[12].slice(11),a[14].slice(11)]))+
    (t.rows.length>400?'<p class="quiet">First 400 rows shown. Both downloads include all '+t.rows.length+'.</p>':''),
    [['CSV',()=>save('schedule.csv',t.csv,'text/csv')],['Calendar',()=>save('screenings.ics',t.ics,'text/calendar'),'primary']]);
}
function appearances(){
  if(!current?.ok)return;
  html('otherTimes','<div class="spread wrap"><div class="grow"><h2>What else appears?</h2><p class="hint">Search the displayed sites and dates at one-minute intervals.</p></div>'+
    button('Scan daylight','doScan')+'</div><div id="scanReport"></div>'+
    '<div class="spread wrap eyeline"><div class="grow"><h2>Take this plate somewhere else</h2><p class="hint">Check a new location over an entire year without changing the print.</p></div>'+
    button('Find dates','findDates','primary')+'</div>');
  action('findDates',findDates);
  action('doScan',()=>{
    stop();const token=run;
    $('doScan').disabled=true;text('doScan','Reading the masks…');
    setTimeout(guarded(()=>{
      if(token!==run)return;
      const rows=[];
      for(const {i,site,day} of sites){
        const key=i+'@'+day;if(!sweeps.has(key))sweeps.set(key,V.scan(screen,i,day,1));
        for(const pass of sweeps.get(key)){
          const chosen=pass.slots.find(k=>current.frames[k].track===i)??pass.slots[0],f=current.frames[chosen];
          const owner=job.tracks[f.track].name;
          rows.push([site.name,day,F.clock(pass.start+720),F.clock(pass.end+720),owner+' · '+(f.index+1),pass.own?'Own':'Other site']);
        }
      }
      html('scanReport','<div class="eyeline quiet">At least 90% of direct pupil power in one image and '+V.stockLight(job)[3]+
        '∶1 simulated contrast. Endpoints are sampled solar minutes. The test skips flat images and partial end shadows.</div>'+
        (rows.length?table(['Site','Date','First','Last','Movie','At site'],rows):'<p class="hint">No samples met both tests.</p>'));
      $('doScan').disabled=false;text('doScan','Scan again');
    }),10);
  });
}
action('undoProject',()=>{if(cache.length)update(cache.pop(),false);});
action('solve',solve);action('play',()=>play('play','dial',paint));
action('prev',()=>jump(-1));action('next',()=>jump(1));
action('pagePair',()=>{stop();pairOffset=mod(pairOffset+2,job.tracks.length);showSites();appearances();});
action('wide',()=>{stop();wide=!wide;showSites();});
action('homeDay',()=>{stop();shiftDays=0;firstScene();appearances();});
$('previewDate').onchange=guarded(()=>{
  stop();const site=sites[0].i;
  shiftDays=round((F.dayUTC($('previewDate').value)-F.dayUTC(V.stampDay(current,site)))/86400000);showSites();appearances();
});
slide('dial',paint);
$('views').onclick=guarded(e=>{
  const b=e.target.closest('[data-view]');if(!b)return;
  view=b.dataset.view;for(const x of $('views').querySelectorAll('button'))x.setAttribute('aria-pressed',String(x===b));paint();
});
action('download',()=>{check(current?.ok&&screen,'Compile a project first.');stop();save('Sunpost-film-kit.zip',V.kit(screen),'application/zip');});
action('save',()=>save('request.json',JSON.stringify(job,null,2)+'\n','application/json'));
action('open',()=>$('requestFile').click());
$('requestFile').onchange=guarded(async()=>{
  const file=$('requestFile').files[0];$('requestFile').value='';if(!file)return;
  check(file.size<3000000,'Choose a portable request.json under 3 MB.');
  let input=JSON.parse(await file.text());
  if(input.format==='sunpost-field/1'){annual=F.restore(input);go('clock');return;}
  if(!input.tracks?.every(t=>Array.isArray(t.frames)&&t.frames.every(x=>typeof x==='string'&&/^[01]+$/.test(x)))){
    throw Error('Open a saved Fieldbook project or request.json from a compiled folder. Import individual images from the film editor.');
  }
  // Rebuild the portable record on a fixed field list. Never export unknown metadata.
  const keep=(o,fields)=>Object.fromEntries(fields.map(k=>[k,o[k]]));
  const template=data.planner.presets.daylight;
  input=keep(input,[...Object.keys(template),...(input.run_days?['run_days']:[])]);input.tracks=input.tracks.map(t=>keep(t,Object.keys(template.tracks[0])));
  update(input);
});
$('recipe').onchange=guarded(()=>{
  const name=$('recipe').value;
  if(name==='custom')return;
  const d=copy(data.planner.presets[name==='conflict'?'crossing':name]);
  if(name==='conflict'){
    d.title='Two cities at noon';d.move=0;d.tracks=d.tracks.slice(0,2);
    for(const t of d.tracks){t.frames=[t.frames[1]];t.times=['12:00'];t.move=0;}
  }
  update(d);revision=0;$('recipe').value=name;
});

function resizeWord(s,oldSize,next){
  const [w,h]=oldSize,[W,H]=next;if(w===W&&h===H)return s;
  const d=min(W/w,H/h);
  return seq(W*H,k=>{
    const x=floor((k%W+.5-W/2)/d+w/2),y=floor((floor(k/W)+.5-H/2)/d+h/2);
    return x>=0&&x<w&&y>=0&&y<h?s[y*w+x]:'0';
  }).join('');
}
function settings(isNew=false){
  const d=isNew?copy(data.planner.presets.voyage):copy(job);
  if(isNew){
    d.title='My solar film';d.tracks=[{...d.tracks[1],frames:['0'.repeat(88)],times:['12:00']}];
    d.tracks[0].move=d.move=0;
  }
  const all=[['isolated','Isolated pupils'],['periodic','Repeating apertures']];
  const lighting=[['hood','Dark hood · 1 lux at viewer'],['booth','Shaded · 5 lux at viewer'],
    ['outdoor','Open air · 200 lux at viewer'],['optics','Optical separation only']];
  const w=d.guard?d.guard[0]:'11:00',u=d.guard?d.guard[1]:'13:00';
  const flex=max(...d.tracks.map(t=>t.move));
  const depths=[...new Set(data.planner.stocks.filter(p=>!!p.pad===(d.family==='periodic')).map(p=>p.z/1000))].sort((a,b)=>a-b);
  const stock=d.stock_mm.length===depths.length?'':d.stock_mm.join(', ');
  const body='<div class="form">'+input('Project name','title',d.title,'text','maxlength="80"')+
    pair(input('Pixels across','cols',d.size[0],'number'),input('Pixels down','rows',d.size[1],'number'))+
    pair(input('Sheet width, mm','mmX',d.max_mm[0],'number'),input('Sheet height, mm','mmY',d.max_mm[1],'number'))+
    '<p class="quiet">The sheet includes a 10 mm border. Leave another 6 mm per side for PDF margins. A new resolution resamples existing frames with nearest-neighbor fit.</p>'+
    pair(select('Optical layout','family',all,d.family),input('Stock in mm · blank for all','depths',stock))+
    '<p class="quiet" id="stockHint"></p>'+select('Illumination and contrast','light',lighting,d.light)+
    '<div class="third">'+input('Hold each side, min','hold',d.hold,'number')+input('Max move, min','move',flex,'number')+input('Step, min','step',d.step,'number')+'</div>'+
    '<p class="quiet">Set the maximum move to zero for exact appointments. Changing it here replaces the individual site limits.</p>'+
    input('Consecutive days from each date · 0 for symmetric search','fixedRun',d.run_days||0,'number')+
    pair(input('Minimum ± days','season',d.season,'number'),input('Search up to ± days','extend',d.extend,'number'))+
    '<p class="quiet">For a consecutive run, set both symmetric limits to zero. For one day, set all three to zero.</p>'+
    input('Sample date for annual tracks','refDay',d.sample_date,'date')+
    checkbox('Keep other sites’ films out of this solar interval','protect',!!d.guard)+
    '<div id="guardFields" class="stack">'+pair(input('First solar time','guardStart',w,'time'),input('Last solar time','guardEnd',u,'time'))+
    checkbox('Add fins to reject the rest of the day','fins',d.fins)+
    '<p class="quiet">Every appointment must fit inside. Fins require an interval centered on noon and locations within 45° of the equator.</p></div>'+
    checkbox('Let identical frames share printed tiles','share',d.share)+'</div>';
  openDialog(isNew?'New solar display':'Design limits',body,[['Cancel',closeDialog], [isNew?'Choose a site':'Recalculate',()=>{
    d.title=$('title').value.trim();
    const size=[num('cols'),num('rows')];
    check(size.every(x=>Number.isInteger(x)&&x>=1&&x<=128),'Choose a resolution between 1 and 128.');
    const changed=num('move')!==flex;
    const next=copy(d);
    for(const t of next.tracks){
      t.frames=t.frames.map(s=>resizeWord(s,d.size,size));
      if(changed)t.move=num('move');
    }
    const family=$('family').value;
    const stock=$('depths').value.trim();
    const available=[...new Set(data.planner.stocks.filter(p=>!!p.pad===(family==='periodic')).map(p=>p.z/1000))].sort((a,b)=>a-b);
    Object.assign(next,{size,family,max_mm:[num('mmX'),num('mmY')],stock_mm:stock?stock.split(/[,\s]+/).map(Number):available,
      hold:num('hold'),step:num('step'),move:num('move'),season:num('season'),extend:num('extend'),sample_date:$('refDay').value,
      share:$('share').checked,light:$('light').value,fins:$('protect').checked&&$('fins').checked,
      guard:$('protect').checked?[$('guardStart').value,$('guardEnd').value]:null});
    if(num('fixedRun'))next.run_days=num('fixedRun');else delete next.run_days;
    P.valid(next);
    if(isNew){filmEditor(0,next);return;}
    closeDialog();update(next);
  },'primary']]);
  $('protect').onchange=()=>show('guardFields',$('protect').checked);$('protect').onchange();
  $('family').onchange=()=>text('stockHint',$('family').value==='periodic'?'Available thicknesses are 6, 8, 10, 12, 16, 25, 30, 35, 40, 45 and 50 mm.':'Available thicknesses are 6, 8, 10, 12 and 16 mm.');
  $('family').onchange();
}
action('settings',()=>settings(false));action('new',()=>settings(true));action('addSite',()=>filmEditor(job.tracks.length));

function chooseSeason(){
  const seed=job.tracks.find(s=>s.date!=='annual')?.date||job.sample_date;
  const snapshot=copy(job);
  let task=null,token=0;
  function cancel(){
    if(task){task.terminate();task=null;}
    token++;
  }
  function search(){
    cancel();
    const k=token;
    const year=num('seasonYear');
    check(Number.isInteger(year)&&year>=1902&&year<=2098,'Choose a year in 1902–2098.');
    const output=$('seasonAnswer');
    const progress=p=>{
      if(k!==token||!D.open)return;
      output.textContent='Checking runs of '+p.lo+'–'+p.hi+' days · '+p.checks+' intervals tested';
    };
    function finish(result,message){
      if(token!==k||!D.open||output!==$('seasonAnswer'))return;
      cancel();
      if(message){output.textContent=message;return;}
      if(!result.length){
        output.innerHTML='<div class="banner warn">No date in this year fits the fixed solar times under these limits. Widen the sheet, adjust the clock or try another layout.</div>';
        return;
      }
      const p=result.design.profile;
      output.innerHTML='<div class="banner"><strong>'+result.length+' consecutive days</strong><br>'+result.start+' to '+result.end+
        ' inclusive. The search kept all times fixed on '+p.z/1000+' mm stock.</div>'+
        '<p class="hint">'+result.checks+' interval tests. The earliest start breaks a tie. The current print stays active until you apply the dates.</p>'+
        button('Apply this season','useSeason','primary spaced');
      action('useSeason',()=>{closeDialog();update(result.design.job);});
    }
    text('seasonAnswer','Checking a full year of dates on this device…');
    const local=()=>setTimeout(()=>{
      if(token!==k||!D.open)return;
      try{finish(P.bestSeason(snapshot,year,progress));}catch(e){finish(null,e.message);}
    },30);
    if(typeof Worker==='undefined'){local();return;}
    let url;
    try{
      const body=[fieldModel.toString(),routeModel.toString(),
        'onmessage=function(e){try{const x=e.data,m=routeModel(fieldModel(x.data),x.data.planner);postMessage({result:m.bestSeason(x.d,x.year,p=>postMessage({progress:p}))});}catch(e){postMessage({message:e.message});}};'].join('\n');
      url=URL.createObjectURL(new Blob([body],{type:'text/javascript'}));
      task=new Worker(url);
      task.onmessage=e=>e.data.progress?progress(e.data.progress):finish(e.data.result,e.data.message);
      task.onerror=e=>{e.preventDefault();if(k===token){task?.terminate();task=null;local();}};
      task.postMessage({data,d:snapshot,year});
    }catch(_){local();}finally{if(url)URL.revokeObjectURL(url);}
  }
  openDialog('When could the whole film play?', '<p>Find the longest continuous run in one year. All sites use the same dates and their original solar times. This replaces any earlier dates and sets movement to zero. The movies, printing limits, guard and light budget stay fixed.</p>'+
    '<div class="form">'+input('Year','seasonYear',seed.slice(0,4),'number')+'</div><div id="seasonAnswer" role="status"></div>',
    [['Close',()=>{cancel();closeDialog();}],['Search year',search,'primary']]);
  D.onclose=()=>{cancel();D.onclose=null;};
  $('seasonYear').oninput=()=>{cancel();text('seasonAnswer','');};
}
action('yearSearch',chooseSeason);
function findDates(){
  const result=current;
  const opening=locationBook.find(t=>t.name==='Austin');
  const body=siteFields('travel',opening)+'<div class="form">'+pair(input('Calendar year','travelYear',2027,'number'),
    input('Window, ± min','travelHold',job.hold,'number'))+
    '<p class="quiet">Each date must fit every frame of a film, including its full light and alignment budget. The test keeps the same masks and any wall assembly. A cloudy day may still be unreadable.</p></div>'+
    '<div id="destinations"></div>';
  function search(){
    const s=getSite('travel'),year=num('travelYear'),h=num('travelHold');
    const host=$('destinations');
    text('dialogError','');host.innerHTML='<p>Testing a full year of solar directions…</p>';
    setTimeout(guarded(()=>{
      if(!D.open||host!==$('destinations'))return;
      const test=P.findDates(result,s,year,h);
      const total=test.hits.reduce((v,a)=>v+a.length,0);
      const rows=[];
      test.hits.forEach((days,i)=>{
        const runs=[];
        for(const day of days){
          const last=runs.at(-1);
          if(last&&F.add(last[1],1)===day){last[1]=day;last[2]++;}
          else runs.push([day,day,1]);
        }
        const times=result.frames.flatMap((f,k)=>f.track===i?[F.clock(test.times[k])]:[]).join(' · ');
        for(const [a,b,n] of runs)rows.push([job.tracks[i].name,short(a)+(a===b?'':' – '+short(b)),n,times]);
      });
      const title=escape(s.name)+' · '+year+(test.unavailable.length?' · No unique transit on '+test.unavailable.join(', '):'');
      if(!total){
        host.innerHTML='<div class="banner warn"><strong>'+title+'</strong><br>No full film met the contract. Try a shorter window or a different station. Individual images may still appear.</div>';
        return;
      }
      host.innerHTML='<h2>'+title+'</h2><p class="hint">All listed intervals include both dates. Program times here are solar. Local clock times are in the downloads.</p>'+
        table(['Original track','Dates','Days','Solar times'],rows)+'<div class="tools spaced">'+button('Local times CSV','travelCSV')+
        button('Calendar','travelICS')+'</div>';
      action('travelCSV',()=>save('dates.csv',V.table(result,test).csv,'text/csv'));
      action('travelICS',()=>save('dates.ics',V.table(result,test).ics,'text/calendar'));
    }),20);
  }
  openDialog('Find dates on this plate',body,[['Close',closeDialog],['Find dates',search,'primary']]);
  watchSite('travel');
  $('body').oninput=()=>{if($('destinations'))html('destinations','');};
}
function siteFields(prefix,site){
  const choices=[['','Custom coordinates'],...locationBook.map((s,i)=>[i,s.name])];
  const i=locationBook.findIndex(s=>s.name===site.name&&s.lat===site.lat&&s.lon===site.lon);
  return '<div class="form stack">'+pair(select('Location preset',prefix+'Preset',choices,i<0?'':i),
    input('Site name',prefix+'Name',site.name,'text','maxlength="80"'))+
    pair(input('Latitude, north +',prefix+'Lat',site.lat,'number','step="any"'),input('Longitude, east +',prefix+'Lon',site.lon,'number','step="any"'))+
    input('IANA time zone',prefix+'Zone',site.zone)+'</div>';
}
function watchSite(prefix){
  $(prefix+'Preset').onchange=()=>{
    const v=$(prefix+'Preset').value;if(v==='')return;
    const loc=locationBook[+v];
    for(const key of ['Name','Lat','Lon','Zone'])$(prefix+key).value=loc[key.toLowerCase()];
  };
  for(const key of ['Name','Lat','Lon','Zone'])$(prefix+key).oninput=()=>{$(prefix+'Preset').value='';};
}
function getSite(prefix){
  const result={name:$(prefix+'Name').value.trim(),lat:num(prefix+'Lat'),lon:num(prefix+'Lon'),zone:$(prefix+'Zone').value.trim()};
  check(result.name&&result.zone,'Enter a name and an IANA zone such as Asia/Amman.');
  F.validateSite(result);return result;
}
function changeSite(now,fn){
  openDialog('Location',siteFields('loc',now),[['Cancel',closeDialog],['Use location',()=>{const s=getSite('loc');fn(s);closeDialog();},'primary']]);watchSite('loc');
}
function siteButton(id,s,fn){
  const b=el('button','station full');
  const label=el('div','grow');
  label.append(el('b','',s.name),el('small','',s.lat.toFixed(3)+'°, '+s.lon.toFixed(3)+'°'));
  b.append(label,el('span','quiet','Edit'));b.onclick=guarded(()=>changeSite(s,fn));
  $(id).replaceChildren(b);
}

function loadBitmap(image,w,h,cut){
  const c=canvas(w,h,'Frame input'),g=c.getContext('2d',{willReadFrequently:true});
  const a=image.displayWidth||image.width,b=image.displayHeight||image.height;
  const t=min(w/a,h/b),x=round(a*t),y=round(b*t);
  g.fillStyle='black';g.fillRect(0,0,w,h);g.imageSmoothingQuality='high';
  g.drawImage(image,floor((w-x)/2),floor((h-y)/2),x,y);
  const pixels=g.getImageData(0,0,w,h).data;
  const linear=v=>(v/=255,v<.04045?v/12.92:((v+.055)/1.055)**2.4);
  return seq(w*h,i=>Number(.2126*linear(pixels[i*4])+.7152*linear(pixels[i*4+1])+.0722*linear(pixels[i*4+2])>=cut)).join('');
}
async function movie(files,w,h,cut){
  const words=[];
  for(const file of files){
    check(file.size<=32*1024*1024,'Reduce each image below 32 MB.');
    if(file.type==='image/gif'||file.type==='image/webp'){
      check(typeof ImageDecoder!=='undefined','This browser cannot extract animated frames. Use a sequence of PNGs or the Python compiler.');
      const d=new ImageDecoder({type:file.type,data:await file.arrayBuffer()});
      try{
        await d.tracks.ready;await d.completed;
        const count=d.tracks.selectedTrack.frameCount;
        check(count>0&&words.length+count<=64,'Use a movie with 1–64 frames.');
        for(let k=0;k<count;k++){
          const {image}=await d.decode({frameIndex:k});
          try{words.push(loadBitmap(image,w,h,cut));}finally{image.close();}
        }
      }finally{d.close();}
    }else{
      check(['image/png','image/jpeg','image/bmp'].includes(file.type),'Import PNG, JPEG, BMP, GIF or WebP.');
      const image=await createImageBitmap(file);
      try{words.push(loadBitmap(image,w,h,cut));}finally{image.close();}
    }
  }
  check(words.length>0&&words.length<=64,'Choose up to 64 images.');
  return words;
}
function pixelTools(state,w,h,locked){
  return '<div><div class="spread wrap"><h3>Animation · '+w+' × '+h+'</h3>'+
    '<div class="tools">'+button('Clear','clearImage','small')+button('Invert','invert','small')+button('Undo','stepBack','small')+'</div></div>'+
    '<div id="thumbs" class="thumbs spaced"></div><canvas id="drawCanvas" role="application" aria-label="Paint pixels by dragging. Use arrows to move, and space to toggle." tabindex="0"></canvas>'+
    '<div class="tools spaced">'+(locked?'':button('＋ Frame','newFrame','small')+button('Duplicate','duplicate','small')+button('Remove frame','dropFrame','small danger'))+
    button('Import images','importImages','small')+'<input type="file" id="files" accept="image/png,image/jpeg,image/bmp,image/gif,image/webp" multiple hidden></div>'+
    '<p class="hint">Drag to paint or erase. Imported images replace this film in filename order. Choose still images or, where supported, an animated GIF or WebP. You can undo an import.</p>'+
    '<label class="hint">Threshold before importing · <output id="cutValue">50%</output><input type="range" min="1" max="99" value="50" id="cut"></label></div>';
}
function bindPixels(state,w,h,locked,change){
  const board=$('drawCanvas'),g=board.getContext('2d');
  board.width=1060;board.height=480;
  const pitch=min((board.width-26)/w,(board.height-24)/h);
  const ox=(board.width-pitch*w)/2,oy=(board.height-pitch*h)/2;
  const undo=[];
  let dragging=false,on=0,index=0,focus=false;
  function snapshot(){
    undo.push(copy(state));if(undo.length>25)undo.shift();$('stepBack').disabled=false;
  }
  function paintBoard(){
    const word=state.words[state.index];
    g.fillStyle='#102a29';g.fillRect(0,0,board.width,board.height);
    const gap=clamp(pitch*.06,.5,3);
    for(let j=0;j<w*h;j++){
      const x=ox+j%w*pitch,y=oy+floor(j/w)*pitch;
      g.fillStyle=word[j]==='1'?'#ffd080':'#2c4842';
      g.fillRect(x+gap/2,y+gap/2,pitch-gap,pitch-gap);
      if(focus&&j===index){g.lineWidth=3;g.strokeStyle='white';g.strokeRect(x,y,pitch,pitch);}
    }
    const small=$('thumbs').children[state.index];
    if(small)thumb(small.firstElementChild,word,w,h);
  }
  function showFrames(){
    const strip=$('thumbs');strip.replaceChildren();
    state.words.forEach((s,i)=>{
      const b=el('button','thumb'),small=canvas(130,94,'Frame '+(i+1));
      b.setAttribute('aria-pressed',String(i===state.index));
      thumb(small,s,w,h);
      b.append(small,el('span','',state.labels?.[i]||String(i+1)));
      b.onclick=guarded(()=>{state.index=i;showFrames();});
      strip.appendChild(b);
    });
    $('stepBack').disabled=!undo.length;
    if(!locked)$('dropFrame').disabled=state.words.length<2;
    paintBoard();
    const selected=strip.children[state.index];
    if(selected.offsetLeft<strip.scrollLeft||selected.offsetLeft+selected.offsetWidth>strip.scrollLeft+strip.clientWidth)
      strip.scrollLeft=selected.offsetLeft-strip.offsetLeft;
    change?.(state);
  }
  function alter(k,v){
    const s=state.words[state.index];
    state.words[state.index]=s.slice(0,k)+v+s.slice(k+1);paintBoard();
  }
  function position(e){
    const b=board.getBoundingClientRect();
    const x=floor(((e.clientX-b.left)*board.width/b.width-ox)/pitch);
    const y=floor(((e.clientY-b.top)*board.height/b.height-oy)/pitch);
    return x>=0&&y>=0&&x<w&&y<h?y*w+x:-1;
  }
  board.onpointerdown=e=>{
    const k=position(e);if(k<0)return;
    snapshot();focus=false;index=k;dragging=true;board.setPointerCapture?.(e.pointerId);
    on=state.words[state.index][k]==='1'?0:1;alter(k,on);
  };
  board.onpointermove=e=>{
    if(!dragging)return;
    const k=position(e);if(k<0||k===index)return;
    const x=index%w,y=floor(index/w),du=k%w-x,dv=floor(k/w)-y,n=max(abs(du),abs(dv));
    for(let t=1;t<=n;t++)alter((y+round(t*dv/n))*w+x+round(t*du/n),on);
    index=k;
  };
  board.onlostpointercapture=board.onpointerup=board.onpointercancel=()=>{dragging=false;};
  board.onkeydown=e=>{
    const offset={ArrowLeft:-1,ArrowRight:1,ArrowUp:-w,ArrowDown:w};
    if(!(e.key in offset)&&e.key!==' ')return;
    e.preventDefault();focus=true;
    if(e.key===' '){snapshot();alter(index,1-Number(state.words[state.index][index]));}
    else{index=clamp(index+offset[e.key],0,w*h-1);paintBoard();}
  };
  action('clearImage',()=>{snapshot();state.words[state.index]='0'.repeat(w*h);paintBoard();});
  action('invert',()=>{snapshot();state.words[state.index]=Array.from(state.words[state.index],s=>1-Number(s)).join('');paintBoard();});
  action('stepBack',()=>{if(undo.length){Object.assign(state,undo.pop());showFrames();}});
  if(!locked){
    function add(dup){
      check(state.words.length<64,'Up to 64 frames fit in one request.');
      snapshot();
      const i=state.index;
      state.words.splice(i+1,0,dup?state.words[i]:'0'.repeat(w*h));
      const left=P.minutes(state.times[i]),right=i+1<state.times.length?P.minutes(state.times[i+1]):null;
      const next=right===null?left+num('interval'):floor((left+right)/2);
      state.times.splice(i+1,0,F.clock(next));
      state.index++;showFrames();
    }
    action('newFrame',()=>add(false));action('duplicate',()=>add(true));
    action('dropFrame',()=>{
      if(state.words.length<2)return;snapshot();state.words.splice(state.index,1);state.times.splice(state.index,1);
      state.index=min(state.index,state.words.length-1);showFrames();
    });
  }
  $('cut').oninput=()=>text('cutValue',$('cut').value+'%');
  action('importImages',()=>$('files').click());
  $('files').onchange=guarded(async()=>{
    const file=$('files'),items=Array.from(file.files).sort((a,b)=>a.name.localeCompare(b.name,'en',{numeric:true}));
    file.value='';if(!items.length)return;
    const words=await movie(items,w,h,num('cut')/100);
    if(!D.open||file!==$('files'))return;
    if(locked)check(words.length===state.words.length,'Use exactly '+state.words.length+' frames for this annual track.');
    snapshot();state.index=0;
    if(!locked&&words.length!==state.words.length){
      const s=P.minutes($('start').value),dt=num('interval');
      state.times=words.map((_,i)=>F.clock(s+i*dt));
    }
    state.words=words;showFrames();
  });
  showFrames();
}

function filmEditor(i,draft=copy(job)){
  const adding=i===draft.tracks.length;
  if(adding){
    const prior=draft.tracks[0],s=locationBook.find(x=>!draft.tracks.some(t=>x.name===t.name))||locationBook[0];
    draft.tracks.push({...copy(prior),name:s.name,lat:s.lat,lon:s.lon,zone:s.zone,
      frames:prior.frames.map(()=>'0'.repeat(draft.size[0]*draft.size[1]))});
  }
  const t=draft.tracks[i],state={index:0,words:t.frames.slice(),times:t.times.slice()};
  const first=t.times[0],interval=t.times.length>1?P.minutes(t.times[1])-P.minutes(first):30;
  const body=siteFields('track',t)+'<div class="form">'+
    pair(select('Calendar','cycle',[['day','Dated'],['annual','All year']],t.date==='annual'?'annual':'day'),
      input(draft.run_days?'First date':'Center date','day',t.date==='annual'?draft.sample_date:t.date,'date'))+
    pair(select('Read times as','basis',[['solar','Apparent solar'],['local','Local wall clock']],t.clock),
      input('Latitude tolerance, ±°','radius',t.radius,'number','step="any"'))+
    pair(input('Allowed change, ± min','allowed',t.move,'number'),checkbox('Keep the original cadence','rigid',t.rigid))+
    '<div class="third">'+input('Start','start',first,'time')+input('Interval, min','interval',interval,'number')+
    '<div class="col"><span class="label">All frames</span>'+button('Set times','setTimes','small')+'</div></div>'+
    input('Times in frame order','timesList',t.times.join(', '))+
    '<p class="quiet">Use one time per frame. Start and interval take effect when you select Set times.</p></div>'+
    pixelTools(state,...draft.size,false);
  const actions=[];
  if(!adding&&draft.tracks.length>1)actions.push(['Remove site',()=>{
    draft.tracks.splice(i,1);if(draft.tracks.every(v=>v.date==='annual'))draft.season=draft.extend=0;
    if(draft.tracks.every(v=>v.date==='annual'))delete draft.run_days;
    P.valid(draft);closeDialog();update(draft);
  },'danger']);
  actions.push(['Cancel',closeDialog],['Use this film',()=>{
    Object.assign(t,getSite('track'),{date:$('cycle').value==='annual'?'annual':$('day').value,clock:$('basis').value,
      radius:num('radius'),move:num('allowed'),rigid:$('rigid').checked,
      times:$('timesList').value.trim().split(/[\s,]+/),frames:state.words});
    if(draft.tracks.every(v=>v.date==='annual'))draft.season=draft.extend=0;
    if(draft.tracks.every(v=>v.date==='annual'))delete draft.run_days;
    P.valid(draft);closeDialog();update(draft);
  },'primary']);
  openDialog(adding?'Add a new location':'Edit site '+(i+1),body,actions);
  watchSite('track');
  $('cycle').onchange=()=>{$('day').disabled=$('cycle').value==='annual';if($('day').disabled)$('basis').value='solar';};
  $('cycle').onchange();
  $('timesList').onchange=()=>{state.times=$('timesList').value.trim().split(/[\s,]+/);};
  action('setTimes',()=>{
    const start=P.minutes($('start').value),delta=num('interval');
    check(Number.isInteger(delta)&&delta>=1&&start+delta*(state.words.length-1)<1440,'Use positive integer spacing within one day.');
    state.times=state.words.map((_,i)=>F.clock(start+delta*i));$('timesList').value=state.times.join(', ');
  });
  bindPixels(state,...draft.size,false,q=>{$('timesList').value=q.times.join(', ');});
}

// Two-band repeated instrument.
let clockViews=[];
function clockLight(){
  const light={...data.lighting};
  if($('exposureMode').value==='cloud')light.direct_lux=0;
  if($('exposureMode').value==='room')light.viewer_lux=200;
  return light;
}
function showClock(){
  $('clockSites').replaceChildren();$('clockScreens').replaceChildren();
  clockViews=annualSites.map((s,i)=>{
    const b=el('div');b.id='as'+i;$('clockSites').appendChild(b);
    siteButton(b.id,s,next=>{annualSites[i]=next;showClock();});
    return monitor($('clockScreens'),s.name,'');
  });
  $('clockDial').min=min(540,F.C.minutes[0]+690);
  $('clockDial').max=max(900,F.C.minutes.at(-1)+750);
  markTime($('clockMarks'),$('clockDial'),F.C.minutes.map(t=>t+720),clockPaint);
  const [lo,hi]=F.C.latitude_mdeg.map(x=>x/1000);
  html('clockDetail','<h2>'+escape(data.title)+'</h2>'+metrics([
    ['Latitude',lo+'–'+hi+'°','North or south'],
    ['Slots',F.K,F.M+' per band'],
    ['Time margin','±'+F.C.hold_minutes+' min','Around solar hour']])+
    '<p class="hint eyeline">Markers indicate solar labels. Switch to local clock time to see how the same numbers can miss the intended frame. All other sites and hours are exploratory.</p>');
  html('schedulePanel','<h2>Viewing calendar</h2><p class="hint">Use the selected date as the first day. Times depend on longitude and civil time rules.</p>'+
        '<div class="form spaced">'+pair(select('Site','scheduleSite',annualSites.map((v,i)=>[i,v.name]),0),input('Days','calendarDays',1,'number','min="1" max="366"'))+
        '</div><div class="tools spaced">'+button('CSV','acsv')+button('Calendar','aics')+button('Save artwork','saveArt','text')+'</div>');
  for(const format of ['csv','ics'])action('a'+format,()=>{
    const t=annualSites[+$('scheduleSite').value];
    save('annual.'+format,F.calendar(t,$('clockDate').value,num('calendarDays'),format),format==='ics'?'text/calendar':'text/csv');
  });
  action('saveArt',()=>save('annual-draft.json',JSON.stringify(F.art(annual),null,2),'application/json'));
  clockPaint();
}
function clockPaint(){
  const t=+$('clockDial').value,day=$('clockDate').value,wall=$('timeBasis').value==='wall';
  text('clockTime',F.clock(t));text('clockBasis',wall?'wall time':'solar time');
  const light=clockLight();
  clockViews.forEach((q,i)=>{
    const site=annualSites[i],transit=F.noon(site,day);
    const ms=wall?F.wall(site,day,t-720):F.utc(site,transit,t-720);
    const a=F.expose(site,ms,annual,light);
    q.s.textContent=F.parts(ms,site.zone).time;q.localDay.textContent=' local clock';
    q.id.textContent=F.track(site)<0?'Outside bands':(F.track(site)===1?'Southern band':'Northern band');
    const slot=a.slot;
    q.line.textContent=a.s.el<a.s.radius?'Below horizon':slot<0?'Unassigned':a.flux<=0?'No beam':'Frame '+(slot%F.M+1);
    q.level.textContent=a.ratio?pretty(a.ratio)+'∶1 contrast':F.clock(720+a.minute)+' solar';
    diffuser(q.c,F.W,F.H+Number(data.strip),a.levels,light.direct_lux*data.fill*.48*.88**2/PI+light.viewer_lux*.30/PI);
  });
}
for(const s of ['clockDate','timeBasis','exposureMode'])$(s).onchange=guarded(clockPaint);
slide('clockDial',clockPaint);
action('clockPlay',()=>play('clockPlay','clockDial',clockPaint));
action('clockKit',()=>save('Meridian-kit.zip',F.kit(annual),'application/zip'));
function editorAnnual(track){
  const art=F.art(annual),offset=track*F.M;
  const state={index:0,words:art.words.slice(offset,offset+F.M),labels:F.C.minutes.map(v=>F.clock(v+720))};
  openDialog('Edit the '+(track?'southern':'northern')+' film',pixelTools(state,F.W,F.H,true)+
    '<p>Each frame keeps its solar time and the reference cells. Import exactly '+F.M+' images to replace the film.</p>',
    [['Cancel',closeDialog],['Use film',()=>{art.words.splice(offset,F.M,...state.words);annual=F.restore(art);closeDialog();clockPaint();},'primary']]);
  bindPixels(state,F.W,F.H,true);
}
action('drawAnnual',()=>openDialog('Choose a film','<p>The reference row stays fixed while the artwork changes. Drafts are kept in this tab until you save or reload.</p>',
  [['Northern',()=>editorAnnual(0)],['Southern',()=>editorAnnual(1),'primary']]));

// Read the reference strip and reserve all artwork pixels as held-out tests.
let photo=null,corners=[],held=null,clipped=0;
function diagnose(){
  const photoMode=$('readerMode').value==='photo';
  if(photoMode)check(photo&&corners.length===4&&held,'Mark all four corners of the screen first.');
  const s=$('measurements').value.trim().split(/[\s,]+/).map(Number);
  check(s.length===18&&s.every(v=>Number.isFinite(v)&&v>=0),'Supply exactly 18 nonnegative linear readings.');
  const a=F.witness(s,num('eps'),annual,held);
  if(clipped>0){a.status='clipping risk';a.slot=null;}
  const peak=max(...s,1e-9);
  const strip=s.map((v,i)=>'<i title="Cell '+(i+1)+' · '+v.toPrecision(4)+'" style="background:rgb('+
    [15+235*sqrt(v/peak),39+171*sqrt(v/peak),39+85*sqrt(v/peak)].map(round).join(',')+')"></i>').join('');
  const explanations={
    'inconsistent':'No single bad cell can explain these readings within the specified error. Check the corner order, linearity and exposure.',
    'spatial mismatch':'The artwork contradicts all surviving strip readings. Check registration, local glare or unexpected damage.',
    'unresolved':'The strip cannot establish a separation between the brightest dark and dimmest light cells.',
    'clipping risk':'Some sampled pixels reach the camera limits. Reduce glare or change exposure and record again.'
  };
  let body='<span class="kicker">Measured reference row</span><div class="strip">'+strip+'</div>';
  if(a.slot!==null){
    const i=a.slot-1;
    body+='<span class="status ok">Separated across all surviving explanations</span>'+
      metrics([['Band',i<F.M?'North':'South','Optical track'],['Frame',String(i%F.M+1),F.clock(720+F.C.minutes[i%F.M])+' solar'],
        ['Contrast floor',a.floor?((floor(a.floor*100)/100).toFixed(2)+'∶1'):'—','From error intervals']]);
  }else body+='<span class="status warn">No reliable frame · '+escape(a.status)+'</span><p class="hint">'+escape(explanations[a.status])+'</p>';
  if(held)body+='<p class="hint eyeline">'+(a.failed??'—')+' of '+held.length+' held-out pixels inconsistent in the closest explanation. '+(100*clipped).toFixed(3)+'% of samples at a camera limit.</p>';
  if(a.gainLow){
    const rows=a.gainLow.map((v,i)=>[i<5?'North':'South',F.clock(F.C.minutes[i%F.M]+720),v.toFixed(4),a.gainHigh[i].toFixed(4)]);
    body+='<details class="spaced"><summary>Light from each frame</summary>'+
      table(['Band','Solar time','Lower','Upper'],rows)+'<p class="hint">Linear gain intervals cover every remaining bad-cell hypothesis. They cannot identify a city or date.</p></details>';
  }
  html('diagnosis',body);
}
function readExample(){
  if(!data.strip){
    $('decode').disabled=true;$('readerMode').disabled=true;
    html('diagnosis','<h2>This plate has no reference row</h2><p class="hint">Open the supplied Fieldbook with the Observatory plate, or compile an instrumented annual job.</p>');
    return;
  }
  const mode=$('readerMode').value;
  show('photoArea',mode==='photo');show('photoControls',mode==='photo');
  $('measurements').readOnly=mode!=='manual';held=null;clipped=0;
  if(mode==='photo'){
    $('eps').value='0.02';$('measurements').value='';
    html('diagnosis','<h2>Choose a photograph</h2><p class="hint">Use an opaque sRGB photo of the diffuser, with the strip along the bottom. Disable auto-contrast and HDR. For 16-bit linear data use the Python reader.</p>');
    if(photo){photoDraw();if(corners.length===4)readPhoto();}
    return;
  }
  if(mode!=='manual'){
    const u=F.C.latitude_mdeg,s={...data.sites[0],lat:(u[0]+u[1])/2000};
    const ms=F.utc(s,F.noon(s,'2027-06-21'),F.C.minutes[2]);
    const light={...data.lighting};
    if(mode==='even')light.direct_lux=0;
    const a=F.expose(s,ms,annual,light),v=a.levels.slice(-18);
    const scale=max(1,2*max(...v));
    const readings=v.map(q=>q/scale);
    if(mode==='fault')readings[7]=.96;
    $('measurements').value=readings.map(q=>q.toFixed(7)).join(', ');
    $('eps').value='0.002';
  }else if(!$('measurements').value.trim()){
    html('diagnosis','<p>Paste the 18 readings from the left edge through the right edge.</p>');return;
  }
  diagnose();
}
$('readerMode').onchange=guarded(readExample);action('decode',diagnose);
function photoDraw(){
  const a=$('photoCanvas');if(!photo)return;
  const width=min(photo.width,1200);
  a.width=width;a.height=round(photo.height*width/photo.width);
  const ctx=a.getContext('2d');ctx.drawImage(photo,0,0,a.width,a.height);
  ctx.strokeStyle='#ff511b';ctx.lineWidth=2;ctx.beginPath();
  corners.forEach(([u,v],j)=>{
    const x=u*a.width/photo.width,y=v*a.height/photo.height;
    if(!j)ctx.moveTo(x,y);else ctx.lineTo(x,y);
    ctx.fillStyle='#ff652f';ctx.fillRect(x-4,y-4,8,8);
  });
  if(corners.length===4)ctx.closePath();ctx.stroke();
  text('photoNext',corners.length===4?'Four corners marked. The strip is the bottom row.':
    'Select the '+['top left','top right','bottom right','bottom left'][corners.length]+' corner of the active screen, including the strip.');
}
function readPhoto(){
  const c=canvas(photo.width,photo.height,'Original photograph'),g=c.getContext('2d',{willReadFrequently:true});
  g.drawImage(photo,0,0);
  const image=g.getImageData(0,0,c.width,c.height);
  const result=measureFrame(image,corners,F.W,F.H+1,$('photoLinear').checked);
  $('measurements').value=result.levels.slice(-18).join(', ');
  held=result.levels.slice(0,-18);clipped=result.clip;diagnose();
}
$('photoFile').onchange=guarded(async()=>{
  const file=$('photoFile').files[0];if(!file)return;
  const pic=await createImageBitmap(file);
  check(pic.width*pic.height<32000000,'Reduce this photograph below 32 megapixels.');
  if(photo)photo.close();photo=pic;corners=[];held=null;clipped=0;$('measurements').value='';photoDraw();
  html('diagnosis','<p>Mark each corner to measure the strip.</p>');
});
$('photoCanvas').onclick=guarded(e=>{
  check(photo,'Choose a photograph first.');
  if(corners.length===4){corners=[];held=null;clipped=0;$('measurements').value='';html('diagnosis','<p>Complete the four corners.</p>');}
  const q=$('photoCanvas').getBoundingClientRect();
  corners.push([(e.clientX-q.left)*photo.width/q.width,(e.clientY-q.top)*photo.height/q.height]);
  photoDraw();if(corners.length===4)readPhoto();
});
$('photoLinear').onchange=guarded(()=>{if(photo&&corners.length===4)readPhoto();});
action('photoReset',()=>{corners=[];held=null;clipped=0;$('measurements').value='';photoDraw();html('diagnosis','<p>Complete the four corners.</p>');});

// Shadow coordinates on paper are positive to the right and up.
const sample=[[-54.745,-.449],[-36.613,-10.499],[-24.17,-17.368],[-12.395,-23.61],[-1.527,-29.836],[11.627,-36.262],[29.609,-45.761]];
let previousPaper='',markDraft=sample.map(q=>q.join(' ')).join('\n');
function paintPlot(points,heading,clockData=null){
  const c=$('plot'),g=c.getContext('2d'),w=c.width,h=c.height;
  const active=points.filter(Boolean),maxX=max(95,...active.map(p=>abs(p[0]))),maxY=max(65,...active.map(p=>abs(p[1])));
  const step=min((w-110)/(2*maxX),(h-85)/(2*maxY));
  const point=([x,y])=>[w/2+step*x,h/2-step*y];
  function line(row,color,weight){
    g.beginPath();let ready=false;
    for(const q of row){
      if(!q){ready=false;continue;}
      const [x,y]=point(q);
      if(ready)g.lineTo(x,y);else g.moveTo(x,y);ready=true;
    }
    g.strokeStyle=color;g.lineWidth=weight;g.stroke();
  }
  g.fillStyle='#eef1e8';g.fillRect(0,0,w,h);
  for(let i=-150;i<=150;i+=10){
    line([[i,-140],[i,140]],i?'#d2dbd0':'#789787',i?1:2);
    line([[-170,i],[170,i]],i?'#d2dbd0':'#789787',i?1:2);
  }
  if(clockData)for(const p of clockData.hours)line(p,'#669e94',1.4);
  line(points,'#c6612b',3);
  g.font='18px Inter, sans-serif';g.fillStyle='#204340';g.textAlign='center';
  const labels=clockData?clockData.marks:points;
  labels.forEach((p,k)=>{
    if(!p)return;
    const [x,y]=point(p);
    if(x<14||y<14||x>w-14||y>h-14)return;
    g.fillStyle='#c6612b';g.beginPath();g.arc(x,y,6,0,2*PI);g.fill();
    g.fillStyle='#204340';g.fillText(String(clockData?k+7:k+1),x,y-11);
  });
  if(heading!==null){
    const a=heading*PI/180,x=160*Math.sin(a),y=-160*Math.cos(a);
    g.beginPath();g.moveTo(w/2,h/2);g.lineTo(w/2+x,h/2+y);g.strokeStyle='#08685b';g.lineWidth=5;g.stroke();
    g.fillStyle='#08685b';g.fillText('N',w/2+x*1.12,h/2+y*1.12);
  }
  g.fillStyle='#153736';g.beginPath();g.arc(w/2,h/2,7,0,2*PI);g.fill();
  g.font='17px Inter,sans-serif';g.textAlign='left';g.fillText('Paper coordinates · mm',18,28);
}
function paperPoints(){
  const pts=$('points').value.trim().split(/\n/).map(r=>r.trim().split(/[,\s]+/).map(Number));
  check(pts.every(p=>p.length===2&&p.every(Number.isFinite)),'Use one x and y pair per line.');
  return pts;
}
function updatePaper(){
  const mode=$('paperMode').value,h=num('height');
  let body;
  if(mode==='clock'){
    const day=$('paperDate').value;
    const knots=F.knots(station,day,h);
    const p=F.parts(F.noon(station,day),station.zone);
    body='<h2>'+escape(station.name)+' · '+escape(short(day))+'</h2><p class="hint">The orange line follows this day. Teal curves mark half-hour steps in solar time. Local noon by the Sun is at '+p.time+'. Check the 50 mm bar after printing.</p>';
    paintPlot(knots.arc.map(q=>q&&abs(q[0])<=105&&abs(q[1])<=80?q:null),0,knots);
  }else if(mode==='survey'){
    const points=paperPoints(),r=F.survey(points,h,num('markError'));
    const ref=JSON.stringify(sample)===JSON.stringify(points);
    body=(ref?'<span class="kicker">Simulated example · replace with your marks</span>':'')+
      (r.identified?'<h2 class="vspace">True north is '+pretty(r.heading)+'° clockwise from the top</h2>'+
      metrics([['Latitude',pretty(r.latitude)+'°','Positive north'],['North limit',r.bearing===null?'Unresolved':'±'+pretty(r.bearing)+'°','Conditional bound'],
        ['Arc',pretty(r.span)+'°','Observed sweep']])+
      '<p class="hint eyeline">Latitude interval '+r.interval.map(x=>pretty(x)+'°').join(' to ')+'. Assumes ±0.15 mm in post height, 0.1° in ray angle and 0.2° of declination variation. A broad bound can be inadequate for a plate.</p>'+
      '<p class="hint">Solar times in mark order · '+r.times.map(F.clock).join(' · ')+'</p>':
      '<h2>Orientation unresolved</h2><p>Spread the marks farther apart over the same day and recheck the post height. This arc leaves multiple orientations.</p>');
    paintPlot(points,r.identified?r.heading:null);
  }else{
    const points=paperPoints(),stamp=$('aimTime').value;
    check(points.length===1&&/(?:Z|[+-]\d\d:\d\d)$/.test(stamp),'Use one mark and a timestamp ending in Z or a UTC offset.');
    const a=F.aim(station,Date.parse(stamp),...points[0],h,num('markError'));
    body='<h2>True north is '+pretty(a.heading)+'° clockwise from the top</h2>'+
      metrics([['North limit','±'+pretty(a.bearing)+'°','Assumes 0.02° ray error'],['Measured',pretty(a.actual)+' mm','Tip distance'],['Expected',pretty(a.expected)+' mm','Geometry']]);
    if(abs(a.expected-a.actual)>num('markError')+.25)body+='<p class="banner warn spaced">The shadow length differs from the prediction. Recheck coordinates, timestamp, level and height before using this direction.</p>';
    paintPlot(points,a.heading);
  }
  html('paperResult',body);
}
function paperMode(){
  const mode=$('paperMode').value;
  siteButton('paperSite',station,s=>{station=s;paperMode();});
  show('paperSite',mode!=='survey');show('paperDay',mode==='clock');show('paperWhen',mode==='aim');
  show('paperError',mode!=='clock');show('paperMarks',mode!=='clock');
  text('paperPrint',mode==='clock'?'↓ Solar clock SVG':'↓ Blank grid SVG');
  if(previousPaper==='survey')markDraft=$('points').value;
  if(mode==='survey')$('points').value=markDraft;
  if(mode==='aim'&&previousPaper!=='aim'){
    const t=F.sun(F.validateSite(station),Date.parse($('aimTime').value));
    $('points').value=t.q.map(x=>(x*num('height')).toFixed(3)).join(' ');
  }
  previousPaper=mode;updatePaper();
}
$('paperMode').onchange=guarded(paperMode);
action('paperPrint',()=>save('Sunpost-clock.svg',F.paper(station,$('paperDate').value,num('height'),$('paperMode').value!=='clock'),'image/svg+xml'));
action('calculate',()=>{try{updatePaper();}catch(e){html('paperResult','<p class="error">'+escape(e.message)+'</p>');$('plot').getContext('2d').clearRect(0,0,$('plot').width,$('plot').height);}});
sidebar();solve();
})();
