/* An animated data figure. Execute a trusted Fieldbook, preserve the optical
   exposure, check simulated coefficients and save source frames privately. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),crypto=require('node:crypto');
const {createCanvas,GlobalFonts}=require('@napi-rs/canvas');
const [file,out]=process.argv.slice(2);
const page=fs.readFileSync(file,'utf8');
const data=JSON.parse(page.match(/<script type="application\/json" id="job-data">([\s\S]*?)<\/script>/)[1]);
const script=page.match(/<script>([\s\S]*?)<\/script>/)[1];
vm.runInThisContext(script);
const F=fieldModel(data),P=routeModel(F,data.planner),V=routeViewer(F,data,P);
const r=P.compile(data.planner.presets.daylight);
const d=V.layout(r),p=r.profile,light=V.stockLight(r.job);
if(!r.ok||r.cost[0]||r.days!==15)throw Error('Check the reference design');
const root=path.resolve(__dirname,'..');
if(!GlobalFonts.registerFromPath(path.join(root,'src/sunpost/InterVariable.woff2'),'Inter'))throw Error('Inter unavailable');
for(const [key,contents] of Object.entries(V.files(d)))if(key.endsWith('.svg')){
  if(fs.readFileSync(path.join(root,'routes/daylight',key),'utf8')!==contents)throw Error('Mask drift, '+key);
}
const W=1340,H=660;
const canvas=createCanvas(W,H),g=canvas.getContext('2d');
const white='#f5f4ed',faint='#adc3b9',gold='#ffd18a',coral='#ed8c56',teal='#71dcbb',dark='#0f2424';
const tones=[coral,teal];
const mid=r.job.tracks.map(s=>F.noon(s,s.date));
const clocks=r.job.tracks.map(s=>s.zone);
const maxLight=light[0]*4*p.half*p.hy/p.pitch**2*.48*.88**2/Math.PI;
function label(x,y,value,px,weight,color=white,align='left',width=Infinity){
  g.font=(Math.round(weight/100)*100)+' '+px+'px Inter, sans-serif';g.textAlign=align;g.fillStyle=color;
  if(g.measureText(value).width>width)throw Error('Label overflow '+value);
  g.fillText(value,x,y);
}
function rect(x,y,w,h,fill,rad=0){g.fillStyle=fill;g.beginPath();g.roundRect(x,y,w,h,rad);g.fill();}
function circ(x,y,a,fill){g.fillStyle=fill;g.beginPath();g.arc(x,y,a,0,2*Math.PI);g.fill();}
function screen(x,y,q){
  const pitch=38;
  rect(x-11,y-11,440,326,'#51635b',13);rect(x-9,y-9,436,322,'#213c38',12);
  rect(x-4,y-4,426,312,'#0a1a1a',7);
  for(let i=0;i<q.levels.length;i++){
    const a=x+(i%11)*pitch+1,b=y+Math.floor(i/11)*pitch+1;
    const v=Math.min(1,Math.max(0,q.levels[i]/maxLight))**.62;
    const t='rgb('+Math.round(12+243*v)+','+Math.round(33+184*v)+','+Math.round(32+96*v)+')';
    rect(a,b,36,36,t,2.6);
  }
}
function key(x,y,n,q){
  const id=d.tags[n];if(id<0)return '#0c1e20';
  const group=r.frames[d.lookup.indexOf(id)].track;
  const base=group?[37,128,114]:[163,85,57];
  const b=q[group].hit[id]*.68;
  const rgb=base.map((v,i)=>Math.round(v+b*([252,245,216][i]-v)));
  return 'rgb('+rgb.join(',')+')';
}
function apertureMap(x,y,states){
  const n=d.n,size=n*4;
  rect(x-2,y-2,size+4,size+4,'#556e66',2);
  for(let k=0;k<n*n;k++)rect(x+(k%n)*4,y+Math.floor(k/n)*4,4,4,key(x,y,k,states));
  for(let j=0;j<2;j++){
    const [u,v]=states[j].spot.map(t=>size*(.5+t/p.pitch));
    const dx=p.half*size/p.pitch,dy=p.hy*size/p.pitch;
    g.strokeStyle=tones[j];g.lineWidth=3;
    g.strokeRect(x+u-dx-2,y+v-dy-2,2*dx+4,2*dy+4);
    rect(x+u-dx,y+v-dy,2*dx,2*dy,'#fffaeb');
  }
}
function render(minute){
  const rays=r.job.tracks.map((s,i)=>{
    const ms=F.utc(s,mid[i],minute-720),q=V.expose(d,s,ms);
    return {...q,wall:F.parts(ms,clocks[i]).time};
  });
  rect(0,0,W,H,dark);
  circ(60,42,15,gold);rect(40,42,40,4,dark);rect(40,50,40,4,dark);
  label(88,52,'Sunpost',30,650);
  label(233,51,'Daylight',24,450,faint);
  label(W-44,47,'21 JUN 2027    /    SIMULATED LIGHT',16,550,faint,'right',430);
  rect(43,78,W-86,1,'#3c524e');
  for(const [i,x] of [54,868].entries()){
    circ(x,120,6,tones[i]);
    label(x+17,129,r.job.tracks[i].name,28,610,white,'left',260);
    label(x+418,128,rays[i].wall,22,500,faint,'right');
    screen(x,159,rays[i]);
    const f=rays[i],index=f.slots[0];
    const title=f.peak>=.9?'Frame '+(r.frames[index].index+1):f.peak>.01?'Transition':'No frame';
    label(x,502,title,20,600,white);
    label(x+418,502,'Peak '+Math.max(...f.levels).toFixed(1)+' cd/m²',17,450,faint,'right');
  }
  label(W/2,154,'ONE CELL',16,600,faint,'center');
  apertureMap(W/2-d.n*2,186,rays);
  label(W/2,469,'Both light paths',18,500,white,'center');
  label(W/2,494,'12.4 mm pitch',16,450,faint,'center');
  rect(43,532,W-86,1,'#3c524e');
  label(45,594,F.clock(minute),44,570,gold);
  label(46,626,'Apparent solar time',16,500,faint);
  const tx=t=>294+15.5*(t-690);
  rect(tx(690),591,tx(750)-tx(690),3,'#486461',2);
  for(const t of [693,720,747]){
    rect(tx(t-2),587,62,11,'#81978e',6);
    label(tx(t),627,F.clock(t),17,480,white,'center');
  }
  for(let t=690;t<=750;t+=3)rect(tx(t),575,1,7,'#637c75');
  circ(tx(minute),592,10,gold);circ(tx(minute),592,4,'#604225');
  return rays.map(v=>({local:v.wall,direct:v.hit,maximum_cd_m2:Math.max(...v.levels)}));
}
fs.mkdirSync(out);
const traces=[];
for(let minute=693;minute<=747;minute++){
  const scene=render(minute);
  const name='frame-'+minute+'.png';
  fs.writeFileSync(path.join(out,name),canvas.toBuffer('image/png'));
  traces.push({minute,scene,file:name,duration_ms:[693,720,747].includes(minute)?920:100});
}
const digest=v=>crypto.createHash('sha256').update(v).digest('hex');
fs.writeFileSync(path.join(out,'records.json'),JSON.stringify({
  input_sha256:digest(JSON.stringify(r.job)),entrance_sha256:digest(V.film(d,true)),code_sha256:digest(V.film(d,false)),
  canvas:[W,H],display_white_cd_m2:maxLight,source:'geometric disk quadrature and a fixed luminance scale',samples:traces
},null,2)+'\n');
console.log('Daylight render complete',traces.length);
