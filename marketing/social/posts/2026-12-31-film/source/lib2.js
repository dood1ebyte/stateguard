const {createCanvas,GlobalFonts,Path2D}=require('@napi-rs/canvas');
const path=require('path');const F=path.join(__dirname,'../fonts/');
GlobalFonts.registerFromPath(F+'HostGrotesk.ttf','Host');
GlobalFonts.registerFromPath(F+'GeistMono.ttf','GMono');
GlobalFonts.registerFromPath('/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf','InterD');
const W=1080,H=1920;
const C={ink:'#0A0A12',mist:'#E9E7F5',violet:'#8B7CF6',deep:'#5B47E0',teal:'#47D6C4',tealD:'#0A7C70',orange:'#FF6A2B',white:'#FFFFFF',soft:'#5F5C74',softD:'#A9A6BD',line:'#C3BEDD'};
const clamp=(v,a=0,b=1)=>v<a?a:v>b?b:v, lerp=(a,b,p)=>a+(b-a)*p;
const pr=(t,a,b)=>clamp((t-a)/(b-a));
const E={
 lin:p=>p, outExpo:p=>p>=1?1:1-Math.pow(2,-10*p), inExpo:p=>p<=0?0:Math.pow(2,10*(p-1)),
 inOut:p=>p<.5?16*p**5:1-Math.pow(-2*p+2,5)/2, inOutC:p=>p<.5?4*p**3:1-Math.pow(-2*p+2,3)/2,
 outCubic:p=>1-Math.pow(1-p,3), inCubic:p=>p**3, outQuint:p=>1-Math.pow(1-p,5),
 outBack:p=>{const c=1.4;return 1+(c+1)*Math.pow(p-1,3)+c*Math.pow(p-1,2)},
};
const ez=(t,a,b,e='outExpo')=>E[e](pr(t,a,b));
// damped wobble after a hit at t0
const hit=(t,t0,amp,f=9,d=9)=>t<t0?0:amp*Math.exp(-(t-t0)*d)*Math.sin((t-t0)*f*2*Math.PI);
const hx=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16));
const mixc=(a,b,p)=>{const x=hx(a),y=hx(b);return '#'+x.map((v,i)=>Math.round(lerp(v,y[i],clamp(p))).toString(16).padStart(2,'0')).join('')};
const rgba=(h,a)=>{const v=hx(h);return `rgba(${v[0]},${v[1]},${v[2]},${a})`};
function rr(x,X,Y,w,h,r){x.beginPath();x.roundRect(X,Y,w,h,Math.max(0,Math.min(r,w/2,h/2)))}
function font(x,size,weight=500,fam='Host',ls=null){x.font=`${weight} ${size}px ${fam}`;x.letterSpacing=(ls===null?(fam==='GMono'?-.02:-.032)*size:ls)+'px'}
function meas(x,s){return x.measureText(s).width}
function txt(x,s,X,Y,o={}){font(x,o.size||48,o.weight||500,o.fam||'Host',o.ls===undefined?null:o.ls);x.fillStyle=o.color||C.ink;x.textAlign='left';x.textBaseline=o.base||'alphabetic';
 const w=meas(x,s);let px=X;if(o.align==='center')px=X-w/2;if(o.align==='right')px=X-w;const ga=x.globalAlpha;if(o.a!==undefined)x.globalAlpha=ga*clamp(o.a);if(x.globalAlpha>0.002)x.fillText(s,px,Y);x.globalAlpha=ga;return w}
// words slide up from behind a line, one after another. t1 = leave
function say(x,s,X,Y,t,t0,o={}){const size=o.size||110;const F=()=>font(x,size,o.weight||600,o.fam||'Host');F();const words=s.split(' ');const sp=meas(x,' ');const ws=words.map(w=>meas(x,w));const tot=ws.reduce((a,b)=>a+b,0)+sp*(words.length-1);
 let px=o.align==='center'?X-tot/2:X;const st=o.st===undefined?.05:o.st;
 words.forEach((w,i)=>{const at=o.at?o.at[i]:t0+i*st;const p=E.outExpo(pr(t,at,at+(o.dur||.55)));let dy=(1-p)*size*1.2;if(o.t1!==undefined&&t>o.t1)dy-=E.inCubic(pr(t,o.t1+i*.015,o.t1+.2+i*.015))*size*1.25;
  if(p>0&&dy>-size*1.2){x.save();x.beginPath();x.rect(px-size*.2,Y-size*.98,ws[i]+size*.4,size*1.3);x.clip();F();x.fillStyle=(o.colors&&o.colors[i])||o.color||C.ink;x.textAlign='left';x.textBaseline='alphabetic';x.fillText(w,px,Y+dy);x.restore()}
  px+=ws[i]+sp});return tot}
const lines=(x,arr,X,Y,lh,t,t0,o={})=>arr.forEach((l,i)=>say(x,l,X,Y+i*lh,t,t0+i*(o.ld===undefined?.12:o.ld),o));
/* ---- real footage: frames are read when first needed ---- */
const {Image}=require('@napi-rs/canvas'),fs=require('fs');const FD=path.join(__dirname,'../foot/');
const FPS={shock:30,smile:30,cust:23.976,puzzled:24,coder:23.976,wow:23.976,wow2:23.976,party:25,happy:23.976,port:29.97};const cache=new Map(),N={};const missing=new Set();
function foot(x,key,lt,X,Y,w,h,o={}){if(!N[key])N[key]=fs.readdirSync(FD+key).length;const i=clamp(Math.floor(lt*FPS[key]+1e-6),0,N[key]-1);const f=FD+key+'/f'+String(i).padStart(4,'0')+'.jpg';const im=cache.get(f);if(!im){missing.add(f);return}
 cache.delete(f);cache.set(f,im);const z=Math.max(w/im.width,h/im.height)*(o.zoom||1);const sw=w/z,sh=h/z;const fx=clamp((o.fx===undefined?.5:o.fx)*im.width-sw/2,0,im.width-sw),fy=clamp((o.fy===undefined?.5:o.fy)*im.height-sh/2,0,im.height-sh);
 x.save();if(o.r){rr(x,X,Y,w,h+(o.bleed?o.r*2:0),o.r);x.clip()}x.imageSmoothingEnabled=true;x.imageSmoothingQuality='high';x.drawImage(im,fx,fy,sw,sh,X,Y,w,h);x.restore()}
async function load(){for(const f of [...missing]){const {loadImage}=require('@napi-rs/canvas');cache.set(f,await loadImage(f))}missing.clear();while(cache.size>14)cache.delete(cache.keys().next().value)}
function pillGrad(x,l,r){const g=x.createLinearGradient(l,0,r,0);g.addColorStop(0,C.teal);g.addColorStop(1,C.violet);return g}
// the refund: centre X,Y
function pill(x,X,Y,w,h,o={}){x.save();x.translate(X,Y);if(o.rot)x.rotate(o.rot);x.scale(o.sx||1,o.sy||1);const ga=x.globalAlpha;if(o.a!==undefined)x.globalAlpha=ga*o.a;
 if(o.glow){const g=x.createRadialGradient(0,0,h*.3,0,0,w*.95);g.addColorStop(0,rgba(o.glowc||C.violet,.55*o.glow));g.addColorStop(1,rgba(o.glowc||C.violet,0));x.fillStyle=g;x.fillRect(-w,-w,w*2,w*2)}
 rr(x,-w/2,-h/2,w,h,o.r===undefined?h/2:o.r);x.fillStyle=o.fill||pillGrad(x,-w/2,w/2);x.fill();
 if(o.stroke){x.lineWidth=o.lw||4;x.strokeStyle=o.stroke;x.stroke()}
 if(o.label&&o.la!==0){txt(x,o.label,0,(o.ls||h*.36)*.36,{size:o.ls||h*.36,weight:600,align:'center',color:o.lc||C.ink,a:o.la===undefined?1:o.la})}
 x.globalAlpha=ga;x.restore()}
// logo ring: centre X,Y; s = px per logo unit; rot = direction of the opening (0 = right); sweep 0..1 how much is drawn
const GAP=40.07*Math.PI/180;
function ring(x,X,Y,s,o={}){const sw=o.sweep===undefined?1:o.sweep;if(sw<=0)return;x.save();x.translate(X,Y);x.rotate(o.rot||0);if(o.sx)x.scale(o.sx,o.sy||1);x.lineCap='round';x.lineWidth=(o.lw||15)*s;x.strokeStyle=o.color||C.ink;
 const a0=GAP,a1=2*Math.PI-GAP,mid=Math.PI,half=(a1-a0)/2*sw;x.beginPath();x.arc(0,0,32*s,mid-half,mid+half);
 if(o.glow){x.save();x.shadowColor=rgba(o.glowc||C.teal,o.glow);x.shadowBlur=60;x.stroke();x.restore()}x.stroke();x.restore()}
const BAR={cx:25,w:42,h:14}; // logo bar relative to ring centre
function rnd(seed){let s=seed>>>0;return()=>{s=(s+0x6D2B79F5)|0;let t=Math.imul(s^(s>>>15),1|s);t=(t+Math.imul(t^(t>>>7),61|t))^t;return((t^(t>>>14))>>>0)/4294967296}}
function bg(x,c){x.fillStyle=c;x.fillRect(-100,-300,W+200,H+700)}
function light(x,cx,cy,r,c,a){const g=x.createRadialGradient(cx,cy,0,cx,cy,r);g.addColorStop(0,rgba(c,a));g.addColorStop(1,rgba(c,0));x.fillStyle=g;x.fillRect(-100,-300,W+200,H+700)}
module.exports={lines,foot,load,missing,createCanvas,Path2D,W,H,C,clamp,lerp,pr,E,ez,hit,mixc,rgba,rr,font,meas,txt,say,pill,pillGrad,ring,BAR,rnd,bg,light,GAP};
