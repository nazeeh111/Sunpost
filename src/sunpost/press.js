/* Pure optical operator and printable film compiler for the offline editor. */
"use strict";
function createPress(d) {
  const W=d.width, H=d.height, M=d.cells, N=W*H, K=d.source.length;
  const utf8=new TextEncoder();
  const crc=new Uint32Array(256);
  for (let i=0;i<256;i++) {
    let r=i;
    for(let j=0;j<8;j++) r=(r>>>1)^((r&1)?0xedb88320:0);
    crc[i]=r>>>0;
  }
  function crc32(bytes){
    let v=-1;
    for (const x of bytes) v=(v>>>8)^crc[(v^x)&255];
    return (v^-1)>>>0;
  }
  function bytes(t){return utf8.encode(t);}
  function concat(parts){
    const result=new Uint8Array(parts.reduce((x,a)=>x+a.length,0));
    let i=0;
    for(const b of parts){result.set(b,i);i+=b.length;}
    return result;
  }
  // Stored ZIP entries need neither codecs nor a network request.
  function archive(entries){
    const body=[],directory=[];
    let offset=0,length=0;
    const names=Object.keys(entries);
    if(names.length>=65535)throw new Error('Too many files for ZIP32.');
    for(const name of names){
      const payload=entries[name];
      if(!/^[A-Za-z0-9_.\/-]+$/.test(name)||name.includes('..')||name[0]==='/')
        throw new Error("Invalid kit path.");
      const path=bytes(name),size=payload.length,checksum=crc32(payload);
      if(offset+size+path.length+30>=0xffffffff)throw new Error("The print kit exceeds ZIP32.");
      const local=new Uint8Array(30),dir=new Uint8Array(46);
      const a=new DataView(local.buffer),b=new DataView(dir.buffer);
      a.setUint32(0,0x04034b50,true);
      a.setUint16(4,20,true);
      a.setUint16(12,33,true); // 1980-01-01
      a.setUint32(14,checksum,true);
      a.setUint32(18,size,true);a.setUint32(22,size,true);
      a.setUint16(26,path.length,true);
      b.setUint32(0,0x02014b50,true);b.setUint16(4,20,true);
      dir.set(local.subarray(4),6);
      b.setUint32(42,offset,true);
      body.push(local,path,payload);directory.push(dir,path);
      offset+=30+path.length+size;
      length+=46+path.length;
    }
    const end=new Uint8Array(22),v=new DataView(end.buffer);
    v.setUint32(0,0x06054b50,true);
    v.setUint16(8,names.length,true);v.setUint16(10,names.length,true);
    v.setUint32(12,length,true);v.setUint32(16,offset,true);
    return concat([...body,...directory,end]);
  }
  function source(rows){
    if(!Array.isArray(rows)||rows.length!==K||
      rows.some(s=>typeof s!=='string'||s.length!==N||/[^01]/.test(s)))
      throw new Error('Use a binary Sunpost draft with the correct image dimensions.');
    return rows.map(s=>Uint8Array.from(s,Number));
  }
  function draft(frames){
    return JSON.stringify({format:'sunpost-art/1',id:d.id,frames:frames.map(a=>a.join(''))})+'\n';
  }
  function parse(text){
    const a=JSON.parse(text);
    if(!a||a.format!=='sunpost-art/1'||a.id!==d.id)throw new Error('This draft belongs to another plate.');
    return source(a.frames);
  }
  function response(frames,row,sky=false){
    const a=new Float64Array(N);
    for(let i=0;i<N;i++){
      const w=sky?d.sky[i]:row;
      let y=w[K];
      for(let k=0;k<K;k++)y+=frames[k][i]*w[k];
      a[i]=y;
    }
    return a;
  }
  function measure(input,a){
    let white=0,black=0,n=0,lo=Infinity,hi=-Infinity;
    for(let i=0;i<N;i++){
      if(input[i]){white+=a[i];n++;}else black+=a[i];
      lo=Math.min(lo,a[i]);hi=Math.max(hi,a[i]);
    }
    return {lo,hi,ratio:n&&n<N&&black>0?white*(N-n)/(n*black):null};
  }
  function tile(frames,i){
    const t=new Uint8Array(M*M);
    for(let k=0;k<t.length;k++){
      const v=d.roles[k];
      t[k]=frames[Math.abs(v)][i]^(v<0);
    }
    return t;
  }
  function rear(frames) {
    const {begin,end,step,x0,y0,width}=d.print;
    const parts=[begin],cols=W*M;
    let active=new Map(),block='';
    const f=x=>x.toFixed(6);
    function close(rect,y){
      const x=x0+rect.a*step,w=(rect.b-rect.a)*step;
      block+='<rect x="'+f(width-x-w)+'" y="'+f(y0+rect.y*step)+'" width="'+f(w)+
        '" height="'+f((y-rect.y)*step)+'"/>\n';
      if(block.length>65535){parts.push(block);block='';}
    }
    for(let py=0;py<H;py++){
      const band=Array.from({length:W},(_,x)=>tile(frames,py*W+x));
      for(let r=0;r<M;r++){
        const y=py*M+r,next=new Map();
        let start=-1;
        for(let x=0;x<=cols;x++){
          const open=x<cols&&band[Math.floor(x/M)][r*M+x%M];
          if(open&&start<0)start=x;
          if(!open&&start>=0){
            const id=start*(cols+1)+x;
            next.set(id,active.get(id)||{a:start,b:x,y});
            active.delete(id);
            start=-1;
          }
        }
        for(const rect of active.values())close(rect,y);
        active=next;
      }
    }
    for(const rect of active.values())close(rect,H*M);
    parts.push(block,end);
    return parts.join('');
  }
  function kit(frames){
    const files={};
    for(const [name,data] of Object.entries(d.print.fixed))
      files[name]=Uint8Array.from(atob(data),s=>s.charCodeAt(0));
    const header=bytes('P5\n'+W+' '+H+'\n255\n');
    for(let i=0;i<K;i++)
      files[i?'frames/'+i+'.pgm':'overcast.pgm']=concat([header,frames[i].map(x=>255*x)]);
    files['job.json']=bytes(JSON.stringify(d.job,null,2)+'\n');
    files['mapping.json']=bytes(JSON.stringify(d.roles)+'\n');
    files['artwork.json']=bytes(draft(frames));
    files['fabrication/rear.svg']=bytes(rear(frames));
    files['README.txt']=bytes([
      'Sunpost Studio / Simulation only',
      '',
      'Read fabrication/BUILD.md before use. Print both SVG files at full scale.',
      'The rear has the required mirror. Keep the diffusing screen fixed.',
      'Never look or point a camera at the Sun through these films.',
      '',
      'The schedule lists the original dated exposures for this geometry.',
      'The image inputs are binary PGM files. A draft can reopen in Studio.',
      'No external verifier has been run on edits made in the browser.',
      'To generate a PDF pair, viewer and reports with sunpost-optics, run',
      '',
      'sunpost compile job.json --allow-low-quality -o parent',
      'sunpost duplex parent overcast.pgm --mapping mapping.json --minimum '+d.minimum+
        ' --diffuse '+d.lighting.sky+' --room '+d.lighting.room+' -o paired',
      'sunpost verify paired',
      '',
      'Compare paired/fabrication/rear.svg with the included rear drawing.',
      'Only the paired output includes the diffuse picture. Rattle is optional.',
      ''
    ].join('\n'));
    return archive(files);
  }
  return {source,parse,draft,measure,response,tile,rear,kit};
}
if(typeof module!=='undefined'&&module.exports)module.exports=createPress;
