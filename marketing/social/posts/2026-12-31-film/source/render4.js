// node render.js from to out.mp4  (frames at 30 a second, blur by averaging in linear light)
const {createCanvas}=require('@napi-rs/canvas');const {draw,L}=require('./film4');const {spawn}=require('child_process');const [,,A,B,out]=process.argv;const FPS=30,W=1080,H=1920,SH=.62,P=W*H*4;
const sq=new Uint32Array(256);for(let i=0;i<256;i++)sq[i]=i*i;const NT=1<<20,noise=new Float32Array(NT);{let s=12345;for(let i=0;i<NT;i++){s=(s*1664525+1013904223)>>>0;const a=s/4294967296;s=(s*1664525+1013904223)>>>0;noise[i]=(a+s/4294967296-1)*1.5}}
(async()=>{const c=createCanvas(W,H),x=c.getContext('2d',{willReadFrequently:true});const ff=spawn('ffmpeg',['-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s',`${W}x${H}`,'-r',''+FPS,'-i','-','-vf','scale=out_color_matrix=bt709:out_range=tv','-c:v','libx264','-preset','veryfast','-crf','9','-pix_fmt','yuv420p','-threads','1',out],{stdio:['pipe','inherit','inherit']});
const shot=async t=>{draw(x,t);if(L.missing.size){await L.load();draw(x,t)}return x.getImageData(0,0,W,H).data};
const acc=new Uint32Array(P),o=Buffer.allocUnsafe(P);let hist={};
for(let f=+A;f<+B;f++){const t0=f/FPS,dt=SH/FPS;const a=await shot(t0),b=await shot(t0+dt*.999);let d=0,m=0;for(let i=1;i<P;i+=388){const q=Math.abs(a[i]-b[i]);if(q>6){d++}m++}const r=d/m;const n=r<.0004?2:r<.004?8:r<.02?16:28;hist[n]=(hist[n]||0)+1;
 if(n===2){for(let i=0;i<P;i++)acc[i]=sq[a[i]]+sq[b[i]]}else{for(let i=0;i<P;i++)acc[i]=sq[a[i]]+sq[b[i]];for(let k=1;k<n-1;k++){const s=await shot(t0+dt*k/(n-1));for(let i=0;i<P;i++)acc[i]+=sq[s[i]]}}
 let j=(f*7919*13)%NT;for(let i=0;i<P;i+=4){const z=noise[j];j=j+1===NT?0:j+1;for(let k=0;k<3;k++){const v=Math.sqrt(acc[i+k]/n)+z+.5;o[i+k]=v<0?0:v>255?255:v}o[i+3]=255}
 if(!ff.stdin.write(Buffer.from(o)))await new Promise(r=>ff.stdin.once('drain',r))}
ff.stdin.end();ff.on('close',c=>{console.log(out,JSON.stringify(hist));process.exit(c)})})();
