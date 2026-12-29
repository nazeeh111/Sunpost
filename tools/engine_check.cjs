// Numeric unit test of the exact embedded engine. No browser or network.
const fs=require('node:fs'),vm=require('node:vm');
const raw=fs.readFileSync(process.argv[2],'utf8');
const book=JSON.parse(raw.match(/<script id="edition" type="application\/json">([^]*?)<\/script>/)[1]);
const data=book.editions[0].film;
const js=raw.split('<script>')[1].split('</script>')[0];
new vm.Script(js); // Check the combined source for duplicate globals and parse failures.
const engine=raw.split('/* Offline, dependency-free')[1].split('/* Inverse address atlas')[0];
const code='/* Offline, dependency-free'+engine+`
  const controls={dx:0,dy:0,sky:D.light.diffuse_lux,room:D.light.viewer_lux,direct:D.light.direct_lux,cloudy:false,mixed:false};
  JSON.stringify(D.events.map(e=>{
    const ms=Date.parse(e.iso),s=project(e.site,ms,controls);
    const pixels=[0,s.Y.indexOf(s.high),s.Y.indexOf(s.low),Math.floor((W*H-1)/2),W*H-1];
    const mixed=WELL?project(e.site,ms,{...controls,mixed:true}):null;
    const sky=D.cloud?project(e.site,ms,{...controls,sky:D.cloud.diffuse_lux,room:D.cloud.viewer_lux,direct:0,cloudy:true}):null;
    const zoom=pixels.map(i=>{
      const f=detail(s,i,controls);
      return {index:i,L:f.mean+f.room,pipe:f.wellMean+f.room};
    });
    return {az:s.s.az,el:s.s.el,state:s.state,K:[...s.K],Y:[...s.Y],zoom,
          mixed:mixed?[...mixed.Y]:null,cloud:sky?[...sky.Y]:null};
  }))
`;
process.stdout.write(vm.runInNewContext(code,{D:data,atob},{timeout:120000}));
