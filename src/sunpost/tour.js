// A single offset changes all longitudes. Hold the resulting UTC offset
// constant over the 72-minute show, including moments between appointments.
const origins=[0,7,14].map(i=>D.events[i].site), refMs=Date.parse(D.events[3].iso);
const local=(a)=>mod(a+180,360)-180;
const controls={dx:0,dy:0,sky:D.light.diffuse_lux,room:D.light.viewer_lux,direct:D.light.direct_lux,cloudy:false};
const north=['#8eddd5','#ffce77','#ff9992'], names=['Whale','Sailboat','Bird'];
function celestial(ms){
  const s=sun({lat:0,lon:0,pressure:0,temperature:15},ms);
  const e=s.el*rad,az=s.az*rad,b=sin(rad*8.794/3600)*s.radius/.266563;
  const m=-b*sin(e)+sqrt(1-b*b*cos(e)**2);
  return [atan2(-m*cos(e)*sin(az),m*sin(e)+b),asin(m*cos(e)*cos(az))];
}
function offset(rotation,days){
  if(rotation===0&&days===0)return 0;
  const target=celestial(refMs)[0]-rotation*rad;
  const coarse=days*86400000+(abs(rotation)===180?180:-rotation)*240000;
  let lo=coarse-10800000,hi=coarse+10800000;
  for(let i=0;i<42;i++){
    const middle=(hi+lo)/2,x=celestial(refMs+middle)[0]-target;
    if(atan2(sin(x),cos(x))<0)lo=middle;else hi=middle;
  }
  return Math.round((lo+hi)/2);
}
function observation(state){
  const {turn,day,track,minute}=state;
  const shift=track?offset(turn,day):day*86400000;
  const ms=refMs+shift+(minute-36)*60000;
  const sites=origins.map(s=>({...s,lon:local(s.lon+turn)}));
  const levels=sites.map(s=>project(s,ms,controls,3));
  return {ms,shift,sites,levels};
}
function table(state){
  const {sites,shift}=observation({...state,minute:36});
  const rows=['event,track,latitude_north_deg,longitude_east_deg,utc,azimuth_deg,elevation_deg,status'];
  for(const [i,e] of D.events.entries()){
    const s=sites[e.id],ms=Date.parse(e.iso)+shift,frame=project(s,ms,controls,3);
    rows.push([i+1,names[e.id],s.lat.toFixed(4),s.lon.toFixed(4),new Date(ms).toISOString(),
               frame.s.az.toFixed(5),frame.s.el.toFixed(5),frame.state||'modeled'].join(','));
  }
  return rows.join('\r\n')+'\r\n';
}
const printLongitude=(x,d=2)=>abs(x).toFixed(d)+'°'+(x<0?'W':x>0?'E':'');
function plotFilm(canvas,frame){
  const g=canvas.getContext('2d'),w=canvas.width,h=canvas.height,z=w/W;
  g.fillStyle='#0c0e0e';g.fillRect(0,0,w,h);
  if(frame.state){
    g.strokeStyle='#22292a';g.lineWidth=2;g.beginPath();
    for(let i=-h;i<w;i+=18){g.moveTo(i,h);g.lineTo(i+h,0)}
    g.stroke();
    g.font='500 22px Inter, sans-serif';g.textAlign='center';g.fillStyle='#dededc';
    g.fillText(frame.notice,w/2,h/2+7);
    return;
  }
  for(let i=0;i<frame.Y.length;i++){
    const t=clip(frame.Y[i]/D.white,0,1);
    const f=t<.0031308?12.92*t:1.055*t**(1/2.4)-.055;
    g.fillStyle='rgb('+[255,213,135].map(y=>Math.round(f*y)).join(',')+')';
    g.fillRect(z*(i%W),z*Math.floor(i/W),z-1,z-1);
  }
}
function mapGeometry(width,height){
  const mobile=width<610,dx=mobile?12:27,top=mobile?9:13,bottom=height-(mobile?24:30);
  const X=v=>dx+(width-2*dx)*(v+180)/360;
  const Y=v=>top+(bottom-top)*(82-v)/88;
  return {X,Y,dx,top,bottom,mobile};
}
function drawAtlas(canvas,obs,width,height){
  const g=canvas.getContext('2d'), {X,Y,dx,top,bottom,mobile}=mapGeometry(width,height);
  const [angle,dec]=celestial(obs.ms);
  g.setTransform(canvas.width/width,0,0,canvas.height/height,0,0);
  g.fillStyle='#11191c';g.fillRect(0,0,width,height);
  g.save();g.beginPath();g.rect(dx,top,width-2*dx,bottom-top);g.clip();
  g.fillStyle='#384548';
  for(const polygon of BOOK.land){
    g.beginPath();
    for(const ring of polygon){
      for(let i=0;i<ring.length;i++){
        const [lon,lat]=ring[i];if(i)g.lineTo(X(lon),Y(lat));else g.moveTo(X(lon),Y(lat));
      }
      g.closePath();
    }
    g.fill('evenodd');
  }
  g.strokeStyle='#596769';g.globalAlpha=.35;g.lineWidth=.6;g.beginPath();
  for(let lon=-180;lon<=180;lon+=30){g.moveTo(X(lon),top);g.lineTo(X(lon),bottom)}
  for(let lat=0;lat<=80;lat+=20){g.moveTo(dx,Y(lat));g.lineTo(width-dx,Y(lat))}
  g.stroke();g.globalAlpha=1;
  // The solar terminator satisfies sin(lat)sin(dec)+cos(lat)cos(dec)cos(H)=0.
  g.fillStyle='rgba(0,3,7,.61)';g.beginPath();
  g.moveTo(dx,dec>=0?bottom:top);
  for(let k=0;k<=720;k++){
    const lon=k/2-180,H0=angle+lon*rad;
    const lat=atan2(-cos(dec)*cos(H0)*Math.sign(dec||1),abs(sin(dec)))/rad;
    g.lineTo(X(lon),Y(clip(lat,-6,82)));
  }
  g.lineTo(width-dx,dec>=0?bottom:top);g.closePath();g.fill();
  const x=X(local(-angle/rad)),y=Y(dec/rad);
  if(!mobile&&y>=top&&y<bottom){
    g.beginPath();g.arc(x,y,4.5,0,2*pi);g.fillStyle='#ffcb68';g.fill();
    g.lineWidth=1.2;g.strokeStyle='#ffcb68';g.beginPath();
    for(let i=0;i<8;i++){let u=i*pi/4;g.moveTo(x+cos(u)*7,y+sin(u)*7);g.lineTo(x+cos(u)*10,y+sin(u)*10)}
    g.stroke();
  }
  g.restore();
  g.font=(mobile?10:11.5)+'px Inter, sans-serif';g.fillStyle='#b6c1c3';g.textAlign='center';
  for(let lon=-180;lon<=180;lon+=(mobile?90:45)){
    const pos=clip(X(lon),25,width-25);
    g.fillText(printLongitude(lon,0),pos,height-8);
  }
  obs.sites.forEach((s,i)=>{
    const z=X(s.lon),v=Y(s.lat);
    g.strokeStyle=north[i];g.globalAlpha=.86;g.lineWidth=1.1;
    g.setLineDash([4,4]);g.beginPath();g.moveTo(dx,v);g.lineTo(width-dx,v);g.stroke();g.setLineDash([]);g.globalAlpha=1;
    if(!mobile&&abs(z-X(origins[i].lon))>24){
      g.beginPath();g.arc(X(origins[i].lon),v,3.6,0,2*pi);g.fillStyle='#11191c';g.fill();g.stroke();
    }
    const radius=mobile?9:11;
    g.beginPath();g.arc(z,v,radius+2,0,2*pi);g.fillStyle='#060808';g.fill();
    g.beginPath();g.arc(z,v,radius,0,2*pi);g.fillStyle=north[i];g.fill();
    g.fillStyle='#090b0c';g.font='bold '+(mobile?10:12)+'px Inter, sans-serif';
    g.fillText('ABC'[i],z,v+(mobile?3.4:4.3));
    if(!mobile){
      const left=z<width-154?z+18:z-130;
      g.fillStyle='#0c1316';g.fillRect(left,v-11,112,22);g.fillStyle='#f3f4f4';
      g.font='500 12px Inter, sans-serif';
      const atOrigin=abs(local(s.lon-origins[i].lon))<1e-6;
      g.fillText(atOrigin?s.name:printLongitude(s.lon,3),left+56,v+4.4);
    }
  });
}
function message(state,obs){
  const blank=obs.levels.filter(x=>x.state).length;
  if(blank)return blank===3?'All three sites are outside the modeled daylight range.':'Hatching marks a site outside the modeled daylight range.';
  if(state.day!==0)return 'Different dates change the Sun’s path. The screen can show parts of other frames.';
  if(!state.track&&state.turn!==0)return 'Same UTC, different angle. A repeated patch of the print can select another picture.';
  if(state.turn===0)return 'Original sites · Reykjavík, Lisbon and Dakar at the same instant.';
  return 'The three copies keep their latitude. One time shift moves the whole show.';
}
function utc(ms){
  const z=new Date(ms);
  return z.getUTCDate()+' '+['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][z.getUTCMonth()]+' '+z.getUTCFullYear()+'   '+z.toISOString().slice(11,19)+' UTC';
}
function startTour(){
  const get=id=>document.getElementById(id), atlas=get('map'), timeline=get('phase');
  const baseline={turn:0,day:0,track:true,minute:36};
  let model={...baseline},running=false,last=0,handle=0,refresh=0;
  function render(){
    const obs=observation(model);
    obs.levels.forEach((r,i)=>{
      plotFilm(get('film'+i),r);
      get('info'+i).textContent=r.state?r.notice:'Sun '+r.s.el.toFixed(1)+'° high   ·   peak '+r.high.toFixed(1)+' cd/m²';
      get('geo'+i).textContent=obs.sites[i].lat.toFixed(2)+'°N   '+printLongitude(obs.sites[i].lon);
    });
    const bounds=atlas.getBoundingClientRect();
    if(bounds.width>0&&bounds.height>0)drawAtlas(atlas,obs,bounds.width,bounds.height);
    get('clock').dateTime=new Date(obs.ms).toISOString();
    get('clock').textContent=utc(obs.ms);
    get('minute').textContent=(model.minute%1?model.minute.toFixed(2):model.minute)+' / 72 min';
    get('msg').textContent=message(model,obs);
    const dt=Math.round(abs(obs.shift)/1000);
    get('shift').textContent=dt?Math.floor(dt/3600)+'h '+Math.floor(dt/60)%60+'m '+dt%60+'s '+(obs.shift<0?'earlier':'later'):'No clock change';
    atlas.setAttribute('aria-valuenow',String(model.turn));
    atlas.setAttribute('aria-valuetext',abs(model.turn).toFixed(1)+' degrees '+(model.turn<0?'west':'east'));
  }
  function queue(){if(!refresh)refresh=requestAnimationFrame(()=>{refresh=0;render()})}
  function setTurn(turn){
    model.turn=clip(Math.round(turn*10000)/10000,-180,180);
    get('slide').value=model.turn;get('delta').value=model.turn;queue();
  }
  function mode(solar){
    model.track=solar;
    get('follow').setAttribute('aria-pressed',String(solar));
    get('fixed').setAttribute('aria-pressed',String(!solar));queue();
  }
  function stop(){running=false;cancelAnimationFrame(handle);get('play').textContent='Play'}
  function tick(t){
    if(!running)return;
    if(!last||t-last>=75){
      if(last)model.minute=mod(model.minute+Math.min(t-last,750)*.006,72);
      model.minute=Math.round(model.minute*4)/4;
      timeline.value=model.minute;render();last=t;
    }
    handle=requestAnimationFrame(tick);
  }
  get('scale').textContent=D.white.toFixed(1)+' cd/m²';
  get('follow').onclick=()=>mode(true);get('fixed').onclick=()=>mode(false);
  get('day').onchange=e=>{model.day=Number(e.target.value);queue()};
  get('delta').onchange=e=>{const z=e.target.valueAsNumber;setTurn(Number.isFinite(z)?z:model.turn)};
  get('slide').oninput=e=>setTurn(Number(e.target.value));
  timeline.oninput=e=>{stop();model.minute=Number(e.target.value);queue()};
  get('reset').onclick=()=>{stop();model={...baseline};get('day').value=0;timeline.value=model.minute;mode(true);setTurn(0)};
  get('play').onclick=()=>{
    if(running){stop();return}
    running=true;last=0;get('play').textContent='Pause';handle=requestAnimationFrame(tick);
  };
  let active=null;
  function point(e){
    const rect=atlas.getBoundingClientRect();
    const {dx}=mapGeometry(rect.width,rect.height);
    const lon=360*clip((e.clientX-rect.left-dx)/(rect.width-2*dx),0,1)-180;
    setTurn(local(lon-origins[active].lon));
  }
  atlas.onpointerdown=e=>{
    if(active!==null)return;
    const rect=atlas.getBoundingClientRect(),{Y}=mapGeometry(rect.width,rect.height);
    const gaps=origins.map(s=>abs(Y(s.lat)-e.clientY+rect.top));
    active=gaps.indexOf(Math.min(...gaps));
    atlas.setPointerCapture(e.pointerId);point(e);
  };
  atlas.onpointermove=e=>{if(active!==null&&atlas.hasPointerCapture(e.pointerId))point(e)};
  atlas.onpointerup=atlas.onpointercancel=atlas.onlostpointercapture=()=>{active=null};
  atlas.onkeydown=e=>{
    const v={ArrowLeft:-1,ArrowRight:1,ArrowUp:1,ArrowDown:-1}[e.key];
    if(v){e.preventDefault();setTurn(model.turn+v*(e.shiftKey?10:1))}
  };
  get('save').onclick=()=>{
    const stamp=table(model),url=URL.createObjectURL(new Blob([stamp],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download='Sunpost-tour.csv';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  };
  window.addEventListener('resize',queue);
  if(document.fonts)document.fonts.ready.then(queue);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  render();
}
startTour();
