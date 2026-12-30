/* Cross-check the actual offline compiler and a Python-generated layout.
   Use a trusted Fieldbook with Node 20+. No filesystem reads by the JS page. */
"use strict";
const fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const assert=require("node:assert/strict");
const [filename,output]=process.argv.slice(2);
const page=fs.readFileSync(filename,"utf8");
const data=JSON.parse(page.match(/<script type="application\/json" id="job-data">([\s\S]*?)<\/script>/)[1]);
const source=page.match(/<script>([\s\S]*?)<\/script>/)[1];
const scope=vm.createContext({TextEncoder});
vm.runInContext(source,scope);
const F=scope.fieldModel(data),P=scope.routeModel(F,data.planner),V=scope.routeViewer(F,data,P);
const root=path.resolve(__dirname,"..");
const asJSON=x=>JSON.parse(JSON.stringify(x));
const tests=[];
for(const [name,request] of Object.entries(data.planner.presets)){
  const folder=path.join(root,"routes",name);
  const read=k=>fs.readFileSync(path.join(folder,k),"utf8");
  const layout=JSON.parse(read("layout.json"));
  const data=JSON.parse(read("report.json"));
  assert.deepEqual(request,JSON.parse(read("request.json")));
  const r=P.compile(request);
  const model=V.layout(r);
  assert.equal(r.ok,true);
  assert.equal(r.profile.priority,layout.profile);
  assert.equal(r.days,layout.season);
  assert.deepEqual(asJSON(r.profile.origin),layout.readout_offset_um);
  assert.equal(r.cost[0],data.solution.max_move_min);
  assert.equal(r.cost[1],data.solution.sum_move_min);
  if(r.stop)assert.equal(r.stop.depth,data.stop.height_um);
  let spans=0;
  for(const [j,entry] of layout.appointments.entries()){
    const o=r.drawings[j];
    for(const key of ["spans","boxes","shift"])assert.deepEqual(asJSON(o[key]),entry[key]);
    assert.equal(o.mu,entry.min_cos_ppm);
    spans+=o.spans.length;
    const frame=r.frames[j];
    const beam=V.expose(model,request.tracks[frame.track],o.stamp);
    assert(beam.legible&&beam.slots.includes(j)&&beam.peak>.999999);
    const mask=beam.levels.map(v=>Number(v>(Math.min(...beam.levels)+Math.max(...beam.levels))/2));
    assert.equal(mask.join(''),frame.word);
  }
  const files=V.files(model);
  const art=Object.keys(files).filter(n=>n.endsWith(".svg"));
  for(const k of art){
    const other=read(k);
    assert(files[k]===other,name+" "+k+" differs");
  }
  const rows=V.table(r).rows;
  const compare=read("schedule.csv").trim().split(/\r?\n/).slice(1).map(line=>line.split(","));
  assert.equal(rows.length,compare.length);
  let largest=0;
  rows.forEach((row,i)=>{
    for(const k of [0,1,2,4,5,6,7])assert.equal(String(row[k]),compare[i][k]);
    for(const k of [8,9,10]){
      const error=Math.abs(Date.parse(row[k])-Date.parse(compare[i][k+1]));
      assert(error<=1000,"clock disagreement");
      largest=Math.max(largest,error);
    }
  });
  const record={name,art:art.length,spans,profile:r.profile.priority,appointments:rows.length,
    clock_difference_ms:largest,frames:r.frames.length};
  tests.push(record);console.log(record);
}
const base=structuredClone(data.planner.presets.voyage);
const t=base.tracks[0];t.frames=t.frames.slice(0,1);
t.lat=89.5;t.lon=0;t.zone="UTC";t.times=["05:50"];t.date="2027-06-21";t.move=15;
base.tracks=[t];base.hold=2;base.light="optics";
const polar=P.compile(base);
assert(polar.ok&&polar.cost[0]===0&&polar.drawings[0].mu>380000);
Object.assign(t,{lat:-13.83,lon:-171.75,zone:"Pacific/Apia",times:["12:00"],date:"2011-12-28",move:0});
base.extend=4;
const apia=P.compile(base);
assert(apia.ok&&apia.days===1&&apia.calendarLimits[0].includes("2011-12-30"));
const lookup=P.findDates(apia,t,2011);
assert.deepEqual(asJSON(lookup.unavailable),["2011-12-30"]);
assert(lookup.hits[0].includes("2011-12-28"));
const annual=P.compile(data.planner.presets.daylight);
const year=P.bestSeason(data.planner.presets.daylight,2027);
assert.equal(year.start,"2027-06-06");assert.equal(year.end,"2027-07-06");
assert.equal(year.length,31);assert.equal(V.table(year.design).rows.length,186);
const shorter=structuredClone(year.design.job);shorter.run_days=2;
assert.equal(V.table(P.compile(shorter)).rows.length,12);
const evidence=JSON.parse(fs.readFileSync(path.join(root,"routes/checks/transfer.json"),"utf8"));
for(const city of evidence.sites){
  const station={lat:city.site.latitude,lon:city.site.longitude,zone:city.site.zone};
  const result=P.findDates(annual,station,city.year);
  for(const [track,l] of result.hits.entries()){
    const ref=city.tracks[track];
    assert.equal(l.length,ref.dates);
    for(const d of l)assert(ref.windows.some(w=>w.start<=d&&w.end>=d));
  }
}
const report={method:"Node VM, standalone Fieldbook models",examples:tests,
              polar_0550:true,apia_skipped_date:true,compared_stations:evidence.sites.length,year_window:year.length};
fs.writeFileSync(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
console.log("Portable models agree with compiled files.");
