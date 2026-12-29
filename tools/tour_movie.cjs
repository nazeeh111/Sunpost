/* Render the westward tour from the distributed optics engine at fixed sites.
 * Each scene uses three independent stationary copies of the same plate.
 * Usage: node tools/tour_movie.cjs Tour.html new-directory
 */
'use strict';
const path=require('node:path'), fs=require('node:fs'), crypto=require('node:crypto');
const {GlobalFonts,createCanvas}=require('@napi-rs/canvas');
const {load}=require('./tour_check.cjs');
const page=process.argv[2], folder=process.argv[3];
const source=path.resolve(__dirname,'../src/sunpost/InterVariable.woff2');
if(!GlobalFonts.registerFromPath(source,'Inter'))throw new Error('Inter font unavailable');
const {app}=load(page);
const width=1264,height=766;
const master=createCanvas(width,height);
const atlas=createCanvas(1200,306);
const shot=createCanvas(384,240);
const g=master.getContext('2d');
const white='#f5f4ee',muted='#a7b2b5',orange='#ffce77';
function text(x,y,content,size=18,weight=480,color=white,align='left',limit=Infinity){
  g.font=(Math.round(weight/100)*100)+' '+size+'px Inter, sans-serif';
  g.textAlign=align;g.fillStyle=color;
  if(g.measureText(content).width>limit)throw new Error("Overflow: "+content);
  g.fillText(content,x,y);
}
function box(x,y,w,h,c){g.fillStyle=c;g.fillRect(x,y,w,h)}
const longitude=x=>Math.abs(x).toFixed(2)+'° '+(x<0?'W':'E');
const places=['130° east of the originals','Original coordinates','95° west of the originals'];
function paint(n,turn,minute){
  const ob=app.observation({turn,track:true,day:0,minute});
  if(ob.levels.some(r=>r.state))throw new Error('Exposure outside model');
  box(0,0,width,height,'#06090b');
  text(32,43,'Sunpost',24,670,white);
  text(154,43,'The westward tour',24,430,muted);
  text(1232,43,app.utc(ob.ms),22,520,white,'right',430);
  text(32,78,'SET 0'+(n+1)+' / 03',15,650,orange);
  text(154,78,places[n],16,490,white);
  text(1232,78,'Three fixed copies per set   /   Identical films',16,480,muted,'right',510);
  app.drawAtlas(atlas,ob,1200,306);g.drawImage(atlas,32,96);
  ob.levels.forEach((frame,i)=>{
    const origin=app.origins[i],s=ob.sites[i];
    const x=32+i*408;
    app.plotFilm(shot,frame);
    text(x,439,'ABC'[i],19,700,app.north[i]);
    text(x+27,439,app.names[i],21,540);
    text(x+384,439,turn===0?origin.name:s.lat.toFixed(2)+'° N   '+longitude(s.lon),16,460,muted,'right',205);
    g.drawImage(shot,x,454);
  });
  box(32,719,1200,3,'#2c3235');box(32,719,Math.round(minute/72*1200),3,orange);
  for(let i=0;i<7;i++)box(31+200*i,717,3,7,minute>=12*i?orange:muted);
  text(32,750,minute+' / 72 min',16,520,white);
  text(1232,750,'Simulated screen light   /   Same exposure   /   Land from Natural Earth',15,460,muted,'right',850);
  return {turn,minute,utc:new Date(ob.ms).toISOString(),stations:ob.sites.map(s=>[s.lat,s.lon]),
    peak_cd:ob.levels.map(o=>o.high),minimum_cd:ob.levels.map(o=>o.low)};
}
fs.mkdirSync(folder,{recursive:false});
const traces=[];
for(const [part,turn] of [130,0,-95].entries()){
  for(let minute=0;minute<=72;minute+=2){
    const frame=paint(part,turn,minute);
    const name='frame-'+String(traces.length).padStart(3,'0')+'.png';
    fs.writeFileSync(path.join(folder,name),master.toBuffer('image/png'));
    traces.push({...frame,file:name,duration_ms:minute===72?670:minute===0?290:100});
  }
  console.log('Finished set',part+1);
}
const record={page_sha256:crypto.createHash('sha256').update(fs.readFileSync(page)).digest('hex'),
 white_cd:app.D.white,canvas:[width,height],samples:traces};
fs.writeFileSync(path.join(folder,'tour.json'),JSON.stringify(record,null,2)+'\n');
