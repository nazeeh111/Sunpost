/* Pure offline compiler. Angles are twentieths of a degree.
   Geometry uses exact integer products below 2^53. Sine endpoints
   and optical budgets come from the rational Python implementation. */
function routeModel(F, library) {
  "use strict";
  const {min,max,abs,floor,ceil,sqrt}=Math, Q=1000000, R=12567, tile=200;
  const {trigonometry:T,stocks,lights}=library;
  const check=(ok,s)=>{if(!ok)throw Error(s);};
  const sequence=(n,f)=>Array.from({length:n},(_,i)=>f(i));
  const integer=(n,a,b,k)=>{check(Number.isInteger(n)&&n>=a&&n<=b,'Check '+k+' ('+a+' to '+b+').');return n;};
  const number=(n,a,b,k)=>{check(Number.isFinite(n)&&n>=a&&n<=b,'Check '+k+'.');return n;};
  function minutes(t) {
    check(typeof t==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(t),'Use a 24-hour time such as 11:35.');
    return +t.slice(0,2)*60+(+t.slice(3));
  }
  function valid(d) {
    check(d&&Array.isArray(d.tracks)&&d.tracks.length>0,'Add a location to start.');
    check(typeof d.title==='string'&&d.title.trim()&&d.title.length<=80&&!/[\x00-\x1f]/.test(d.title),'Enter a short title.');
    check(['isolated','periodic'].includes(d.family),'Choose an aperture family.');
    check(typeof d.share==='boolean'&&typeof d.fins==='boolean','Check the sharing and wall switches.');
    check(Object.hasOwn(lights,d.light)&&typeof d.light==='string','Choose a standard lighting preset. Custom lux budgets use the Python compiler.');
    check(Array.isArray(d.stock_mm)&&d.stock_mm.length&&d.stock_mm.every(z=>Number.isInteger(z)&&stocks.some(p=>(!!p.pad===(d.family==='periodic'))&&p.z===z*1000)),'Check the available stock.');
    check(new Set(d.stock_mm).size===d.stock_mm.length,'Remove duplicate thicknesses.');
    check(d.size.length===2&&d.max_mm.length===2,'Enter two print dimensions.');
    for(const s of d.size)integer(s,1,128,'movie resolution');
    for(const s of d.max_mm)integer(s,32,2500,'sheet size');
    integer(d.hold,1,10,'half window in minutes');integer(d.step,1,120,'time step');
    integer(d.move,0,360,'shift limit');integer(d.season,0,183,'season radius');integer(d.extend,d.season,183,'longest season');
    if(d.run_days!==undefined){integer(d.run_days,1,366,'fixed run in days');check(!d.extend,'Choose a fixed date run or symmetric season.');}
    F.dayUTC(d.sample_date);
    if(d.guard){
      check(Array.isArray(d.guard)&&d.guard.length===2,'Set a start and end for the protected interval.');
      const [l,r]=d.guard.map(minutes);
      check(l>=360&&l<r&&r<=1080,'Protect an interval within 06:00 to 18:00 solar time.');
    }
    if(d.fins)check(d.guard&&minutes(d.guard[0])+minutes(d.guard[1])===1440&&minutes(d.guard[0])>=540&&minutes(d.guard[0])<=710,
      'Set an interval centered on solar noon, from ±10 to ±180 minutes, for the fins.');
    let count=0,cost=0,dated=false;
    for(const t of d.tracks){
      check(typeof t.name==='string'&&t.name.trim()&&t.name.length<=80&&!/[\x00-\x1f]/.test(t.name),'Give each screening a short name.');
      check(typeof t.zone==='string'&&t.zone,'Select a time zone.');
      F.validateSite(t);
      number(t.radius,0,5,'latitude range');
      check(abs(t.lat)+t.radius<=(d.fins?45:90),d.fins?'The all-day stop needs locations within 45° of the equator.':'Latitude range crosses a pole.');
      if(t.date!=='annual'){F.dayUTC(t.date);dated=true;}
      check(t.clock==='solar'||(t.clock==='local'&&!d.guard&&!d.extend&&!d.run_days&&t.date!=='annual'),
        'Annual programs, protected hours and season search require solar time.');
      check(typeof t.rigid==='boolean','Check the cadence setting.');
      integer(t.move,0,360,'shift limit');
      check(floor(t.move/d.step)<=60,'Use at most 60 time steps on either side.');
      check(Array.isArray(t.times)&&Array.isArray(t.frames)&&t.times.length>0&&t.times.length===t.frames.length,'Supply one time per image.');
      let last=-1;
      for(let i=0;i<t.frames.length;i++){
        const time=minutes(t.times[i]);
        check(time>last,'Choose increasing times within one day.');last=time;
        const s=t.frames[i];
        check(typeof s==='string'&&s.length===d.size[0]*d.size[1]&&!/[^01]/.test(s),'Use flat binary frames matching the movie size.');
      }
      count+=t.frames.length;
      cost+=t.frames.length*(2*floor(t.move/d.step)+1)*max(1,ceil(2*t.radius+.1))*(t.date==='annual'?47:1)*ceil(d.hold/2);
    }
    check(!(d.extend||d.run_days)||dated,'Set a date to search for a longer season.');
    check(count<=64&&count*d.size[0]*d.size[1]<=150000,'Choose up to 64 frames and 150,000 pixels in total.');
    check(cost<=800000,'Increase the time step or reduce the range.');
    return d;
  }

  function sine(v){
    v=mod(v+1800,7200)-1800;if(v>1800)v=3600-v;
    return v<0?[-T[-v][1],-T[-v][0]]:T[v];
  }
  function trig(lo,hi){
    const bounds=(a,b)=>[a+mod(-1800-a,7200)<=b?-Q:min(sine(a)[0],sine(b)[0]),
      a+mod(1800-a,7200)<=b?Q:max(sine(a)[1],sine(b)[1])];
    return [bounds(lo,hi),bounds(lo+1800,hi+1800)];
  }
  function bins(pair,aligned=false){
    let [a,b]=pair;
    const result=[];
    do {
      const c=min(b,aligned?(floor(a/20)+1)*20:a+20);
      result.push(trig(a,c));a=c;
    } while(a<b);
    return result;
  }
  function mul([a,b],[c,d]){
    return [floor(min(a*c,a*d,b*c,b*d)/Q),ceil(max(a*c,a*d,b*c,b*d)/Q)];
  }
  function root(x){
    let k=floor(sqrt(x));
    if(k*k>x)k--;
    if((k+1)**2<=x)k++;
    return k;
  }
  function project(a,b,k,l){
    return [floor(a*Q/(a<0?k:l)),ceil(b*Q/(b<0?l:k))];
  }
  function enclose(lat,dec,H,align){
    let mu=Q;
    const boxes=[],hours=bins(H),seasons=bins(dec,align);
    for(const [sp,cp] of bins(lat))for(const [sd,cd] of seasons)for(const [sh,ch] of hours){
      const x=mul(cd,sh),m=mul(cd,ch),a=mul(cp,m),b=mul(sp,sd);
      const low=a[0]+b[0]-R,high=min(Q,a[1]+b[1]+R);
      if(low<342021)return {mu:low,boxes:[]};
      mu=min(mu,low);
      const u=mul(sp,m),v=mul(cp,sd);
      const k=root(1480000**2-Q**2+low**2),l=root(1505000**2-Q**2+high**2)+1;
      boxes.push([...project(x[0]-R,x[1]+R,k,l),...project(u[0]-v[1]-R,u[1]-v[0]+R,k,l)]);
    }
    return {mu,boxes};
  }
  const maskBits=(a,b)=>((1n<<BigInt(b-a))-1n)<<BigInt(a);
  const mod=(a,b)=>(a%b+b)%b;
  const start=(v,z,r)=>floor(v*(v<0?z+80:z-80)/Q)-r-79;
  const stop=(v,z,r)=>ceil(v*(v<0?z-80:z+80)/Q)+r+79;
  function raster(p,rays,protect=false){
    const n=p.pitch/tile,{z,half,hy,phase}=p;
    const bars=Array(n).fill(0n);
    const hull=!p.pad&&!protect;
    const left=new Int32Array(n).fill(n),right=new Int32Array(n).fill(-1);
    for(const [a,b,c,d] of rays.boxes){
      const x0=n/2+floor((start(a,z,half)-1-p.origin[0])/tile),x1=n/2+floor((stop(b,z,half)-p.origin[0])/tile);
      const y0=n/2+floor((start(c,z,hy)+phase-p.origin[1]-1)/tile),y1=n/2+floor((stop(d,z,hy)+phase-p.origin[1])/tile);
      check(min(x0,y0)>=-p.pad*n&&max(x1,y1)<(1+p.pad)*n,'An opening would fall beyond the entrance apron.');
      if(hull){
        for(let y=y0;y<=y1;y++){
          left[y]=min(left[y],x0);right[y]=max(right[y],x1);
        }
      }else{
        const a0=mod(x0,n),end=a0+min(n,x1-x0+1);
        let part=maskBits(a0,min(end,n));
        if(end>n)part|=maskBits(0,end-n);
        for(let y=y0;y<=min(y1,y0+n-1);y++)bars[mod(y,n)]|=part;
      }
    }
    let mask=0n;
    for(let y=n-1;y>=0;y--){
      if(hull&&right[y]>=left[y])bars[y]=maskBits(left[y],right[y]+1);
      mask=(mask<<BigInt(n))|bars[y];
    }
    return mask;
  }
  function readout(p,mask){
    if(!p.pad)return [0,0];
    const n=p.pitch/tile,all=(1n<<BigInt(n*n))-1n,line=(1n<<BigInt(n))-1n,column=all/line;
    let x=null,y=null;
    for(let k=0;k<=n/2&&k*tile+tile<p.isolation;k++){
      for(const v of k?[-k,k]:[0]){
        const a=BigInt(mod(v,n)),b=BigInt(mod(v-1,n));
        const cols=column*((1n<<a)|(1n<<b));
        const rows=(line<<(a*BigInt(n)))|(line<<(b*BigInt(n)));
        if(x===null&&!(mask&cols))x=v*tile;
        if(y===null&&!(mask&rows))y=v*tile;
        if(x!==null&&y!==null)return [x,y];
      }
    }
    return null;
  }
  function spans(mask,n){
    const out=[],line=(1n<<BigInt(n))-1n;
    for(let y=0;y<n&&mask;y++){
      const row=(mask&line).toString(2).split('').reverse().join('');
      for(const group of row.matchAll(/1+/g))out.push([y,group.index,group.index+group[0].length]);
      mask>>=BigInt(n);
    }
    return out;
  }
  const scale=(p,size)=>size.map(v=>(v+2*p.pad)*p.pitch+20000);
  function candidates(d){
    return stocks.filter(p=>(!!p.pad===(d.family==='periodic'))&&d.stock_mm.includes(p.z/1000)&&
         scale(p,d.size).every((u,i)=>u<=1000*d.max_mm[i]));
  }
  const speed=guard=>floor(sine((720-minutes(guard[0]))*5)[0]*sine(1320)[0]/Q)-R;
  const minDepth=(p,d)=>100*ceil((100+ceil((p.pitch/2+p.half+412)*Q/speed(d.guard)))/100);
  function margin(p,o,h){
    const [sp,cp]=trig(...o.lat),[sd,cd]=trig(...o.dec),[sh,ch]=trig(...o.H);
    const m=mul(cd,sh),a=mul(sp,mul(cd,ch)),b=mul(cp,sd);
    const x=max(abs(m[0]),abs(m[1]))+R,y=max(abs(a[0]-b[1]),abs(a[1]-b[0]))+R;
    return [p.pitch/2-p.half-612-ceil((h+100)*x/o.rays.mu),
      p.pitch/2+10000-abs(p.phase)-p.hy-612-ceil((h+100)*y/o.rays.mu)];
  }
  function stopPlan(d,p,choices){
    if(!d.fins)return null;
    const speed0=speed(d.guard);
    let best;
    for(let h=minDepth(p,d);;h+=100){
      const a=choices.map(o=>margin(p,o,h));
      const side=min(...a.map(r=>r[0])),end=min(...a.map(r=>r[1]));
      const cut=floor((h-100)*speed0/Q)-(p.pitch/2+p.half+412);
      const least=min(cut,side,end);
      if(!best||least>best.least)best={depth:h,cut,side,end,least};
      if(cut>=min(side,end))break;
    }
    check(best.least>=0,'The wall heights do not fit.');
    return best;
  }

  function prepare(d,days,cache){
    const guard=d.guard&&d.guard.map(minutes);
    const frames=[],sweeps=[];
    const decAt=t=>F.celestial(t)[1]*3600/Math.PI;
    d.tracks.forEach((s,i)=>{
      const annual=s.date==='annual',local=s.clock==='local',day=annual?d.sample_date:s.date;
      const lat=[floor((s.lat-s.radius)*20),ceil((s.lat+s.radius)*20)];
      const mids=cache[i];
      function transit(k){
        const when=F.add(day,k);
        if(!mids.has(when))mids.set(when,F.noon(s,when));
        return mids.get(when);
      }
      const noon=local?null:transit(0);
      let span=annual?[-470,470]:null;
      if(!annual&&(guard||d.extend||d.run_days)){
        const list=sequence(d.run_days||2*days+1,k=>decAt(transit(k-days)));
        span=[floor(min(...list))-3,ceil(max(...list))+3];
      }
      if(guard)sweeps.push(enclose(lat,span,guard.map(t=>(t-720)*5),true));
      const options=new Map();
      function time(t){
        if(t<d.hold||t>=1440-d.hold||(guard&&(t<guard[0]+d.hold||t>guard[1]-d.hold)))return null;
        if(options.has(t))return options.get(t);
        let stamp,H;
        if(local){
          try{
            stamp=F.wall(s,day,t-720);
            for(const m of [-d.hold,d.hold])if(F.wall(s,day,t-720+m)-stamp!==m*60000)return null;
          }catch(_){return null;}
          const mid=F.angle(s,stamp)*5;
          H=[floor(mid)-1-5*d.hold,ceil(mid)+1+5*d.hold];
        }else{
          stamp=F.utc(s,noon,t-720);
          H=[(t-720-d.hold)*5,(t-720+d.hold)*5];
        }
        const delta=decAt(stamp),dec=span||[floor(delta)-2,ceil(delta)+2];
        const rays=enclose(lat,dec,H,!!(guard||d.extend||d.run_days));
        const value={t,lat,dec,H,rays,stamp};
        options.set(t,value);
        return value;
      }
      const shifts=[0];
      for(let k=d.step;k<=s.move;k+=d.step)shifts.push(-k,k);
      s.times.forEach((t,j)=>{
        const target=minutes(t),choices=[];
        for(const move of shifts){
          const o=time(target+move);
          if(o)choices.push({...o,move,cost:abs(move)});
        }
        frames.push({track:i,index:j,target,word:s.frames[j],rigid:s.rigid,choices});
      });
    });
    return {frames,sweeps};
  }

  // Binary constraints. Every cleared bit has lost all partners in some
  // other frame, or would exceed the current best total displacement.
  const bit=i=>1n<<BigInt(i);
  function first(q){
    let k=0;
    while(q&&!(q&4294967295n)){k+=32;q>>=32n;}
    return k+31-Math.clz32(Number(q&-q));
  }
  const last=q=>q.toString(2).length-1;
  function count(q){let n=0;while(q){q&=q-1n;n++;}return n;}
  function graph(d,prepared,p,work,fixed=false){
    const {frames,sweeps}=prepared,M=frames.length;
    const cache=new Map();
    function area(o){
      if(!cache.has(o.rays)){
        work.masks++;
        cache.set(o.rays,raster(p,o.rays));
      }
      return cache.get(o.rays);
    }
    const needs=p.thresholds[d.light],h=d.fins?minDepth(p,d):null;
    let opts=frames.map(f=>f.choices.filter(o=>o.rays.mu>=needs&&(!fixed||o.move===0)&&
                      (!h||min(...margin(p,o,h))>=0)));
    if(d.guard){
      if(sweeps.some(g=>g.mu<p.floor))opts=frames.map(()=>[]);
      else if(opts.some(row=>row.length)){
        const avoid=Array(sweeps.length).fill(0n);
        sweeps.forEach((s,i)=>{
          const m=raster(p,s,true);
          for(let j=0;j<avoid.length;j++)if(j!==i)avoid[j]|=m;
        });
        opts=opts.map((row,i)=>row.filter(o=>!(area(o)&avoid[frames[i].track])));
      }
    }
    const keys=sequence(M,i=>opts[i].map(()=>Array(M)));
    function links(i,x,j){
      let ok=keys[i][x][j];
      if(ok!==undefined)return ok;
      ok=0n;
      const a=opts[i][x],left=frames[i],right=frames[j];
      const both=left.track===right.track,sign=left.index<right.index?1:-1;
      const same=d.share&&left.word===right.word;
      const m=same?0n:area(a);
      work.comparisons+=opts[j].length;
      check(work.comparisons<=40000000,'Unresolved after 40 million comparisons. Increase the time step or lock the cadence.');
      opts[j].forEach((b,y)=>{
        if(both&&(sign*(b.t-a.t)<=2*d.hold||(left.rigid&&a.move!==b.move)))return;
        if(!same&&(m&area(b)))return;
        ok|=bit(y);
      });
      keys[i][x][j]=ok;
      return ok;
    }
    function revise(dom,queue){
      const todo=queue.slice(),pending=new Set(queue);
      for(let k=0;k<todo.length;k++){
        const i=todo[k];pending.delete(i);
        for(let j=0;j<M;j++){
          if(i===j||dom[j]===null)continue;
          let supports=0n;
          for(let x=dom[i];x;x&=x-1n){
            supports|=links(i,first(x),j);
            if((supports&dom[j])===dom[j])break;
          }
          const z=supports&dom[j];
          if(!z)return false;
          if(z!==dom[j]){
            dom[j]=z;
            if(!pending.has(j)){todo.push(j);pending.add(j);}
          }
        }
      }
      return true;
    }
    function solve(limit,improve=false,cap=null,subset=null){
      const ids=subset||sequence(M,i=>i);
      const start=Array(M).fill(null);
      for(const i of ids){
        start[i]=bit(opts[i].filter(o=>o.cost<=limit).length)-1n;
        if(!start[i])return null;
      }
      let best=null,bound=cap===null?1+limit*ids.length:cap;
      function visit(dom,queue){
        check(++work.nodes<=300000,'Unresolved after 300,000 nodes. Use a coarser time step or a rigid cadence.');
        let lower,mins;
        for(;;){
          if(!revise(dom,queue))return false;
          mins=ids.map(i=>opts[i][first(dom[i])].cost);
          lower=mins.reduce((a,b)=>a+b,0);
          if(lower>=bound)return false;
          queue=[];
          ids.forEach((i,j)=>{
            let mask=dom[i];
            while(opts[i][last(mask)].cost-mins[j]+lower>=bound)mask^=bit(last(mask));
            if(mask!==dom[i]){dom[i]=mask;queue.push(i);}
          });
          if(!queue.length)break;
        }
        if(p.pad){
          let occupied=0n;
          for(const i of ids)if(!(dom[i]&(dom[i]-1n)))occupied|=area(opts[i][first(dom[i])]);
          if(!readout(p,occupied))return false;
        }
        let k=-1,small=Infinity;
        for(const i of ids){
          const n=count(dom[i]);
          if(n>1&&n<small){k=i;small=n;}
        }
        if(k<0){
          best=dom.map((q,i)=>q===null?null:opts[i][first(q)]);
          bound=lower;return true;
        }
        let found=false;
        const base=lower-opts[k][first(dom[k])].cost;
        for(let q=dom[k];q;q&=q-1n){
          if(base+opts[k][first(q)].cost>=bound)break;
          const child=dom.slice();child[k]=q&-q;
          if(visit(child,[k])){
            found=true;
            if(!improve)break;
          }
        }
        return found;
      }
      visit(start,ids);
      return best;
    }
    return {solve,p,opts};
  }
  const objective=(sol,p)=>[max(...sol.map(o=>o.cost)),sol.reduce((s,o)=>s+o.cost,0),p.priority];
  const better=(a,b)=>!b||a[0]<b[0]||(a[0]===b[0]&&(a[1]<b[1]||(a[1]===b[1]&&a[2]<b[2])));
  function optimum(g,limit,best,step){
    const k=floor(min(limit,best?best[0]:Infinity)/step);
    if(!k||g.opts.some(a=>!a.length))return null;
    let lo=0,hi=1,sol;
    for(;;){
      sol=g.solve(hi*step);
      if(sol){hi=objective(sol,g.p)[0]/step;break;}
      if(hi>=k)return null;
      lo=hi;hi=min(k,2*hi);
    }
    while(hi>lo+1){
      const m=floor((hi+lo)/2),candidate=g.solve(m*step);
      if(!candidate)lo=m;
      else{sol=candidate;hi=objective(sol,g.p)[0]/step;}
    }
    const radius=hi*step;
    let cap=objective(sol,g.p)[1];
    if(best&&radius===best[0])cap=min(cap,best[1]+Number(g.p.priority<best[2]));
    if(cap>radius)sol=g.solve(radius,true,cap)||sol;
    return sol;
  }
  function obstruction(d,prepared,ps,work,limit){
    let core=prepared.frames.map((_,i)=>i);
    const graphs=ps.map(p=>graph(d,prepared,p,work));
    for(let i=core.length-1;i>=0;i--){
      const small=core.filter(j=>j!==i);
      if(!graphs.some(g=>g.solve(limit,false,null,small)))core=small;
    }
    return core;
  }
  function common(d,frames){
    const rays=[];
    frames.forEach((f,i)=>{
      const a=d.tracks[f.track];
      if(a.date!=='annual')return;
      for(let j=0;j<i;j++){
        const g=frames[j],b=d.tracks[g.track];
        if(b.date!=='annual'||abs(f.target-g.target)>2*d.hold||(d.share&&f.word===g.word))continue;
        const t=(f.target+g.target)/2-720,h=t*Math.PI/720;
        const delta=Math.atan(Math.tan((b.lat-a.lat)*Math.PI/360)*Math.cos(h));
        const h0=Math.sin(h)*Math.cos(delta),vert=sqrt(max(0,1-h0*h0))*Math.cos((b.lat+a.lat)*Math.PI/360);
        const el=Math.asin(vert)*180/Math.PI;
        if(abs(delta)*180/Math.PI>23.5||el<20||abs(t)>350)continue;
        rays.push({slots:[j,i],time:t+720,delta:delta*180/Math.PI,el,different:f.word!==g.word});
      }
    });
    return rays;
  }
  function compile(input,explain=true){
    const d=valid(input),ps=candidates(d);
    const limit=max(...d.tracks.map(t=>floor(t.move/d.step)*d.step));
    const work={nodes:0,masks:0,comparisons:0};
    const cache=d.tracks.map(()=>new Map()),tests=[];
    let days=d.season,hi=d.extend;
    const calendarLimits=[];
    function fits(k){
      let f;
      try{f=prepare(d,k,cache);}catch(e){
        if(k===d.season||!e.noTransit)throw e;
        calendarLimits.push(e.message);tests.push([k,false]);return false;
      }
      const answer=ps.some(p=>graph(d,f,p,work).solve(limit));
      tests.push([k,answer]);return answer;
    }
    if(days<hi&&ps.length&&fits(days)){
      while(days<hi){
        const t=floor((days+hi+1)/2);
        if(fits(t))days=t;else hi=t-1;
      }
    }
    const data=prepare(d,days,cache);
    const {frames,sweeps}=data;
    const ids=frames.map(({target,track,index,word})=>({target,track,index,word}));
    const base={job:d,frames:ids,calendarLimits,profiles:ps.length,rays:common(d,frames),work,days,tests};
    let profile=null,sol=null,cost=null;
    for(const p of ps){
      const fixed=graph(d,data,p,work,true).solve(0);
      if(fixed){profile=p;sol=fixed;cost=objective(fixed,p);break;}
    }
    if(!sol&&limit){
      const order=ps.slice().sort((a,b)=>a.half/a.z-b.half/b.z||a.priority-b.priority);
      for(const p of order){
        const choice=optimum(graph(d,data,p,work),limit,cost,d.step);
        if(choice&&better(objective(choice,p),cost)){sol=choice;profile=p;cost=objective(choice,p);}
      }
    }
    if(!sol){
      const core=ps.length&&explain?obstruction(d,data,ps,work,limit):[];
      let code='packing',reason='No listed print separates these images at the allowed times.';
      if(!ps.length){code='sheet';reason='No stock fits this image and border. Increase the sheet size or reduce the movie dimensions.';}
      else if(frames.some(f=>!f.choices.length)){code='time';reason='A frame has no usable time inside the permitted interval.';}
      else if(sweeps.some(g=>g.mu<342021)||frames.some(f=>f.choices.every(o=>o.rays.mu<342021))){
        code='elevation';reason='The 20° elevation floor cannot be certified. Try a shorter day or one date.';
      }else if(frames.some(f=>ps.every(p=>f.choices.every(o=>o.rays.mu<p.thresholds[d.light])))){
        code='light';reason='The available elevation and lighting leave no qualified aperture. Try a darker viewing area.';
      }else if(d.guard){
        code='guard';reason='Another story could reach the protected interval, or the fins would shade a requested image.';
        if(d.tracks.some((a,i)=>a.date==='annual'&&d.tracks.slice(0,i).some(b=>b.date==='annual'&&abs(a.lat-b.lat)<47))){
          code='shared';reason='These year-round tracks can share a ray at every protected hour. Choose a dated season.';
        }
      }else if(base.rays.length){code='shared';reason='A single incoming direction would have to select two images.';}
      return {...base,ok:false,reason,code,core};
    }
    let occupied=0n;
    if(profile.pad)for(const o of sol)occupied|=raster(profile,o.rays);
    profile={...profile,origin:readout(profile,occupied)};
    check(profile.origin,'No border for the output cells.');
    const drawings=sol.map(o=>{
      const mask=raster(profile,o.rays);
      check(mask!==0n,'Empty footprint.');
      return {shift:o.move,time:o.t,stamp:o.stamp,mu:o.rays.mu,lat:o.lat,dec:o.dec,H:o.H,
        boxes:o.rays.boxes.length,spans:spans(mask,profile.pitch/tile)};
    });
    return {...base,ok:true,profile,cost,drawings,dimensions:scale(profile,d.size),
            stop:stopPlan(d,profile,sol),sweep:sweeps.reduce((s,g)=>s+g.boxes.length,0)};
  }

  function alternatives(result) {
    const d=result.job,plans=[];
    const copy=()=>JSON.parse(JSON.stringify(d));
    function consider(name,job){plans.push({name,job});}
    if(result.code==='sheet'){
      const j=copy();j.max_mm=[650,500];consider('Use a larger sheet',j);
    }
    if(result.code==='light'&&d.light!=='hood'){
      const j=copy();j.light='hood';consider('Use the shaded hood',j);
    }
    if(result.code==='elevation'||(d.guard&&result.code==='shared')){
      const j=copy();
      for(const t of j.tracks)if(t.date==='annual')t.date=d.sample_date;
      consider('Show on the reference date',j);
    }
    if(!d.share&&new Set(result.frames.map(f=>f.word)).size<result.frames.length){
      const j=copy();j.share=true;consider('Link identical artwork',j);
    }
    if(d.tracks.some(t=>t.move<min(120,60*d.step))){
      const j=copy();j.move=min(120,60*j.step);
      for(const t of j.tracks)t.move=max(t.move,j.move);
      consider('Allow more time flexibility',j);
    }
    if(d.fins){const j=copy();j.fins=false;consider('Protect the listed hours only',j);}
    for(const a of plans){
      try{
        const test=compile(a.job,false);
        if(test.ok)return {name:a.name,design:test};
      }catch(_){/* The original obstruction remains visible. */}
    }
    return null;
  }
  function bestSeason(input,year,progress=()=>{}){
    integer(year,1902,2098,'year');
    const base=JSON.parse(JSON.stringify(valid(input)));
    check(base.tracks.every(s=>s.clock==='solar'),'Use solar times for a common season search.');
    base.move=base.season=base.extend=0;
    for(const s of base.tracks)s.move=0;
    const start=year+'-01-01',count=Math.round((F.dayUTC(year+'-12-31')-F.dayUTC(start))/86400000)+1;
    const stocks=candidates(base),memo=new Map(),noons=base.tracks.map(()=>new Map());
    const work={nodes:0,comparisons:0,masks:0};
    function setRun(i,length){
      base.run_days=length;
      for(const s of base.tracks)s.date=F.add(start,i);
    }
    function test(a,b){
      const key=a*400+b;
      if(memo.has(key))return memo.get(key);
      setRun(a,b-a+1);
      let answer=false;
      try{
        const ctx=prepare(base,0,noons);
        if(ctx.frames.every(f=>f.choices.length&&f.choices[0].rays.boxes.length))
          answer=stocks.some(p=>graph(base,ctx,p,work,true).solve(0));
      }catch(e){if(!e.noTransit)throw e;}
      memo.set(key,answer);return answer;
    }
    function earliest(length){
      function find(i,j){
        if(i>j)return null;
        if(j<i+length){
          if(!test(j,i+length-1))return null;
          if(i===j)return i;
        }
        const m=floor((i+j)/2);
        return find(i,m)??find(m+1,j);
      }
      return find(0,count-length);
    }
    let lo=0,hi=count;
    if(!stocks.length)return {length:0,checks:0};
    while(lo<hi){
      const m=floor((lo+hi+1)/2);
      if(earliest(m)===null)hi=m-1;else lo=m;
      progress({lo,hi,checks:memo.size});
    }
    if(!lo)return {length:0,checks:memo.size};
    const index=earliest(lo);
    setRun(index,lo);
    const design=compile(base,false);
    check(design.ok&&design.cost[0]===0,'The calendar placement could not be replayed.');
    return {length:lo,start:base.tracks[0].date,end:F.add(start,index+lo-1),checks:memo.size,design};
  }
  function findDates(r,site,year,hold=r.job.hold,radius=0){
    const d=r.job,p=r.profile;
    F.validateSite(site);
    integer(year,1902,2098,'year');integer(hold,1,d.hold,'window');
    number(radius,0,5,'latitude radius');
    check(abs(site.lat)+radius<=(d.fins?45:90),d.fins?'This solar stop is modeled within ±45° latitude.':'Latitude range crosses a pole.');
    const times=r.drawings.map((o,i)=>{
      const s=d.tracks[r.frames[i].track];return s.clock==='solar'?o.time:roundSolar(s,o.stamp);
    });
    const lat=[floor((site.lat-radius)*20),ceil((site.lat+radius)*20)];
    const n=p.pitch/tile;
    const printed=r.drawings.map(o=>o.spans.reduce((m,[y,a,b])=>m|(maskBits(a,b)<<BigInt(n*y)),0n));
    const groups=d.tracks.map((t,i)=>r.frames.flatMap((f,k)=>f.track===i?[k]:[]));
    for(const group of groups)check(group.every((k,j)=>times[k]-hold>=0&&times[k]+hold<1440&&
       (!j||times[k]-times[group[j-1]]>2*hold)),'Overlapping solar labels. Try a shorter window.');
    const others=groups.map((_,i)=>printed.reduce((m,v,k)=>r.frames[k].track===i?m:m|v,0n));
    const hits=groups.map(()=>[]),tested=new Map(),unavailable=[];
    function supported(dec){
      let sweep=null;
      return groups.map((indexes,i)=>{
        for(const k of indexes){
          const H=[(times[k]-720-hold)*5,(times[k]-720+hold)*5],rays=enclose(lat,dec,H,true);
          if(rays.mu<p.thresholds[d.light]||(raster(p,rays,true)&~printed[k]))return false;
          if(r.stop&&min(...margin(p,{lat,dec,H,rays},r.stop.depth))<0)return false;
        }
        if(d.guard){
          if(sweep===null){
            const rays=enclose(lat,dec,d.guard.map(s=>(minutes(s)-720)*5),true);
            if(rays.mu<p.floor)return false;
            sweep=raster(p,rays,true);
          }
          if(sweep&others[i])return false;
        }
        return true;
      });
    }
    for(let day=year+'-01-01';;day=F.add(day,1)){
      let delta;
      try{delta=F.celestial(F.noon(site,day))[1]*3600/Math.PI;}
      catch(e){if(!e.noTransit)throw e;unavailable.push(day);if(day===year+'-12-31')break;continue;}
      const dec=[floor(delta)-3,ceil(delta)+3],key=dec.join('/');
      if(!tested.has(key))tested.set(key,supported(dec));
      tested.get(key).forEach((ok,i)=>{if(ok)hits[i].push(day);});
      if(day===year+'-12-31')break;
    }
    return {site,year,hold,hits,times,unavailable,tests:tested.size};
  }
  function roundSolar(s,stamp){return Math.round(720+F.angle(s,stamp));}
  return {compile,alternatives,candidates,minutes,valid,enclose,raster,spans,scale,findDates,bestSeason};
}
