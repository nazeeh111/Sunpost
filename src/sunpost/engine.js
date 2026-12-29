/* Offline, dependency-free plate readout. See docs/optics.md. */
const P=D.plate,M=P.cells,N=M*M,[W,H]=D.size,rad=Math.PI/180,pi=Math.PI;
const {sin,cos,sqrt,abs,tan,atan2,asin,hypot}=Math;
const mod=(x,m)=>((x%m)+m)%m;
const clip=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
const bits=Uint8Array.from(atob(D.patterns),c=>c.charCodeAt(0));
const patterns=[],area=new Float64Array(D.count);
for(let i=0;i<D.count;i++){
  const a=[];
  for(let j=0;j<N;j++){
    const n=i*N+j;
    if((bits[n>>3]>>(n&7))&1)a.push(j);
  }
  patterns.push(new Uint32Array(a));area[i]=a.length/N;
}

// Integrated tile gain remains double precision. The inspection map averages
// each output patch before conversion to float32 in the Python exporter.
const WELL=D.mix||null, gain=WELL?Float64Array.from(WELL.gain):null;
const meanGain=WELL?gain.reduce((a,b)=>a+b,0)/N:1;
const wellArea=WELL?patterns.map(a=>a.reduce((s,k)=>s+gain[k],0)/N):area;
let zoomMatrix=null;
function zoomWeights(){
  if(!zoomMatrix){
    const buffer=Uint8Array.from(atob(WELL.detail),c=>c.charCodeAt(0)).buffer;
    const reader=new DataView(buffer);
    zoomMatrix=Float32Array.from({length:reader.byteLength/4},(_,i)=>reader.getFloat32(4*i,true));
  }
  return zoomMatrix;
}

function sun(site,ms){
  const d=(ms-946728000000)/86400000,t=(d+69/86400)/36525;
  const L=mod(280.46646+t*(36000.76983+.0003032*t),360);
  const a=rad*(357.52911+t*(35999.05029-.0001537*t));
  const e=.016708634-t*(.000042037+.0000001267*t);
  const C=(1.914602-t*(.004817+.000014*t))*sin(a)+(.019993-.000101*t)*sin(2*a)+.000289*sin(3*a);
  const r=1.000001018*(1-e*e)/(1+e*cos(a+rad*C));
  const omega=rad*(125.04-1934.136*t),nut=-.00478*sin(omega);
  const la=rad*(L+C-.00569+nut);
  const eps=rad*(23+(26+(21.448-t*(46.815+t*(.00059-.001813*t)))/60)/60+.00256*cos(omega));
  const ra=atan2(cos(eps)*sin(la),cos(la)),dec=asin(sin(eps)*sin(la));
  const gst=mod(280.46061837+360.98564736629*d+.000387933*t*t-t**3/38710000+nut*cos(eps),360);
  const phi=site.lat*rad,h=(gst+site.lon)*rad-ra;
  const x=-cos(dec)*sin(h),y=cos(phi)*sin(dec)-sin(phi)*cos(dec)*cos(h);
  const z=sin(phi)*sin(dec)+cos(phi)*cos(dec)*cos(h)-sin(rad*8.794/3600)/r;
  const az=mod(atan2(x,y)/rad,360),el=atan2(z,hypot(x,y))/rad;
  const refr=el>-.83?Math.max(0,(site.pressure/1010)*(283/(273+site.temperature))*1.02/(60*tan(rad*(el+10.3/(el+5.11))))):0;
  const E=(el+refr)*rad,A=az*rad;
  const U=[sin(A)*cos(E),cos(A)*cos(E),sin(E)];
  const [a1,b1,mu]=D.basis.map(r=>r[0]*U[0]+r[1]*U[1]+r[2]*U[2]);
  return {az,el:el+refr,radius:.266563/r,mu,q:[-a1/Math.max(mu,1e-10),-b1/Math.max(mu,1e-10)]};
}

function jinc(x){
  // 2 J1(x)/x by a convergent series, then the large-x expansion.
  if(x<14){
    let v=1,s=1,u=-x*x/4;
    for(let k=1;k<40;k++){v*=u/(k*(k+1));s+=v;if(abs(v)<1e-14)break}
    return s;
  }
  const ph=x-.75*pi,u=1/(8*x);
  return 2*sqrt(2/(pi*x))/x*(cos(ph)*(1+7.5*u*u-3*5*21*45*u**4/24)
                   -sin(ph)*(3*u-3*5*21*u**3/6));
}
const sinc=x=>x===0?1:sin(pi*x)/(pi*x);
const CT=new Float64Array(N),ST=new Float64Array(N);
for(let i=0;i<M;i++)for(let j=0;j<M;j++){
  CT[i*M+j]=cos(2*pi*i*j/M);ST[i*M+j]=sin(2*pi*i*j/M);
}
function kernel(s,dx=0,dy=0,os=3){
  const [a,b]=s.q,p=P.pitch,w=P.aperture,z=P.gap,A=z/s.mu;
  const ax=(mod(p/2+z*a+P.offset[0]+dx,p)/p-.5/M);
  const ay=(mod(p/2+z*b+P.offset[1]+dy,p)/p-.5/M);
  const u=new Float64Array(N),v=new Float64Array(N);
  const n=M*os;
  const sx=[],sy=[];
  for(let j=0;j<n;j++){
    const k=j*2<n?j:j-n;
    sx.push(k);sy.push(sinc(k/M));
  }
  const wavelengths=[[.00046,.08],[.00055,.67],[.00062,.25]];
  for(let j=0;j<n;j++){
    const l=sx[j],fy=l/p,yrow=mod(l,M)*M;
    for(let i=0;i<n;i++){
      const k=sx[i],fx=k/p,d=fx*a+fy*b,ix=yrow+mod(k,M);
      const da=A*abs(fx+a*d),db=A*abs(fy+b*d);
      const source=2*pi*s.radius*rad*A*sqrt(fx*fx+fy*fy+d*d);
      let total=0;
      for(let c=0;c<3;c++){
        const pair=wavelengths[c],wi=w-pair[0]*da,hi=w-pair[0]*db;
        if(wi>0&&hi>0)total+=pair[1]*wi*hi*sinc(wi*fx)*sinc(hi*fy)/(w*w);
      }
      const amp=total*jinc(source)*sy[i]*sy[j],phase=-2*pi*(ax*k+ay*l);
      u[ix]+=amp*cos(phase);v[ix]+=amp*sin(phase);
    }
  }
  // Separable inverse transform of the folded complex spectrum.
  const re=new Float64Array(N),im=new Float64Array(N),K=new Float64Array(N);
  for(let y=0;y<M;y++)for(let x=0;x<M;x++){
    const at=y*M+x;
    let r=0,t=0;
    for(let k=0;k<M;k++){
      const b=y*M+k,c=x*M+k;
      r+=u[b]*CT[c]-v[b]*ST[c];
      t+=u[b]*ST[c]+v[b]*CT[c];
    }
    re[at]=r;im[at]=t;
  }
  let energy=0;
  for(let y=0;y<M;y++)for(let x=0;x<M;x++){
    const at=y*M+x;
    let r=0;
    for(let k=0;k<M;k++)r+=re[k*M+x]*CT[y*M+k]-im[k*M+x]*ST[y*M+k];
    K[at]=Math.max(0,r);energy+=K[at];
  }
  for(let i=0;i<N;i++)K[i]/=energy;
  return K;
}

function project(site,ms,controls,os=3){
  const {dx,dy,sky,room,direct,cloudy}=controls,s=sun(site,ms);
  const reasons={night:'Below the horizon',behind:'Behind the aperture sheet',edge:'Beyond the padded film',low:'Outside the angular model',time:'Outside 1901–2099'};
  let state=null;
  const year=new Date(ms).getUTCFullYear();
  if(year<1901||year>2099)state='time';
  else if(s.el<=0)state='night';
  else if(s.mu<=0)state='behind';
  else if(s.q.some((q,i)=>abs(q*P.gap+P.offset[i]+(i?dy:dx))>(D.pad[i]-.5)*P.pitch))state='edge';
  else if(s.el<D.minEl||s.mu<cos(D.maxInc*rad))state='low';
  const phase=s.q.map((q,i)=>mod(q*P.gap+P.offset[i]+(i?dy:dx)+P.pitch/2,P.pitch));
  const K=state?new Float64Array(N):kernel(s,dx,dy,os);
  const T=new Float64Array(D.count),Y=new Float64Array(W*H);
  const l=D.light,v=state?0:direct*s.mu,f=(P.aperture/P.pitch)**2;
  const B=10**(-l.optical_density),d=l.clear-B;
  const eps=state==='night'?0:sky;
  const roomLight=room*l.reflect/pi;
  const mixing=Boolean(WELL&&controls.mixed);
  const active=mixing?meanGain:1;
  const eta=mixing?K.reduce((acc,x,k)=>acc+x*gain[k],0):1;
  let high=0,low=Number.POSITIVE_INFINITY;
  for(let i=0;i<D.count;i++){
    const a=patterns[i];
    let acc=0;
    for(let h=0;h<a.length;h++)acc+=K[a[h]]*(mixing?gain[a[h]]:1);
    T[i]=eta>0?acc/eta:0;
  }
  for(let i=0;i<Y.length;i++){
    const n=D.index[i],spread=B*active+d*(mixing?wellArea[n]:area[n]);
    let back=eps*(B+f*d)*spread*l.transmit/pi;
    if(cloudy&&D.cloud&&D.cloud.diffuse_lux>0){
      const c=D.cloud;
      back=(c.luminance[Math.floor(i/W)][i%W]-c.viewer_lux*l.reflect/pi)*eps/c.diffuse_lux;
    }
    Y[i]=roomLight+back+v*l.transmit/pi*(B*spread+f*d*eta*(B+d*T[n]));
    high=Math.max(high,Y[i]);low=Math.min(low,Y[i]);
  }
  return {s,ms,K,phase,T,Y,high,low,state,mixing,eta,notice:reasons[state]||''};
}

// Actual contact flux from the displayed pixel. Under the finite sky preset,
// only pixel averages are stored, so do not invent a subpixel map for it.
function detail(e,index,controls){
  if(e.state||controls.cloudy&&D.cloud)return null;
  const l=D.light,f=(P.aperture/P.pitch)**2;
  const b=10**(-l.optical_density),d=l.clear-b;
  const beam=controls.direct*e.s.mu,sky=controls.sky*(b+f*d);
  const n=D.index[index],room=l.reflect*controls.room/pi;
  const input=new Float64Array(N);
  for(let i=0;i<N;i++){
    const j=n*N+i,clear=(bits[j>>3]>>(j&7))&1;
    input[i]=l.transmit*(b+d*clear)*(beam*(b+f*d*N*e.K[i])+sky)/pi;
  }
  let output=null,wellMean=0;
  if(WELL){
    const r=WELL.model.rim,inside=M-2*r,weights=zoomWeights();
    output=new Float64Array(WELL.bins**2);
    let t=0;
    for(let k=0;k<output.length;k++){
      let level=0;
      for(let y=r;y<M-r;y++)for(let x=r;x<M-r;x++){
        level+=input[y*M+x]*weights[t++];
      }
      output[k]=level;
    }
    wellMean=output.reduce((a,b)=>a+b,0)/output.length*inside**2/N;
  }
  return {input,output,room,mean:input.reduce((a,b)=>a+b,0)/N,wellMean};
}
