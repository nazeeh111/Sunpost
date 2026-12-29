// Capture only the exact, manually reviewed user file. Not a general HTML loader.
const fs = require('node:fs'), vm = require('node:vm'), crypto = require('node:crypto');
const raw = fs.readFileSync(process.argv[2]);
const hash = crypto.createHash('sha256').update(raw).digest('hex');
if (hash !== '7630d17c1bc9e28f882840323cc21ac477ded48cdfa81623c976f0f913d18769')
  throw new Error('Unexpected input. Review and pin the original Sunpost.html first.');
const script = raw.toString().match(/<script>([\s\S]*?)<\/script>/)[1];
const canvas = {fillRect(){},beginPath(){},roundRect(){},fill(){}};
const view = {getContext:()=>canvas};
const fields = {view0:view,view1:view,time:{value:-8}};
const document = {getElementById:id=>fields[id]??=( {value:0} )};
const run = script + `
const scenarios = [[0,0,0],[.25,0,0],[0,.5,0],[0,0,1],[0,0,2],[.6,.85,-2],[-.6,-.85,2]];
const tests = scenarios.map(params=>({params,audit:audit(...params),
    frames:[0,1].flatMap(c=>centers.map(t=>Array.from(render(c,t,...params))))}));
const transitions = [0,1].map(c=>[-64,-51,-48,-16,0,3,16,48,61,64].map(t=>Array.from(render(c,t,0,0,0))));
JSON.stringify({front:svg(true),back:svg(false),targets:reels.flat().map(a=>Array.from(a)),
    tests,transitions,ui:document.getElementById('audit').textContent})`;
const output = vm.runInNewContext(run, {document}, {timeout:90000});
process.stdout.write(output);
