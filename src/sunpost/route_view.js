/* From compiled tile spans to a simulated diffuser and actual-size films.
   No requested frame is copied into a simulated exposure. The light
   operator integrates the moving pupil over resolved physical tile states. */
function routeViewer(F,data,engine){
  "use strict";
  const {abs,min,max,cos,sin,sqrt,floor,ceil,PI}=Math;
  const clamp=(x,l,h)=>min(h,max(l,x)),mod=(v,n)=>(v%n+n)%n;
  const seq=F.seq,tile=200,rad=PI/180;
  const check=(ok,why)=>{if(!ok)throw Error(why);};
  const stockLight=d=>data.planner.lights[d.light]||[85000,9000,10,3];
  const stampDay=(r,i,k=0)=>F.add(r.job.tracks[i].date==='annual'?r.job.sample_date:r.job.tracks[i].date,k);
  function layout(r){
    const p=r.profile,d=r.job,n=p.pitch/tile;
    const tags=new Int16Array(n*n).fill(-1),keys=[],lookup=[];
    const [W,H]=d.size;
    r.frames.forEach((frame,k)=>{
      const s=frame.word;
      let id=d.share?keys.indexOf(s):-1;
      if(id<0){id=keys.length;keys.push(s);}
      lookup.push(id);
      for(const [y,a,b] of r.drawings[k].spans){
        check(a>=0&&b<=n&&a<b&&y>=0&&y<n,'A printed tile would be clipped.');
        for(let x=a;x<b;x++){
          const old=tags[y*n+x];check(old<0||old===id,'Two movies need the same tile.');
          tags[y*n+x]=id;
        }
      }
    });
    const area=keys.map(()=>0);
    tags.forEach(i=>{if(i>=0)area[i]+=1/(n*n);});
    return {W,H,n,tags,keys,lookup,area,p,r};
  }

  function sky(model){
    // Integrate the inverse direction map over each translated copy of
    // every clear tile, averaging a small Gauss rule across the aperture.
    if(model.lightMap)return model.lightMap;
    const {p,n,tags,keys}=model,total=keys.map(()=>0);
    const h=tile/p.z,scale=h*h/PI;
    const samples=[-1/sqrt(3),1/sqrt(3)];
    let skyT=0;
    const lo=-p.pad*n,hi=(p.pad+1)*n;
    for(let i=0;i<96;i++){
      const mu=(i+.5)/96;
      for(const [,index,wt] of data.bands)skyT+=wt*2*mu*F.transmit(mu,index)/96;
    }
    for(let y=lo;y<hi;y++)for(let x=lo;x<hi;x++){
      const label=tags[mod(y,n)*n+mod(x,n)];
      if(label<0)continue;
      const u=(x+.5-n/2)*h+p.origin[0]/p.z,v=(y+.5-n/2)*h+(p.origin[1]-p.phase)/p.z;
      for(const a of samples)for(const b of samples){
        const m=(u-a*p.half/p.z)**2+(v-b*p.hy/p.z)**2;
        for(const [,index,wt] of data.bands){
          const mu2=1-index*index*m/(1+m);
          if(mu2>0)total[label]+=wt*.25*scale*F.transmit(sqrt(mu2),index)*index*index/(1+m)**2;
        }
      }
    }
    return model.lightMap={skyT,total};
  }

  function direct(model,site,ms){
    const {p,n,tags,keys,r}=model;
    const s=F.sun(F.validateSite(site),ms),hit=keys.map(()=>0);
    if(s.el<=s.radius)return {s,hit,flux:0,spot:null,passed:0,partial:false};
    const U=[s.q[0]*s.mu,s.q[1]*s.mu,s.mu];
    const ux=U[0],uy=U[1],uz=U[2],l=Math.hypot(ux,uz);
    const a=[-uz/l,0,ux/l],b=[uy*a[2],uz*a[0]-ux*a[2],-uy*a[0]];
    let flux=0,passed=0,mx=0,my=0,partial=false;
    const stop=r.stop;
    for(const t of [-1/sqrt(3),1/sqrt(3)]){
      const alpha=1-(1-t)*sin(.5*s.radius*rad)**2,beta=sqrt(1-alpha**2);
      for(let k=0;k<8;k++){
        const q=(k+.5)*PI/4;
        const [u,v,w]=U.map((c,i)=>alpha*c+beta*(cos(q)*a[i]+sin(q)*b[i]));
        for(const [,index,wt] of data.bands){
          const scale=p.z/sqrt(index*index-1+w*w),x=scale*u-p.origin[0],y=scale*v+p.phase-p.origin[1];
          const gain=wt*w*F.transmit(w,index)/16;
          flux+=gain;mx+=gain*x;my+=gain*y;
          let left=x-p.half,right=x+p.half;
          if(stop){
            const width=p.pitch/2-150;
            left=max(left,x+stop.depth*u/w-width);right=min(right,x+stop.depth*u/w+width);
            if(left>=right)continue;
            const end=9700+p.pad*p.pitch,offset=abs(y-p.phase+stop.depth*v/w);
            if(offset>=end+model.H*p.pitch)continue;
            if(offset>end)partial=true;
          }
          const top=y-p.hy,bottom=y+p.hy;
          passed+=gain*(right-left)/(2*p.half);
          for(let j=floor(top/tile);j<ceil(bottom/tile);j++){
            const height=min(bottom,(j+1)*tile)-max(top,j*tile);
            for(let i=floor(left/tile);i<ceil(right/tile);i++){
              const id=tags[mod(j+n/2,n)*n+mod(i+n/2,n)];
              if(id<0)continue;
              const width=min(right,(i+1)*tile)-max(left,i*tile);
              hit[id]+=gain*width*height/(4*p.half*p.hy);
            }
          }
        }
      }
    }
    return {s,hit:hit.map(v=>v/flux),flux,spot:[mx/flux,my/flux],passed:passed/flux,partial};
  }
  function expose(model,site,ms,light=stockLight(model.r.job)){
    const {p,keys,area,lookup}=model;
    const beam=direct(model,site,ms),{skyT,total}=sky(model);
    const [D,S,V,goal]=light;
    const f=4*p.half*p.hy/(p.pitch**2),b=10**-4.2,c=.88-b;
    const A=D*beam.flux,B=S*skyT;
    const base=(.48*b*(b+c*f)*(A+B)+.30*V)/PI;
    const gains=keys.map((_,i)=>.48/PI*(b*c*area[i]*(A+B)+f*c*c*(A*beam.hit[i]+S*total[i])));
    const levels=seq(model.W*model.H,j=>base+keys.reduce((v,k,i)=>v+(k[j]==='1'?gains[i]:0),0));
    const peak=max(...beam.hit),id=beam.hit.indexOf(peak),label=keys[id];
    let white=Infinity,black=-Infinity;
    levels.forEach((value,i)=>{if(label[i]==='1')white=min(white,value);else black=max(black,value);});
    const ratio=black>0&&Number.isFinite(white)?white/black:null;
    const slots=lookup.flatMap((idx,i)=>idx===id?[i]:[]);
    const legible=peak>=.9-1e-10&&ratio!==null&&ratio>=goal&&!beam.partial;
    return {...beam,levels,base,gains,peak,id,slots,ratio,legible};
  }
  function scan(model,i,day,step=2){
    const {r}=model,station=r.job.tracks[i],mid=F.noon(station,day),groups=[];
    for(let m=-(floor(719/step)*step);m<=719;m+=step){
      const ms=F.utc(station,mid,m);
      const t=F.sun(F.validateSite(station),ms);
      if(t.el<=t.radius)continue;
      const power=direct(model,station,ms);
      if(power.partial||max(...power.hit)<.9-1e-10)continue;
      const image=expose(model,station,ms);
      if(!image.legible)continue;
      const last=groups.at(-1);
      if(last&&last.id===image.id&&last.end+step===m)last.end=m;
      else groups.push({id:image.id,slots:image.slots,own:image.slots.some(k=>r.frames[k].track===i),start:m,end:m});
    }
    return groups;
  }

  function rectangles(rows){
    const result=[];
    let last=null;
    for(const [y,a,b] of rows){
      if(last&&y===last[3]&&a===last[0]&&b===last[2])last[3]++;
      else{last=[a,y,b,y+1];result.push(last);}
    }
    return result;
  }
  function marks(w,h){
    const list=[];
    for(const [x,y] of [[4500000,4500000],[w-4500000,4500000],[4500000,h-4500000],[w-4500000,h-4500000]]){
      list.push([x,y,125000,1725000],[x,y,1725000,125000]);
    }
    for(const s of [11,13])list.push([w-s*1000000,h-4500000,400000,650000]);
    return list;
  }
  function film(model,front){
    const {r,n,tags,W,H,p,keys}=model;
    const [w,h]=r.dimensions.map(t=>t*1000);
    const margin=10000000,u=p.pitch*1000;
    const xml=['<svg xmlns="http://www.w3.org/2000/svg" width="'+(w/1e6).toFixed(6)+'mm" height="'+
      (h/1e6).toFixed(6)+'mm" viewBox="0 0 '+w+' '+h+'">','<rect width="'+w+'" height="'+h+'" fill="#000"/>'];
    function box(a,b,c,d){
      xml.push('<polygon fill="#fff" points="'+a+','+b+' '+c+','+b+' '+c+','+d+' '+a+','+d+'"/>');
    }
    if(front){
      for(let j=0;j<H+2*p.pad;j++)for(let i=0;i<W+2*p.pad;i++){
        const x=w-margin-(i+.5)*u,y=margin+(j+.5)*u+p.phase*1000;
        box(x-p.half*1000,y-p.hy*1000,x+p.half*1000,y+p.hy*1000);
      }
    }else{
      const memo=new Map();
      for(let k=0;k<W*H;k++){
        const code=keys.map(row=>row[k]).join('');
        if(!memo.has(code)){
          const rows=[];
          for(let j=0;j<n;j++){
            let start=-1;
            for(let i=0;i<=n;i++){
              const open=i<n&&code[tags[j*n+i]]==='1';
              if(open&&start<0)start=i;
              if(!open&&start>=0){rows.push([j,start,i]);start=-1;}
            }
          }
          memo.set(code,rectangles(rows));
        }
        const ox=margin+(k%W+p.pad)*u+p.origin[0]*1000,oy=margin+(floor(k/W)+p.pad)*u+p.origin[1]*1000;
        for(const [a,b,c,d] of memo.get(code))box(ox+a*200000,oy+b*200000,ox+c*200000,oy+d*200000);
      }
    }
    for(const [x,y,a,b] of marks(w,h)){
      if(front)box(w-x+a,y-b,w-x-a,y+b);
      else box(x-a,y-b,x+a,y+b);
    }
    return xml.join('\n')+'\n</svg>\n';
  }
  function walls(r){
    if(!r.stop)return {};
    const h=r.stop.depth,p=r.profile,[width,height]=r.dimensions;
    function svg(w,h,body){
      return '<svg xmlns="http://www.w3.org/2000/svg" width="'+(w/1000).toFixed(3)+'mm" height="'+
        (h/1000).toFixed(3)+'mm" viewBox="0 0 '+w+' '+h+'">\n'+body+'\n</svg>\n';
    }
    const rect=w=>svg(w,h,'<rect width="'+w+'" height="'+h+'" fill="#000"/>');
    const parts=seq(r.job.size[0]+2*p.pad+1,i=>'<rect x="'+(9850+i*p.pitch)+'" y="300" width="300" height="'+(height-600)+'"/>');
    for(const y of [0,height-300])parts.push('<rect y="'+y+'" width="'+width+'" height="300"/>');
    return {'rib.svg':rect(height-600),'cap.svg':rect(width),'wall-guide.svg':svg(width,height,parts.join('\n'))};
  }
  function table(r,transfer=null){
    const rows=[];
    const label=t=>new Date(Math.round(t)).toISOString();
    for(let i=0;i<r.job.tracks.length;i++){
      const s=transfer?{...transfer.site,clock:'solar'}:r.job.tracks[i];
      const annual=s.date==='annual',radius=annual?0:r.days,h=transfer?transfer.hold:r.job.hold;
      const days=transfer?transfer.hits[i]:seq(!annual&&r.job.run_days||2*radius+1,k=>stampDay(r,i,k-radius));
      for(const day of days){
        const solar=s.clock==='solar',transit=solar?F.noon(s,day):null;
        const at=t=>solar?F.utc(s,transit,t-720):F.wall(s,day,t-720);
        r.frames.forEach((frame,j)=>{
          if(frame.track!==i)return;
          const time=transfer?transfer.times[j]:r.drawings[j].time,center=at(time);
          let begin=ceil(at(time-h)/1000)*1000,end=floor(at(time+h)/1000)*1000;
          if(solar){
            if(F.angle(s,begin)<time-h-720)begin+=1000;
            if(F.angle(s,end)>time+h-720)end-=1000;
          }
          check(begin<center&&end>center,'Invalid appointment after rounding.');
          const local=t=>{const p=F.parts(t,s.zone);return p.date+'T'+p.time;};
          const target=transfer?time:frame.target;
          rows.push([i+1,frame.index+1,day,annual?'sample':'dated',s.clock,F.clock(target),
            F.clock(time),time-target,label(begin),label(center),label(end),s.zone,local(begin),local(center),local(end)]);
        });
      }
    }
    const stamp=t=>t.replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
    const header='track,frame,date,scope,clock,requested,scheduled,shift_minutes,start_utc,center_utc,end_utc,zone,start_local,center_local,end_local';
    const csv=[header,...rows.map(row=>row.join(','))].join('\r\n')+'\r\n';
    const ics=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Sunpost//Route//EN','CALSCALE:GREGORIAN'];
    for(const a of rows){
      const key=stamp(a[8])+'-'+a[0]+'-'+a[1];
      ics.push('BEGIN:VEVENT','UID:'+key+'@sunpost.invalid','DTSTAMP:20261201T000000Z',
        'DTSTART:'+stamp(a[8]),'DTEND:'+stamp(a[10]),'SUMMARY:Sunpost track '+a[0]+' / Frame '+a[1],
        'TRANSP:TRANSPARENT','END:VEVENT');
    }
    return {csv,ics:ics.concat('END:VCALENDAR','').join('\r\n'),rows};
  }
  function wraps(r){
    const h=r.profile.z+10000;
    const panel=v=>{
      const w=v+10000;
      return '<svg xmlns="http://www.w3.org/2000/svg" width="'+(w/1000).toFixed(3)+'mm" height="'+
        (h/1000).toFixed(3)+'mm" viewBox="0 0 '+w+' '+h+'">\n<rect width="'+w+'" height="'+h+'" fill="#000"/>\n</svg>\n';
    };
    return {'wrap-north-south.svg':panel(r.dimensions[0]),'wrap-east-west.svg':panel(r.dimensions[1])};
  }
  function files(model){
    const {r,p}=model,t=table(r),st=r.stop;
    const budget=data.planner.lights[r.job.light];
    const info=[
      'SUNPOST   /   SOLAR FILM KIT','',
      'Simulation only. Run the independent Python checks before ordering films.',
      'sunpost plan Sunpost-film-kit.zip -o checked','The CLI compares every SVG and regenerates the calendar and instructions.','',
      'Print entrance.svg and code.svg at 100% on parallel outside faces.',
      'The entrance view is from above. The code view is from below. Black is opaque.',
      'The entrance has already been mirrored. Line up marks through the plate.',
      'Cover the crosshairs. Point the double marked edge north. Keep both faces level.',
      'Watch a contact diffuser underneath in shade. Never look through the films at the Sun.',
      'Size '+r.dimensions.map(x=>(x/1000).toFixed(2)).join(' x ')+' mm. Sheet '+(p.z/1000)+' mm thick, tolerance ±0.08 mm.',
      'Check index 1.480–1.505 across 430–700 nm, optical density 4.2 or higher and clear transmission 0.88.',
      'Diffuser transmission 0.48, reflection 0.30. Match the index. No air gap.',
      'Registration error up to 45 µm per axis. Edge budget 12 µm on each film. Uniform aperture sizes.',
      'Keep total angular error within 0.72° including the Sun itself.',
      'Seal all four slab edges with continuous matte opaque film. Cut two of each wrap template.',
      'Center the 5 mm returns, overlap all corners and block side entry. Keep every opening clear.',
      'Cover the entire entrance. Illuminate each side separately. Reject any measurable increase at the diffuser beyond dark uncertainty.',
      'Require uniform radiance across the entire surface for each direction and wavelength, including diffuse light.',
      'Use a Lambertian screen. The model excludes reflections, scatter and side entry.',
      budget?'Minimum '+budget[0]+' direct normal lux. Maximum '+budget[1]+' diffuse horizontal lux and '+budget[2]+' viewer lux. Target ratio at least '+budget[3]+':1.':
        'Optics only. No contrast or ambient-light guarantee.',
      'Keep all '+p.pad+' extra rows and columns on each side of the opening array.',
      'Active screen offset from center in µm (east, north) = '+p.origin.join(', ')+'. Preserve this shift.',
      'The schedule contains a single reference date for each annual track.',
      'Other locations and times can also produce these images.',
      'The CSV lists tracks in the same order as request.json. Calendar entries use UTC.',
      'A browser export does not execute the Rattle checker.'
    ];
    if(st)info.push('','SOLAR STOP','Cut '+(model.W+2*p.pad+1)+' ribs and two caps from 0.30 mm opaque matte stock.',
      'Stand the ribs on wall-guide.svg facing north to south. Close both ends. Seal every seam.',
      'Match a vertical height of '+(st.depth/1000).toFixed(2)+' ±0.10 mm. Keep faces inside ±0.40 mm of each nominal wall plane.',
      'The stop is a geometric design. Wall diffraction, scatter and reflections require measurements.');
    return {'request.json':JSON.stringify(r.job,null,2)+'\n','entrance.svg':film(model,true),'code.svg':film(model,false),
       ...wraps(r),...walls(r),'schedule.csv':t.csv,'screenings.ics':t.ics,'BUILD.txt':info.join('\n')+'\n',
       'solution.json':JSON.stringify({format:'sunpost-offline/1',profile:p.priority,days:r.days,
         moves:r.drawings.map(o=>o.shift),scope:'simulated',executed_rattle:false},null,2)+'\n'};
  }
  const kit=model=>F.archive(Object.fromEntries(Object.entries(files(model)).map(([k,v])=>[k,F.bytes(v)])));
  return {layout,expose,film,walls,table,files,kit,scan,stockLight,stampDay,sky,direct};
}
