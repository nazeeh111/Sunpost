/* Test only trusted local outputs of tour_page.py. No browser or network.
 * Optional preview images use the page's own map and light drawing functions
 * with @napi-rs/canvas. Full layout and native file dialogs are not exercised.
 */
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
function extract(file) {
  const text=fs.readFileSync(file,'utf8');
  const data=text.match(/<script id="edition" type="application\/json">([^]*?)<\/script>/)[1];
  const code=text.match(/<script>([^]*?)<\/script>/)[1];
  const ids=[...text.matchAll(/\bid="([^"]+)"/g)].map(k=>k[1]);
  assert.equal(new Set(ids).size,ids.length);
  assert(!text.includes('%%')&&!text.match(/<(?:script|img|link)[^>]+(?:src|href)\s*=/i));
  return {data,code,ids};
}
function load(file){
  const {data,code,ids}=extract(file);
  const browser={frames:new Map(),id:0,events:{},clicks:0,blob:null};
  const canvas=new Proxy({},{get:(o,k)=>k in o?o[k]:(()=>{})});
  const item=key=>({key,textContent:'',value:0,attrs:{},getContext(){return canvas},
    setAttribute(k,v){this.attrs[k]=v},getBoundingClientRect(){return {width:1120,height:280,left:0,top:0}},
    setPointerCapture(x){this.held=x},hasPointerCapture(x){return this.held===x},
    click(){browser.clicks++;if(this.onclick)this.onclick()}});
  browser.elements=Object.fromEntries(ids.map(k=>[k,item(k)]));
  browser.elements.edition.textContent=data;
  const listen=(key,fn)=>browser.events[key]=fn;
  const sandbox={atob,Blob,URL:{createObjectURL(b){browser.blob=b;return 'blob:test'},revokeObjectURL(){}},
     document:{getElementById:id=>browser.elements[id],createElement:item,addEventListener:listen},
     window:{addEventListener:listen},requestAnimationFrame:fn=>{browser.frames.set(++browser.id,fn);return browser.id},
     cancelAnimationFrame:id=>browser.frames.delete(id),setTimeout(){}};
  browser.flush=(t=500)=>{
    const f=[...browser.frames.values()];browser.frames.clear();for(const fn of f)fn(t);
  };
  // Native math calls inside a VM context can be slow. Run the unmodified
  // page script in a closure with in-memory input, output and animation controls.
  new vm.Script(code);
  const exec=new Function(...Object.keys(sandbox),code+'\nreturn {observation,table,drawAtlas,plotFilm,mapGeometry,celestial,utc,names,north,origins,D};');
  return {browser,app:exec(...Object.values(sandbox))};
}
async function check(file,preview){
  const {app,browser}=load(file),e=browser.elements;
  const ok=[];
  assert(e.clock.textContent.includes('13:01:00'));ok.push('startup');
  e.slide.oninput({target:{value:'120'}}); browser.flush();assert(e.geo1.textContent.includes('110.86'));ok.push('longitude slider');
  e.fixed.click();browser.flush();assert(e.clock.textContent.includes('13:01:00'));ok.push('fixed UTC');
  e.day.onchange({target:{value:'182'}});browser.flush();assert(e.clock.textContent.includes('Dec'));ok.push('season');
  e.reset.click();browser.flush();assert.equal(e.slide.value,0);ok.push('reset');
  e.delta.onchange({target:{valueAsNumber:149.1393}});browser.flush();
  assert(e.geo1.textContent.includes('140.00°E'));assert(e.clock.textContent.includes('03:04:21'));ok.push('typed coordinate');
  const ctrl={clientX:560,clientY:app.mapGeometry(1120,280).Y(38.7223),pointerId:3};
  e.map.onpointerdown(ctrl);browser.flush();assert(e.geo1.textContent.includes('0.00°'));
  e.map.onpointermove({...ctrl,clientX:665});browser.flush();e.map.onpointerup();
  const prev=e.slide.value;e.map.onkeydown({key:'ArrowRight',shiftKey:true,preventDefault(){}});browser.flush();
  assert(Math.abs(e.slide.value-prev-10)<.0001);ok.push('map drag','keyboard');
  e.phase.oninput({target:{value:'12.5'}});browser.flush();assert(e.minute.textContent.startsWith('12.50'));ok.push('fractional minute');
  e.play.click();browser.flush(900);browser.flush(1010);assert(e.phase.value>12.5);e.play.click();ok.push('playback');
  e.reset.click();browser.flush();e.save.click();
  const csv=await browser.blob.text();assert.equal(csv.trim().split('\n').length,22);
  assert(csv.includes('2027-06-21T13:01:00.000Z'));ok.push('CSV');
  const samples=[];
  for(const [turn,day,track,minute] of [[0,0,true,36],[149.1393,0,true,12],[105,0,false,36],
        [-179.998,0,true,72],[180,0,true,0],[-180,0,true,48],[-80,7,true,16.5],[40,182,true,31],
        [12.81,0,false,55],[10,-30,true,36],[-110,-1,true,6.25],[50,1,true,72]]){
    const config={turn,day,track,minute},o=app.observation(config);
    samples.push({config,ms:o.ms,sites:o.sites,shift:o.shift,
      rows:o.levels.map(x=>({state:x.state,Y:x.state?[]:[...x.Y],az:x.s.az,el:x.s.el}))});
  }
  if(preview){
    const {createCanvas,GlobalFonts}=require('@napi-rs/canvas');
    GlobalFonts.registerFromPath(path.resolve(__dirname,'..','src','sunpost','InterVariable.woff2'),'Inter');
    fs.mkdirSync(preview,{recursive:false});
    for(const [w,h,i] of [[1176,294,0],[375,167,1],[1176,294,2]]){
      const canvas=createCanvas(w,h);
      app.drawAtlas(canvas,app.observation(samples[i].config),w,h);
      fs.writeFileSync(path.join(preview,'map-'+i+'.png'),canvas.toBuffer('image/png'));
    }
    const composite=createCanvas(3*576+20,360);
    const context=composite.getContext('2d');
    for(let i=0;i<3;i++){
      const panel=createCanvas(576,360);
      app.plotFilm(panel,app.observation(samples[0].config).levels[i]);
      context.drawImage(panel,i*586,0);
    }
    fs.writeFileSync(path.join(preview,'display.png'),composite.toBuffer('image/png'));
  }
  return {scope:'Numeric engine and mocked events, no browser',checks:ok,samples,csv};
}
module.exports={load};
if(require.main===module){
  check(process.argv[2],process.argv[3]).then(r=>process.stdout.write(JSON.stringify(r))).catch(e=>{console.error(e);process.exitCode=1});
}
