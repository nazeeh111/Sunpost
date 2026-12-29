/* Inverse address atlas. Equirectangular, Natural Earth 1:110m public domain. */
function setupLibrary(){
  const swap=$('library');
  $('choose').hidden=BOOK.editions.length===1;
  BOOK.editions.forEach((a,i)=>swap.add(new Option(a.name,i)));
  swap.value=edition;
  swap.onchange=()=>{
    stop();location.hash='plate='+swap.value;location.reload();
  };
  $('get').hidden=!BOOK.editions[edition].download;
  $('get').onclick=()=>{
    const f=Uint8Array.from(atob(BOOK.editions[edition].download),c=>c.charCodeAt(0));
    const url=URL.createObjectURL(new Blob([f],{type:'application/zip'}));
    const a=document.createElement('a');a.href=url;a.download='Sunpost-film-'+(edition+1)+'.zip';
    a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
  };
}
let selectedEvent=0;
const repeats=()=>D.repeats[selectedEvent];
const matchTime=()=>geoMs===D.events[selectedEvent].ms&&controls.day===0;
function positionCanvas(){
  const c=$('world'),g=c.getContext('2d'),w=c.width,h=c.height;
  const X=v=>w*(180+v)/360,Y=v=>h*(90-v)/180;
  g.fillStyle='#111';g.fillRect(0,0,w,h);
  g.strokeStyle='#232323';g.lineWidth=1;
  g.beginPath();
  for(let i=-180;i<180;i+=30){g.moveTo(X(i),0);g.lineTo(X(i),h)}
  for(let i=-60;i<=60;i+=30){g.moveTo(0,Y(i));g.lineTo(w,Y(i))}
  g.stroke();g.fillStyle='#434343';
  for(const polygon of BOOK.land){
    g.beginPath();
    for(const ring of polygon)for(const [i,[lon,lat]] of ring.entries()){
      if(i)g.lineTo(X(lon),Y(lat));else g.moveTo(X(lon),Y(lat));
    }
    g.fill('evenodd');
  }
  const disc=(lat,lon,color,size,fill)=>{
    g.beginPath();g.arc(X(lon),Y(lat),size,0,2*pi);
    g.lineWidth=2.5;g.strokeStyle=color;g.fillStyle=color;
    if(fill)g.fill();else g.stroke();
  };
  if(matchTime()){
    for(const [lat,lon] of repeats())disc(lat,lon,'#e7e7e7',6,false);
    const v=D.events[selectedEvent].site;
    disc(v.lat,v.lon,'#fff',7,true);
  }
  disc(geoSite.lat,geoSite.lon,'#090909',11,true);
  disc(geoSite.lat,geoSite.lon,'#f2b33d',9,true);
  $('repeatText').textContent=matchTime()?
    repeats().length+' other locations put the spot at this same position in a pixel. Brightness and blur can differ. Select a ring or choose a coordinate below.':
    'Choose an appointment above to find places with the same spot position. The map marks the current coordinates.';
  $('other').hidden=!matchTime()||!repeats().length;
}
function selectPoint(lat,lon,name,model){
  $('lat').value=lat;$('lon').value=lon;
  geoSite={...model,name,lat,lon,zone:'UTC'};
  paint();
}
function ring(index){
  const e=D.events[selectedEvent];
  if(index<0)selectPoint(e.site.lat,e.site.lon,e.site.name,e.site);
  else{
    const [lat,lon]=repeats()[index];
    selectPoint(lat,lon,'Repeated position',e.site);
  }
}
function setupMap(){
  for(const [i,e] of D.events.entries()){
    $('starting').add(new Option(e.site.name+' · '+e.iso.slice(0,10)+' · '+e.iso.slice(11,16)+' UTC',i));
  }
  $('world').addEventListener('click',ev=>{
    const b=ev.currentTarget.getBoundingClientRect();
    const lat=90-180*(ev.clientY-b.top)/b.height;
    const lon=-180+360*(ev.clientX-b.left)/b.width;
    let dist=10,hit=null;
    if(matchTime()){
      const ref=D.events[selectedEvent].site;
      [[ref.lat,ref.lon],...repeats()].forEach(([a,b1],i)=>{
        const r=hypot((a-lat)*b.height/180,(b1-lon)*b.width/360);
        if(r<dist){hit=i-1;dist=r}
      });
    }
    if(hit!==null){$('other').value=hit;ring(hit)}
    else{
      $('other').value=-2;
      selectPoint(+lat.toFixed(4),+lon.toFixed(4),'Map location',{pressure:1010,temperature:15});
    }
  });
  $('other').onchange=()=>{const n=Number($('other').value);if(n>=-1)ring(n)};
}
function setAppointment(index){
  selectedEvent=index;
  $('starting').value=index;
  const chosen=D.events[index];
  controls.day=0;updateSliders();
  $('lat').value=chosen.site.lat;$('lon').value=chosen.site.lon;
  geoMs=chosen.ms;
  $('utc').value=new Date(geoMs).toISOString().slice(0,19);
  geoSite={...chosen.site,zone:'UTC'};
  const options=$('other');
  options.replaceChildren();
  options.add(new Option('Select a map position',-2));
  options.add(new Option('Original · '+chosen.site.name,-1));
  repeats().forEach(([lat,lon,n,m],i)=>options.add(new Option(coord({lat,lon})+' · shift ('+n+', '+m+')',i)));
  options.value=-1;
}
