/* Test the pure editor, photometry and ZIP writer without browser APIs. */
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const [file,out]=process.argv.slice(2);
const src=fs.readFileSync(file,'utf8');
const html=src.startsWith('<!');
const d=JSON.parse(html?src.split('<script id="edition" type="application/json">')[1].split('</script>')[0]:src);
const press=fs.readFileSync(path.join(__dirname,'../src/sunpost/press.js'),'utf8');
if(html){
  assert(src.includes(press));
  assert(src.includes(fs.readFileSync(path.join(__dirname,'../src/sunpost/studio.js'),'utf8')));
  assert(!src.includes('%%FONT%%')&&!src.includes('%%DATA%%'));
  for (const match of src.matchAll(/<script>([\s\S]*?)<\/script>/g))new vm.Script(match[1]);
}
const app=require('../src/sunpost/press.js')(d);
fs.mkdirSync(out);
function save(name,data){fs.writeFileSync(path.join(out,name),data,{flag:'wx'});}
const original=app.source(d.source);
assert.deepEqual(app.parse(app.draft(original)),original);
for(const bad of ['{}','null',app.draft(original).replace(d.id,'wrong'),
                    JSON.stringify({format:'sunpost-art/1',id:d.id,frames:['01']})])
  assert.throws(()=>app.parse(bad));
const modified=original.map((row,i)=>row.map((b,k)=>(i*13+Math.floor(k/d.width)*7+k*3)%17<4?1-b:b));
for(const [key,frames] of [['original',original],['edited',modified]]) {
  save(key+'.zip',app.kit(frames));
  const readings=[];
  for(const track of d.tracks){
    for (const [at,step] of track.samples.entries()) {
      if (!step.light)continue;
      if(at%d.segments!==0&&at%d.segments!==Math.floor(d.segments/2))continue;
      readings.push({site:track.name,utc:step.utc,pixels:Array.from(app.response(frames,step.light))});
    }
  }
  const sky=Array.from(app.response(frames,null,true));
  save(key+'.json',JSON.stringify({readings,sky}));
  for(let i=0;i<d.width*d.height;i++){
    const a=app.tile(frames,i).reduce((x,b)=>x+b,0);
    assert.equal(a,d.roles.filter(z=>frames[0][i]?z>=0:z>0).length);
  }
  console.log(key,readings.length,sky.length);
}
