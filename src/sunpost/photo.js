/* Recover linear cell averages from the active quadrilateral, without
   sampling the desired image values. Coordinates are pixel edges. */
function measureFrame(image,corners,w,h,linear=false,side=48){
  const {width,height,data}=image;
  const require=(ok,s)=>{if(!ok)throw Error(s);};
  require(corners.length===4&&corners.every(p=>p.length===2&&p.every(Number.isFinite)&&p[0]>=0&&p[1]>=0&&p[0]<=width&&p[1]<=height),
    'Mark four corners inside the photograph.');
  const edges=corners.map(([x,y],i)=>[corners[(i+1)%4][0]-x,corners[(i+1)%4][1]-y]);
  edges.forEach(([a,b],i)=>{
    const [c,d]=edges[(i+1)%4];
    require(a*d-b*c>0&&Math.hypot(a,b)>=8*(i%2?h:w),'Check the clockwise corner order and use at least 8 image pixels per cell.');
  });
  const mat=[];
  [[0,0],[w,0],[w,h],[0,h]].forEach(([x,y],i)=>{
    const [u,v]=corners[i];
    mat.push([x,y,1,0,0,0,-u*x,-u*y,u],[0,0,0,x,y,1,-v*x,-v*y,v]);
  });
  for(let j=0;j<8;j++){
    let k=j;
    for(let i=j+1;i<8;i++)if(Math.abs(mat[i][j])>Math.abs(mat[k][j]))k=i;
    [mat[j],mat[k]]=[mat[k],mat[j]];
    const pivot=mat[j][j];
    require(Math.abs(pivot)>1e-12,'The four-point transform is singular.');
    for(let m=j;m<9;m++)mat[j][m]/=pivot;
    for(let i=0;i<8;i++)if(i!==j){
      const a=mat[i][j];for(let m=j;m<9;m++)mat[i][m]-=a*mat[j][m];
    }
  }
  const [a,b,c,d,e,f,g,k]=mat.map(row=>row[8]);
  const lut=Array.from({length:256},(_,i)=>{
    const u=i/255;return linear?u:u<=.04045?u/12.92:((u+.055)/1.055)**2.4;
  });
  const pix=new Float64Array(width*height);
  for(let i=0;i<pix.length;i++){
    require(data[4*i+3]===255,'Choose an opaque screen photograph.');
    pix[i]=.2126*lut[data[4*i]]+.7152*lut[data[4*i+1]]+.0722*lut[data[4*i+2]];
  }
  let clips=0;
  const levels=Array(w*h).fill(0);
  for(let j=0;j<h*side;j++){
    const y=(j+.5)/side;
    for(let i=0;i<w*side;i++){
      const x=(i+.5)/side,den=g*x+k*y+1;
      require(den>0,'The transform crosses a singularity.');
      const u=Math.max(0,Math.min(width-1,(a*x+b*y+c)/den-.5)),v=Math.max(0,Math.min(height-1,(d*x+e*y+f)/den-.5));
      const l=Math.floor(u),t=Math.floor(v),r=Math.min(l+1,width-1),bottom=Math.min(t+1,height-1);
      const aa=u-l,bb=v-t,near=pix[Math.round(v)*width+Math.round(u)];
      if(near<1e-10||near>1-1e-10)clips++;
      levels[Math.floor(j/side)*w+Math.floor(i/side)]+=((1-aa)*pix[t*width+l]+aa*pix[t*width+r])*(1-bb)+
        ((1-aa)*pix[bottom*width+l]+aa*pix[bottom*width+r])*bb;
    }
  }
  return {levels:levels.map(v=>v/(side*side)),clip:clips/(side*side*w*h)};
}
