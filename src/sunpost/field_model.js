/* Offline numerical instrument. Scalar units are millimetres on paper,
   micrometres inside the slab and nanometres in the print exporter. */
function fieldModel(data){
  "use strict";
  const {sin,cos,abs,sqrt,tan,atan2,asin,hypot,min,max}=Math;
  const pi=Math.PI,rad=pi/180,mod=(x,n)=>(x%n+n)%n,clamp=(x,a,b)=>max(a,min(b,x));
  const D={basis:[[1,0,0],[0,1,0],[0,0,1]]};
  const C=data.config,cell=data.cell,W=data.width,H=data.height,N=W*H,K=data.frames.length,M=K/2;
  const trial=()=>data.frames.map(s=>Uint8Array.from(s,Number));
  const checks=(x)=>{if(!x.every(Number.isFinite))throw Error('Use finite numbers.');};
  const norm=a=>hypot(...a);
  const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit=v=>{const m=norm(v);if(m<1e-12)throw Error('The direction is unresolved.');return v.map(z=>z/m);};
  const mean=v=>v.reduce((a,b)=>a+b,0)/v.length;
  const seq=(n,map)=>Array.from({length:n},(_,i)=>map(i));
  const pad=n=>String(n).padStart(2,'0');
  const clock=m=>pad(Math.floor(mod(Math.round(m),1440)/60))+':'+pad(mod(Math.round(m),60));
  /* SOLAR */
  /* EQUATOR */
  /* ZIP */
  const zones=new Map();
  function zone(name){
    if(!zones.has(name)){
      zones.set(name,new Intl.DateTimeFormat('en-GB',{timeZone:name,year:'numeric',month:'2-digit',
        day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}));
    }
    return zones.get(name);
  }
  function parts(ms,tz){
    const p={};
    for(const v of zone(tz).formatToParts(new Date(Math.floor(ms))))p[v.type]=v.value;
    return {date:p.year+'-'+p.month+'-'+p.day,time:p.hour+':'+p.minute+':'+p.second};
  }
  function dayUTC(day){
    const millis=Date.parse(day+'T12:00:00Z');
    if(!Number.isFinite(millis)||new Date(millis).toISOString().slice(0,10)!==day||day<'1902-01-01'||day>'2098-12-31')
      throw Object.assign(Error('Use a date in 1902–2098. Received '+day+'.'),{noTransit:true});
    return millis;
  }
  const add=(d,days)=>new Date(dayUTC(d)+days*86400000).toISOString().slice(0,10);
  function validateSite(site){
    checks([site.lat,site.lon]);
    if(abs(site.lat)>90||abs(site.lon)>180)throw Error('Latitude or longitude is out of range.');
    zone(site.zone);
    return {...site,pressure:1010,temperature:15};
  }
  const angle=(site,ms)=>4*(mod(celestial(ms)[0]/rad+site.lon+180,360)-180);
  function solve(site,initial,target){
    let t=initial;
    for(let i=0;i<7;i++){
      const gap=mod(angle(site,t)-target+720,1440)-720;
      if(abs(gap)<2e-7)return t;
      t-=gap*60000;
    }
    if(abs(angle(site,t)-target)>.00001)throw Error('The solar hour could not be resolved.');
    return t;
  }
  function noon(site,day){
    const base=dayUTC(day)-site.lon*240000,found=[];
    for(let i=-1;i<=1;i++){
      const ms=solve(site,base+i*86400000,0);
      if(parts(ms,site.zone).date===day)found.push(ms);
    }
    if(found.length!==1)throw Object.assign(Error(day+' has no unique solar noon. Check your time zone.'),{noTransit:true});
    return found[0];
  }
  const utc=(site,transit,minute)=>solve(site,transit+minute*60000,minute);
  function wall(site,day,minute){
    const target=dayUTC(day)+minute*60000;
    let ms=target;
    const wallDate=t=>{const p=parts(t,site.zone);return Date.parse(p.date+'T'+p.time+'Z');};
    for(let i=0;i<4;i++)ms+=target-wallDate(ms);
    if(wallDate(ms)!==target)throw Error('This wall time was skipped. Choose solar time.');
    // Check zone offsets on either side of the proposed local reading.
    for(const x of [ms-86400000,ms+86400000]){
      const other=target-(wallDate(x)-x);
      if(other!==ms&&wallDate(other)===target)throw Error('This wall time repeats. Choose solar time.');
    }
    return ms;
  }
  function track(site){
    const lat=abs(site.lat)*1000;
    return lat>=C.latitude_mdeg[0]&&lat<=C.latitude_mdeg[1]?(site.lat>0?0:1):-1;
  }
  function schedule(site,day){
    const h=C.hold_minutes,mid=noon(site,day),band=track(site);
    if(band<0)return [];
    return C.minutes.map((t,i)=>{
      const center=utc(site,mid,t);
      let start=center,finish=center;
      if(h){
        start=Math.ceil(utc(site,mid,t-h)/1000)*1000;
        finish=Math.floor(utc(site,mid,t+h)/1000)*1000;
        if(angle(site,start)<t-h)start+=1000;
        if(angle(site,finish)>t+h)finish-=1000;
        if(!(start<center&&finish>center&&angle(site,start)>=t-h&&angle(site,finish)<=t+h))
          throw Error('Appointment is outside the requested interval.');
      }
      return {start,center,finish,solar:t+720,slot:band*M+i,band:band?'south':'north',frame:i+1};
    });
  }
  function calendar(site,day,days,mode,now=Date.now()){
    if(!Number.isInteger(days)||days<1||days>366)throw Error('Choose 1–366 days.');
    if(track(site)<0)throw Error('This site is outside the printed bands. Use the paper clock.');
    if(mode==='ics'&&!C.hold_minutes)throw Error('Use CSV for instantaneous slots.');
    const iso=t=>new Date(Math.round(t)).toISOString();
    const stamp=t=>iso(t).replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
    const csv=['local_date,solar_time,track,frame,start_utc,center_utc,end_utc,time_zone,local_start,local_center,local_end'];
    const ics=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Sunpost//Fieldbook//EN','CALSCALE:GREGORIAN'];
    const tz=t=>{const q=parts(t,site.zone);return q.date+'T'+q.time};
    for(let i=0;i<days;i++){
      const d=add(day,i);
      for(const r of schedule(site,d)){
        const {start,center,finish,solar,frame,band}=r;
        csv.push([d,clock(solar),band,frame,iso(start),iso(center),iso(finish),site.zone,tz(start),tz(center),tz(finish)].join(','));
        ics.push('BEGIN:VEVENT','UID:'+stamp(center)+'-'+band+'-'+frame+'@sunpost.invalid',
          'DTSTAMP:'+stamp(now),'DTSTART:'+stamp(start),'DTEND:'+stamp(finish),
          'SUMMARY:Sunpost '+band+' | Solar '+clock(solar)+' | Frame '+frame,
          'TRANSP:TRANSPARENT','END:VEVENT');
      }
    }
    ics.push('END:VCALENDAR');
    return (mode==='csv'?csv:ics).join('\r\n')+'\r\n';
  }

  // Integral of a piecewise-linear ramp. Clip a translated rectangular
  // pupil to both edges of every sloping window without rasterization.
  function ramp(a,b){
    if(a>=0&&b>=0)return (a+b)/2;
    const p=max(0,a,b);
    return p?p*p/(2*abs(a-b)):0;
  }
  const bounds=[[-cell.extent_um[0]*1000,0],...cell.cuts,[cell.extent_um[0]*1000,0]];
  function hitAt(x,y){
    const out=[],[a,b]=cell.half_um;
    for(const side of [1,-1]){
      const lo=clamp(side*y-b,0,cell.extent_um[1]),hi=clamp(side*y+b,0,cell.extent_um[1]);
      let last=null;
      for(const [c,s] of bounds){
        const u=(c+s*lo)/1000-x,v=(c+s*hi)/1000-x;
        const z=(ramp(u+a,v+a)-ramp(u-a,v-a))*(hi-lo)/(4*a*b);
        if(last!==null)out.push(clamp(z-last,0,1));
        last=z;
      }
    }
    return out;
  }
  function transmit(mu,n){
    const k=sqrt(n*n-1+mu*mu);
    return 1-.5*(((mu-k)/(mu+k))**2+((mu*n*n-k)/(mu*n*n+k))**2);
  }
  function project(site,ms){
    const s=sun(validateSite(site),ms),hit=Array(K).fill(0);
    if(s.el<=s.radius)return {s,flux:0,hit,spot:null};
    const v=[-s.q[0]*s.mu,-s.q[1]*s.mu,s.mu];
    const ref=[0,0,0];ref[v.map(abs).indexOf(min(...v.map(abs)))]=1;
    const u=unit(cross(v,ref)),w=cross(v,u);
    let flux=0,mx=0,my=0;
    for(const t of [-1/sqrt(3),1/sqrt(3)]){
      const a=1-(1-t)*sin(.5*s.radius*rad)**2,b=sqrt(1-a*a);
      for(let j=0;j<8;j++){
        const p=(j+.5)*pi/4;
        const ray=v.map((q,i)=>a*q+b*(cos(p)*u[i]+sin(p)*w[i]));
        const mu=ray[2];
        for(const [,n,fraction] of data.bands){
          const weight=fraction/16*mu*transmit(mu,n);
          const k=-C.thickness_um/sqrt(n*n-1+mu*mu),x=k*ray[0],y=k*ray[1];
          const row=hitAt(x,y);
          for(let i=0;i<K;i++)hit[i]+=weight*row[i];
          flux+=weight;mx+=weight*x;my+=weight*y;
        }
      }
    }
    return {s,flux,hit:hit.map(q=>q/flux),spot:[mx/flux,my/flux]};
  }
  function expose(site,ms,frames,light=data.lighting){
    const {s,flux,hit,spot}=project(site,ms);
    const band=track(site),minute=angle(site,ms);
    const j=C.minutes.findIndex(x=>abs(x-minute)<=C.hold_minutes+2e-6);
    const slot=band<0||j<0?-1:band*M+j;
    const b=10**(-light.optical_density),c=light.clear-b,f=data.fill;
    const pedestal=light.viewer_lux*light.reflect/pi;
    const v=light.direct_lux*flux,l=light.diffuse_lux;
    const common=pedestal+light.transmit*(v+data.skyT*l)*b*(b+f*c)/pi;
    const gain=hit.map((power,i)=>light.transmit/pi*(
      (v+l*data.skyT)*b*c*data.areas[i]+f*c*c*(l*data.sky[i]+v*power)));
    const levels=seq(frames[0].length,i=>common+gain.reduce((total,g,k)=>total+g*frames[k][i],0));
    let bright=Infinity,dark=-Infinity;
    if(slot>=0)for(let i=0;i<N;i++){
      if(frames[slot][i])bright=min(bright,levels[i]);else dark=max(dark,levels[i]);
    }
    const ratio=Number.isFinite(bright)&&dark>0?bright/dark:null;
    return {s,ms,band,minute,levels,hit,spot,common,gain,ratio,slot,flux,
      roomLimit:ratio===null?null:light.viewer_lux+pi*(bright-3*dark)/(2*light.reflect)};
  }
  function art(frames){
    return {format:'sunpost-field/1',width:W,height:H,minutes:C.minutes,
      words:frames.map(a=>Array.from(a.slice(0,N)).join(''))};
  }
  function restore(obj){
    if(obj.format!=='sunpost-field/1'||obj.width!==W||obj.height!==H||
       JSON.stringify(obj.minutes)!==JSON.stringify(C.minutes)||!Array.isArray(obj.words)||obj.words.length!==K)
      throw Error('This draft has another layout.');
    const frames=trial();
    obj.words.forEach((s,i)=>{
      if(typeof s!=='string'||s.length!==N||/[^01]/.test(s))throw Error('A frame contains invalid data.');
      frames[i].set(Uint8Array.from(s,Number));
    });
    return frames;
  }
  function codeSVG(frames){
    const [width,height]=data.dimensions,[px,py]=cell.pitch_um;
    let xml='<svg xmlns="http://www.w3.org/2000/svg" width="'+(width/1e6).toFixed(6)+'mm" height="'+
      (height/1e6).toFixed(6)+'mm" viewBox="0 0 '+width+' '+height+'">\n'+
      '<rect width="'+width+'" height="'+height+'" fill="#000"/>\n';
    const draw=p=>{xml+='<polygon fill="#fff" points="'+p.map(v=>v.join(',')).join(' ')+'"/>\n';};
    for(let p=0;p<frames[0].length;p++){
      const x=data.margin+((p%W)+.5)*px*1000,y=data.margin+(Math.floor(p/W)+.5)*py*1000;
      for(let start of [0,M]){
        for(let i=start;i<start+M;i++){
          if(!frames[i][p])continue;
          let j=i;
          while(j+1<start+M&&frames[j+1][p])j++;
          const point=[data.traps[i][0],data.traps[j][1],data.traps[j][2],data.traps[i][3]];
          draw(point.map(([a,b])=>[a+x,b+y]));i=j;
        }
      }
    }
    for(const p of data.marks)draw(p);
    return xml+'</svg>\n';
  }
  function kit(frames){
    const spec={title:data.title,config:C,interval_mdeg:data.step,size:[W,H],north:[],south:[],strip:data.strip};
    const entries={'entrance.svg':bytes(data.entrance),'code.svg':bytes(codeSVG(frames)),
      'draft.json':bytes(JSON.stringify(art(frames),null,2)+'\n')};
    for(let k=0;k<K;k++){
      const name='images/frame-'+pad(k+1)+'.pgm';
      spec[k<M?'north':'south'].push(name);
      const header=bytes('P5\n'+W+' '+H+'\n255\n'),samples=frames[k].slice(0,N).map(x=>255*x);
      entries[name]=concat([header,samples]);
    }
    entries['job.json']=bytes(JSON.stringify(spec,null,2)+'\n');
    entries['BUILD.md']=bytes(data.instructions.replace('Print the PDF at 100%','Print both SVGs at 100%')
      .replace('Page one is the upper','The entrance SVG is the upper')
      .replace('Page two is the','The code SVG is the')+
      '\nTo regenerate the film PDF and run the checks, use sunpost annual compile job.json -o out and sunpost annual check out --job job.json.\n');
    return archive(entries);
  }

  // Decode with each possible single omission. Interface measurements are
  // external evidence. Neither the site nor the intended time is consulted.
  function witness(row,epsilon,frames,held=null){
    if(!data.strip||row.length!==18||!Number.isFinite(epsilon)||epsilon<0||epsilon>1e12)
      throw Error('Use a reference strip with 18 cells and a nonnegative error.');
    checks(row);
    if(held&&held.length!==N)throw Error('The image dimensions do not match this plate.');
    if(held)checks(held);
    const p=data.parity,X=data.probes;
    const budget=epsilon+1e-11*max(1,...row.map(abs));
    const y=row.slice(1,17),syndrome=seq(5,k=>p.reduce((s,v,i)=>s+v[k]*y[i],0));
    const checkFrames=seq(N,k=>frames.map(f=>f[k]));
    const probes=[Array(K).fill(0),Array(K).fill(1),
      ...seq(K,j=>seq(K,i=>Number(i===j))),...seq(K,j=>seq(K,i=>Number(i!==j))),...checkFrames];
    const transforms=probes.map(z=>X.map(a=>1+a.reduce((s,v,k)=>s+v*(z[k]*2-1),0)));
    const estimates=[];
    for(let omit=-1;omit<=16;omit++){
      const interior=omit>=0&&omit<16;
      const col=interior?syndrome.map((v,i)=>p[omit][i]*v):[];
      if(interior?(max(...col)-min(...col)>16*budget):max(...syndrome.map(abs))>16*budget)continue;
      const proj=interior?p.map(v=>dot(v,p[omit])):Array(16).fill(0);
      function linear(u){
        const coeff=u.map((value,i)=>(5*value-(interior?u[omit]*proj[i]:0))/80);
        return [dot(coeff,y),coeff.reduce((a,v)=>a+abs(v),0)*budget];
      }
      const weights=seq(10,i=>2*linear(X.map(v=>v[i]))[0]);
      if(min(...weights)<-2*budget)continue;
      const pred=transforms.map(linear),lo=pred.map(([a,e])=>max(0,a-e)),hi=pred.map(([a,e])=>a+e);
      for(const [q,k,skip] of [[0,0,-1],[1,17,16]])if(omit!==skip){
        lo[q]=max(lo[q],row[k]-budget);hi[q]=min(hi[q],row[k]+budget);
      }
      if(lo.some((a,i)=>a>hi[i])||lo[0]>hi[1])continue;
      const low=weights.map((a,i)=>max(lo[i+2],lo[0]+max(0,a-2*budget)));
      const high=weights.map((a,i)=>min(hi[i+12],hi[1]-max(0,a-2*budget)));
      if(min(...high)<0||max(...low)>hi[1])continue;
      const failed=held?held.reduce((n,x,i)=>n+Number(x<lo[i+22]-budget||x>hi[i+22]+budget),0):0;
      estimates.push({omit:omit+2,low,high,weights,failed});
    }
    if(!estimates.length)return {status:'inconsistent',slot:null};
    const white=seq(10,i=>min(...estimates.map(r=>r.low[i])));
    const dark=seq(10,i=>max(...estimates.map(r=>r.high[i])));
    const winning=seq(10,k=>k).filter(i=>white[i]>dark[i]);
    const failed=min(...estimates.map(o=>o.failed));
    const slot=winning.length===1&&!failed?winning[0]:null;
    const gainLow=seq(10,i=>max(0,min(...estimates.map(e=>e.weights[i]))-2*budget));
    const gainHigh=seq(10,i=>max(...estimates.map(e=>e.weights[i]))+2*budget);
    return {status:failed?'spatial mismatch':slot===null?'unresolved':'separated',
      slot:slot===null?null:slot+1,possible:estimates.map(e=>e.omit),failed,gainLow,gainHigh,
      floor:slot!==null&&dark[slot]>0?white[slot]/dark[slot]:null};
  }

  // Smallest eigenpair of a symmetric 3x3 matrix. Columns of R track the
  // Jacobi rotation. The only angular cue used below is chronological order.
  function eigen(A){
    const R=seq(3,i=>seq(3,j=>Number(i===j)));
    for(let it=0;it<40;it++){
      let p=0,q=1;
      for(const [r,s] of [[0,2],[1,2]])if(abs(A[r][s])>abs(A[p][q])){p=r;q=s;}
      if(abs(A[p][q])<1e-16)break;
      const phi=.5*atan2(2*A[p][q],A[p][p]-A[q][q]),c=cos(phi),s=sin(phi);
      const rotate=a=>{const u=a[p],v=a[q];a[p]=c*u+s*v;a[q]=c*v-s*u;};
      for(const row of R)rotate(row);
      for(const row of A)rotate(row);
      for(let k=0;k<3;k++){
        const col=A.map(a=>a[k]);rotate(col);A[p][k]=col[p];A[q][k]=col[q];
      }
    }
    const idx=[0,1,2].sort((i,j)=>A[i][i]-A[j][j]);
    const singular=idx.map(i=>sqrt(max(0,A[i][i])));
    if(singular[1]<1e-6||singular[1]<singular[0]*1.2)throw Error('Too little curvature. Spread the marks over more of the day.');
    return R.map(a=>a[idx[0]]);
  }
  function survey(points,h=40,error=.4,dh=.15,other=.1,season=.2){
    checks([h,error,dh,other,season]);
    if(points.length<3||points.length>80||points.some(p=>p.length!==2))throw Error('Enter 3–80 ordered marks, one pair per line.');
    if(h<=0||h>10000||min(error,dh,other,season)<0||max(error,dh)>=h*.5||other>10||season>2)
      throw Error('Check post height and measurement errors.');
    const v=points.map(([x,y])=>{
      checks([x,y]);if(hypot(x,y,h)>12*h)throw Error('Very low Sun. Choose marks nearer noon.');
      return unit([-x,-y,h]);
    });
    const means=seq(3,i=>mean(v.map(a=>a[i])));
    const A=seq(3,i=>seq(3,j=>v.reduce((s,a)=>s+(a[i]-means[i])*(a[j]-means[j]),0)));
    let axis=eigen(A);
    const pairs=v.slice(1).map((a,i)=>cross(v[i],a));
    if(pairs.reduce((s,p)=>s+dot(p,axis),0)>0)axis=axis.map(x=>-x);
    const h0=hypot(axis[0],axis[1]);
    if(h0<1e-5)throw Error('No usable north projection.');
    const east=[axis[1]/h0,-axis[0]/h0,0],m=cross(east,axis);
    const Hs=v.map(a=>atan2(-dot(east,a),dot(m,a)));
    const steps=Hs.slice(1).map((q,i)=>mod(q-Hs[i]+pi,2*pi)-pi);
    const span=steps.reduce((u,x)=>u+x,0);
    if(min(...steps)<=0||span>=pi)throw Error('Check the order. Use an arc shorter than 12 solar hours.');
    const errors=points.map(([x,y])=>asin(hypot(error,dh)/hypot(x,y,h))+rad*other);
    const strips=[];
    for(let i=1;i<v.length;i++)for(let j=0;j<i;j++){
      const r=v[i].map((x,k)=>x-v[j][k]);
      strips.push([dot(r,east),dot(r,m),dot(r,axis),errors[i]+errors[j]+season*rad+2e-12]);
    }
    let radius=1,lower=0,polygon=[];
    for(let pass=0;pass<3;pass++){
      polygon=[[-1,-1],[1,-1],[1,1],[-1,1]];
      for(const [a,b,w,k] of strips)for(const sign of [1,-1]){
        const cap=k-min(lower*w*sign,w*sign),next=[];
        const side=p=>sign*(p[0]*a+p[1]*b)-cap;
        let prev=polygon[polygon.length-1],last=side(prev);
        for(const x of polygon){
          const e=side(x);
          if((e>0)!==(last>0))next.push(prev.map((t,j)=>t+last/(last-e)*(x[j]-t)));
          if(e<=0)next.push(x);
          prev=x;last=e;
        }
        if(!next.length)throw Error('No pole fits these measurement limits.');
        polygon=next;
      }
      radius=min(1,max(...polygon.map(norm))+2e-10);
      if(radius>=1)break;
      lower=max(0,sqrt(1-radius*radius)-1e-10);
    }
    const omega=asin(radius),chord=2*sin(.5*omega);
    const identified=radius<1&&pairs.some((p,i)=>-dot(p,axis)>norm(p)*chord+errors[i]+errors[i+1]);
    const dec=v.map(a=>asin(clamp(dot(a,axis),-1,1))/rad).sort((a,b)=>a-b);
    const measured=mean([dec[Math.floor((v.length-1)/2)],dec[Math.floor(v.length/2)]]);
    if(identified&&v.some((a,i)=>abs(asin(clamp(dot(a,axis),-1,1))/rad)>23.5+(errors[i]+omega)/rad))
      throw Error('These measurements would put the Sun outside its seasonal range.');
    const heading=mod(atan2(axis[0],axis[1])/rad,360),latitude=atan2(axis[2],h0)/rad;
    let bearing=null,interval=[-90,90];
    if(identified){
      if(polygon.every(([,y])=>lower*h0-y*axis[2]>1e-8))
        bearing=(max(...polygon.map(([x,y])=>atan2(abs(x),lower*h0-y*axis[2])))+1e-9)/rad;
      const z=polygon.flatMap(([,y])=>[y*h0+lower*axis[2],y*h0+axis[2]]);
      interval=[max(latitude-omega/rad,asin(clamp(min(...z)-1e-9,-1,1))/rad),
        min(latitude+omega/rad,asin(clamp(max(...z)+1e-9,-1,1))/rad)];
    }
    return {identified,latitude,heading,bearing,interval,declination:measured,span:span/rad,
      times:Hs.map(q=>mod(q*4/rad+720,1440)),residual:max(...dec.map(d=>abs(d-measured)))};
  }
  function aim(site,time,x,y,height=40,mark=.4,angular=.02){
    checks([time,x,y,height,mark,angular]);
    const s=sun(validateSite(site),time);
    const r=hypot(x,y),e=s.el*rad;
    if(!(height>0&&height<=10000&&mark>=0&&mark<height&&angular>=0&&angular<=10&&s.el>=10&&r>mark&&cos(e)>sin(rad*angular)))
      throw Error('Use a measurable shadow with the Sun away from zenith and above 10°.');
    return {heading:mod(atan2(-x,-y)/rad-s.az,360),expected:height/tan(e),actual:r,
      bearing:(asin(mark/r)+asin(sin(angular*rad)/cos(e)))/rad};
  }
  function knots(site,day,h){
    const decl=celestial(noon(site,day))[1],p=site.lat*rad;
    function point(H,d){
      const m=cos(p)*cos(d)*cos(H)+sin(p)*sin(d);
      if(m<.08)return null;
      return [h*cos(d)*sin(H)/m,h*(sin(p)*cos(d)*cos(H)-cos(p)*sin(d))/m];
    }
    return {arc:seq(361,j=>point((j/2-90)*rad,decl)),
            marks:seq(11,j=>point((j-5)*15*rad,decl)),
            hours:seq(25,j=>seq(95,k=>point((j-12)*7.5*rad,(k*.5-23.5)*rad)))};
  }
  function paper(site,day,h,blank=false){
    const draw=knots(site,day,h);
    if(!Number.isFinite(h)||h<10||h>100)throw Error('Use a post height of 10–100 mm for this sheet.');
    let s='<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210">'+
      '<defs><clipPath id="plot"><rect x="13" y="25" width="200" height="160"/></clipPath></defs>'+
      '<rect width="297" height="210" fill="#fff"/><g font-family="sans-serif" font-size="3" fill="#153736">';
    const label=(x,y,t,size=3,col='#153736',align='start')=>{s+='<text x="'+x+'" y="'+y+'" font-size="'+size+'" fill="'+col+'" text-anchor="'+align+'">'+t+'</text>';};
    label(13,15,'Sunpost   /   '+(blank?'Shadow survey':'Solar clock'),6.5);
    label(213,15,blank?'Ordered marks in millimetres':day+'   /   '+site.lat.toFixed(3)+'°, '+site.lon.toFixed(3)+'°',3,'#38635a','end');
    for(let j=-100;j<=100;j+=blank?1:5){
      const style=' stroke="'+(j===0?'#43635d':j%10?'#e0e9e6':'#bccbc7')+'" stroke-width="'+(j%10?.07:.15)+'"/>';
      s+='<path d="M'+(113+j)+' 25v160"'+style;
      if(abs(j)<=80)s+='<path d="M13 '+(105-j)+'h200"'+style;
      if(!(j%20)){label(113+j,190,j,2.5,'#38635a','middle');if(abs(j)<=80)label(11,106-j,j,2.5,'#38635a','end');}
    }
    s+='<g clip-path="url(#plot)">';
    const path=(a,col,width)=>{let old=null,line='';
      for(const p of a){if(p){line+=(old&&norm([p[0]-old[0],p[1]-old[1]])<50?'L':'M')+(113+p[0]).toFixed(3)+' '+(105-p[1]).toFixed(3);}old=p;}
      s+='<path d="'+line+'" stroke="'+col+'" stroke-width="'+width+'" fill="none"/>';};
    if(!blank){
      draw.hours.forEach((r,j)=>path(r,'#00747b',j%2?.12:.24));
      path(draw.arc,'#c3451c',.36);
      let used=[[0,0]];
      draw.marks.forEach((p,i)=>{
        if(!p||abs(p[0])>96||abs(p[1])>76||used.some(v=>norm(p.map((x,k)=>x-v[k]))<7))return;
        used.push(p);
        s+='<circle cx="'+(113+p[0])+'" cy="'+(105-p[1])+'" r="2.6" fill="#fff"/>';
        label(113+p[0],106-p[1],pad(i+7),2.6,'#ad340c','middle');
      });
    }
    s+='</g><path d="M110 105h6M113 102v6M13 198h50M13 197v2M63 197v2" stroke="#163632" stroke-width=".35"/>';
    label(66,199,'50 mm   /   Print A4 at 100%');
    label(222,31,(blank?'+Y toward the top':'+Y toward true north'),4);
    label(222,42,'Post height   '+h+' mm',3.7);
    const guide=blank?['Keep the paper level and fixed.','Place a vertical post on the cross.','Mark its shadow tip in order over','several hours of the same day.','Use +x right and +y upward.','Enter the pairs in Fieldbook.']:
      ['Set the paper level. Put a vertical','post on the cross. Read the tip of','the shadow. Teal lines mark solar','hours and half hours. Orange','follows the selected date.','Wall time can differ.'];
    guide.forEach((t,i)=>label(222,55+5.5*i,t));
    if(!blank){
      label(222,103,'Solar     Local time',3.7);
      const mid=noon(site,day);
      for(let j=0;j<5;j++){
        const d=parts(utc(site,mid,(j-2)*60),site.zone);
        label(222,113+j*7,(10+j)+'          '+d.time+(d.date!==day?'  *':''));
      }
      label(222,154,'* Different local date',2.8);
    }else{
      for(let j=0;j<7;j++)label(222,106+j*9,(j+1)+'      ___________    ___________');
    }
    label(222,175,'Read only the shadow. Never',3,'#b33811');label(222,180,'look toward the Sun.',3,'#b33811');
    return s+'</g></svg>\n';
  }
  return {W,H,N,M,K,C,seq,trial,validateSite,dayUTC,add,track,project,noon,utc,wall,angle,parts,
    clock,schedule,calendar,expose,hitAt,art,restore,codeSVG,kit,witness,survey,aim,paper,knots,
    celestial,sun,archive,bytes,transmit};
}
