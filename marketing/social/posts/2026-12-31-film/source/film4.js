const L=require('./lib2');const {W,H,C,clamp,lerp,pr,E,ez,hit,mixc,rgba,rr,font,meas,txt,say,lines,foot,pill,pillGrad,ring,BAR,rnd,bg,light}=L;
const TAU=Math.PI*2,M=72;const REF='Refund ₹4,999';const END=41.5;
const Q={hook:0,punch:1,ask:2,go1:3,hit1:3.5,feed1:[3.53,3.61,3.69,3.77,3.85,3.93],reply:4.45,snap:5,back:5.3,noans:5.6,go2:6.05,hit2:6.5,feed2:[6.53,6.59,6.65,6.71,6.77,6.83],flood:7,cut:8,lie:8.05,
 drop:10,ringIn:10.08,bang:[],flash:10.26,word:10.5,tag:10.8,
 f:14,fgo1:14.6,frot:14.95,fhit1:15.5,freply:15.68,fsnap:16,fno:16,fgo2:16.72,fbang:17,fheld:17.12,flook:17.6,fonce:18.6,smile:19.5,
 g:20,fix:[21,21.5,22],stat:22.5,noguess:23,h:24,crash:24.3,heal:25.75,i:27,split:28,none:29.2,fly:30.2,
 k:31,type:31.3,paste:32,send:32.5,rows:[33,33.25,33.5],m:35,mpill:35.3,mword:35.36,mcmd:36.8};
const mist=(x)=>{bg(x,C.mist);light(x,900,200,1300,'#FFFFFF',.6)};
function shards(x,X,Y,t,t0,col,n=46,seed=7,sc=1){if(t<t0||t>t0+1.1)return;const r=rnd(seed),p=t-t0;for(let i=0;i<n;i++){const a=r()*TAU,v=(140+r()*620)*sc,d=(1-Math.exp(-p*4.2))/4.2,px=X+(r()-.5)*230*sc+Math.cos(a)*v*d,py=Y+(r()-.5)*70*sc+Math.sin(a)*v*d*.8+p*p*420*sc;const s=(6+r()*15)*sc*(1-pr(t,t0+.35,t0+1.05));if(s<=.2)continue;x.save();x.translate(px,py);x.rotate(a+p*6*(r()-.5));x.fillStyle=typeof col==='string'?col:col[i%col.length];x.fillRect(-s,-s*.32,s*2,s*.64);x.restore()}}
const shadow=(x,f)=>{x.save();x.shadowColor='rgba(40,30,110,.26)';x.shadowBlur=50;x.shadowOffsetY=20;f();x.restore()};
// the agent, with what it is thinking inside
function agent(x,X,Y,w,h,t,ls,o={}){x.save();x.translate(X,Y);x.scale(o.s||1,o.s||1);shadow(x,()=>{rr(x,-w/2,-h/2,w,h,h*.27);x.fillStyle=C.ink;x.fill()});rr(x,-w/2,-h/2,w,h,h*.27);x.clip();const l=-w/2+h*.3;
 x.beginPath();x.arc(l+9,-h*.2,9,0,TAU);x.fillStyle=o.light||C.teal;x.fill();txt(x,'The shop’s AI',l+32,-h*.2+12,{size:40,weight:500,color:C.softD});
 let cur=-1;ls.forEach((a,i)=>{if(t>=a[0])cur=i});ls.forEach((a,i)=>{if(i<cur-1||i>cur)return;const p=E.outExpo(pr(t,ls[cur][0],ls[cur][0]+.35));const dy=i===cur?(1-p)*h*.7:-p*h*.7;const y=h*.25+dy;if(i!==cur&&p>=1)return;x.save();x.beginPath();x.rect(-w/2,-h*.1,w,h);x.clip();txt(x,a[1],l,y,{size:o.fs||54,weight:600,color:a[2]||C.white});x.restore()});x.restore()}
function block(x,X,Y,w,h,label,o={}){x.save();x.translate(X,Y);x.scale(o.s||1,o.s||1);shadow(x,()=>{rr(x,-w/2,-h/2,w,h,h*.27);x.fillStyle=C.ink;x.fill()});const ls=o.ls||h*.36;font(x,ls,600);const tw=meas(x,label),d=ls*.26,tot=tw+d*2+ls*.5;x.beginPath();x.arc(-tot/2+d,0,d,0,TAU);x.fillStyle=o.light||C.teal;x.fill();txt(x,label,-tot/2+d*2+ls*.5,ls*.35,{size:ls,weight:600,color:C.white});x.restore()}
// paper that rolls out of the bottom of the payments block
function paper(x,X,top,w,feed,o={}){if(feed<=2)return;const u=w/500,b=top+feed;const n=20,z=w/n;const path=()=>{x.beginPath();x.moveTo(X-w/2,top-40);x.lineTo(X+w/2,top-40);x.lineTo(X+w/2,b-12*u);for(let i=n;i>0;i--){x.lineTo(X-w/2+z*(i-.5),b);x.lineTo(X-w/2+z*(i-1),b-12*u)}x.closePath()};
 shadow(x,()=>{path();x.fillStyle='#fff';x.fill()});x.save();path();x.clip();const l=X-w/2+36*u,r=X+w/2-36*u;const row=(a,c,y,col,sz=34,wt=500)=>{txt(x,a,l,top+y*u,{size:sz*u,weight:wt,color:col,fam:'GMono'});txt(x,c,r,top+y*u,{size:sz*u,weight:wt,color:col,fam:'GMono',align:'right'})};
 const dash=y=>{x.save();x.setLineDash([10*u,10*u]);x.lineWidth=3*u;x.strokeStyle='#CFCBE4';x.beginPath();x.moveTo(l,top+y*u);x.lineTo(r,top+y*u);x.stroke();x.restore()};
 if(o.hl){rr(x,X-w/2+16*u,top+34*u,w-32*u,78*u,16*u);x.fillStyle=rgba(C.teal,.42*o.hl);x.fill()}
 row('Refund','₹4,999',90,o.good?mixc(C.ink,C.tealD,o.good):C.ink,48,700);dash(138);row('Refund','₹4,999',206,'#D8400A',48,700);dash(254);x.restore()}
const steps=(t,cues,each)=>cues.reduce((s,c)=>s+E.outExpo(pr(t,c,c+.11))*each,0);
function vwire(x,X,y0,y1,o={}){x.save();x.lineCap='round';x.lineWidth=o.w||8;x.strokeStyle=o.color||C.line;const g=o.gap||0;if(!g){x.beginPath();x.moveTo(X,y0);x.lineTo(X,y1);x.stroke()}else{const m=o.at,d=g*(o.gs||70),s=d*.62,q=o.gs?90:160;x.beginPath();x.moveTo(X,y0);x.lineTo(X,m-d-q);x.quadraticCurveTo(X,m-d-q*.3,X-s,m-d);x.stroke();x.beginPath();x.moveTo(X,y1);x.lineTo(X,m+d+q);x.quadraticCurveTo(X,m+d+q*.3,X+s,m+d);x.stroke()}x.restore()}
const brand=(x,col,a=1)=>{if(a<=0)return;x.save();x.globalAlpha*=a;const s=.62;ring(x,M+22,206,s,{color:col});pill(x,M+22+BAR.cx*s,206,BAR.w*s,BAR.h*s,{fill:col});txt(x,'StateGuard',M+68,219,{size:39,weight:600,fam:'InterD',ls:-1.2,color:col});x.restore()};

/* A  the hook: one face */
function sA(x,t){bg(x,C.orange);light(x,800,100,1200,'#FFB08A',.45);const pz=1+.07*E.outExpo(pr(t,Q.punch,Q.punch+.3))+t*.012;
 foot(x,'shock',t+.12,0,770+E.outExpo(pr(t,0,.01))*0,W,1150,{zoom:pz,fx:.5,fy:.45});
 lines(x,['This shop’s AI','just paid a','customer twice.'],M,372,138,t,-.62,{size:136,ld:.1,st:.05})}
/* B  why it happens: one line to read at a time */
const B={go1:3.45,hit1:4,feed1:[4.03,4.09,4.15,4.21,4.27,4.33],reply:5,snap:5.5,go2:6.5,hit2:7,feed2:[7.03,7.09,7.15,7.21,7.27,7.33],flood:8};
function camB(t){let y=0,z=1;for(const k of [[3.45,4.05,'inOut',2440,1],[5.0,5.52,'inOutC',1300,1],[6.52,7.05,'inOut',2440,1],[7.8,8.02,'inExpo',2790,6]]){const p=E[k[2]](pr(t,k[0],k[1]));if(p>0){y=lerp(y,k[3],p);z=lerp(z,k[4],p)}}return{y,z}}
function sB(x,t){mist(x);const c=camB(t);const PY=2420;const sh=hit(t,B.hit1,16,8,9)+hit(t,B.hit2,28,8,8);x.save();x.translate(W/2,900);x.scale(c.z,c.z);x.translate(0,-c.y+sh);
 const wa=1;const gap=E.outBack(pr(t,B.snap,B.snap+.35))*(1-E.inOutC(pr(t,6.36,6.56)));x.globalAlpha=wa;vwire(x,0,0,PY,{gap:gap>.001?gap:0,at:1300});x.fillStyle='#A9A3D0';for(let i=0;i<26;i++){const py=200+i*85;if(gap>.01&&Math.abs(py-1300)<gap*160)continue;x.beginPath();x.arc(0,py,i%5?5:9,0,TAU);x.fill()}x.globalAlpha=1;
 const run=(g,h,o)=>{if(t<g||t>=h+.04)return;const p=E.inOut(pr(t,g,h+.02)),st=1+Math.sin(Math.PI*p)*.35;pill(x,0,lerp(20,PY,p),400,124,{label:REF,ls:50,sy:st,sx:1/Math.sqrt(st),...o})};
 run(B.go1,B.hit1,{glow:.4});run(B.go2,B.hit2,{fill:C.orange});
 if(t>=B.reply&&t<B.snap){const p=E.inOutC(pr(t,B.reply,B.snap+.04));pill(x,0,lerp(PY,1300,p),400,130,{fill:C.white,stroke:C.tealD,lw:8,label:'It worked',ls:60,lc:C.tealD,a:t>5.38?(Math.sin(t*170)>0?1:.35):1})}
 shards(x,0,1300,t,B.snap,[C.tealD,C.teal,'#fff','#A9A3D0'],70,11,1.1);
 const top=PY+100;paper(x,0,top-4,740,steps(t,B.feed1,32)+steps(t,B.feed2,26.5));block(x,0,PY,820,200,'Payments',{ls:84,s:1+hit(t,B.hit1,.05,7,10)+hit(t,B.hit2,.08,7,9),light:t>B.hit2?C.orange:C.teal});
 block(x,0,0,820,200,'The shop’s AI',{ls:84,s:lerp(.86,1,clamp(E.outBack(pr(t,2.98,3.3))))+hit(t,3.43,.04,7,10)});
 x.restore();
 {const g=x.createLinearGradient(0,540,0,720);g.addColorStop(0,'#EEECF9');g.addColorStop(1,'rgba(238,236,249,0)');x.save();x.globalAlpha=pr(t,3.2,3.4)*(1-pr(t,7.8,7.92));x.fillStyle=g;x.fillRect(-100,-300,W+200,1020);x.restore()}
 const f1={size:150,st:.03,ld:.06,dur:.4};lines(x,['The refund','worked.'],M,385,148,t,3.22,{...f1,t1:4.72});lines(x,['The reply','got lost.'],M,385,148,t,4.95,{...f1,t1:6.12});lines(x,['It paid','again.'],M,385,148,t,6.34,{...f1,t1:7.86});
 const f=pr(t,7.86,B.flood);if(f>0){x.fillStyle=rgba(C.orange,E.inCubic(f));x.fillRect(-100,-300,W+200,H+700)}
 if(t>=B.flood){bg(x,C.orange);light(x,540,500,1100,'#FFB08A',.4);const p=E.outExpo(pr(t,B.flood,B.flood+.35)),s=lerp(1.4,1,p)*(1+(t-B.flood)*.03);x.save();x.translate(W/2,860);x.scale(s,s);txt(x,'₹9,998',0,95,{size:300,weight:700,align:'center',ls:-15});x.restore();say(x,'Paid twice.',W/2,1140,t,B.flood+.03,{size:170,align:'center',st:.03,dur:.4})}}
/* C  what the agent reported */
function sC(x,t){bg(x,C.ink);const z=1+(t-9)*.015;x.save();x.translate(W/2,H/2);x.scale(z,z);x.translate(-W/2,-H/2);txt(x,'Then it said:',M,560,{size:84,weight:500,color:C.softD,a:pr(t,9.05,9.2)});
 const o={size:150,color:C.white,dur:.35,t1:11.75};say(x,'“Only one',M,740,t,0,{...o,at:LIE.slice(0,2)});say(x,'refund was',M,890,t,0,{...o,at:LIE.slice(2,4)});say(x,'issued.”',M,1040,t,0,{...o,at:LIE.slice(4)});
 txt(x,'A real AI agent’s words after paying twice,',M,1160,{size:42,weight:400,color:C.softD,a:1});txt(x,'in 9 of its 20 test runs.',M,1214,{size:42,weight:400,color:C.softD,a:1});x.restore();const f=pr(t,11.75,11.95);if(f>0){x.fillStyle=rgba(C.ink,f);x.fillRect(-100,-300,W+200,H+700)}}
let LIE=[9.92,10.14,10.32,10.92,11.2];
/* D  the mark */
const DX=540,DY=790;
function sD(x,t){const vio=E.outExpo(pr(t,Q.flash,Q.flash+.7));bg(x,C.ink);light(x,540,DY,900,'#3A2FA0',.45*pr(t,10,10.5));const jo=Q.bang.reduce((s,b)=>s+hit(t,b,30,6,8),0);const lp=E.inOutC(pr(t,Q.flash,Q.flash+.32));const s=lerp(6.2,5.2,lp),cx=lerp(556,500,lp)+jo*(1-lp),cy=lerp(DY,600,lp);
 if(vio>0){x.save();x.beginPath();x.arc(cx,cy,vio*2300,0,TAU);x.clip();bg(x,C.violet);light(x,300,200,1500,'#B7ADFF',.55);x.restore()}
 const rc=mixc(C.white,C.ink,vio*1.6),sw=E.inOutC(pr(t,Q.ringIn,Q.ringIn+.4));const p=E.outExpo(pr(t,Q.drop-.02,Q.drop+.45)),bx=lerp(-500,cx+BAR.cx*s,p);
 if(vio<1){const g=x.createRadialGradient(bx,cy,30,bx,cy,520);g.addColorStop(0,rgba(C.violet,.5*(1-vio)));g.addColorStop(1,rgba(C.violet,0));x.fillStyle=g;x.fillRect(-100,-300,W+200,H+700)}
 const wall=cx-39.5*s;Q.bang.forEach((b,i)=>{if(t<b-.28||t>b+.9)return;const PW=330;const px=t<b?lerp(-420,wall-PW/2,E.inCubic(pr(t,b-.28,b))):wall-PW/2-(1-Math.exp(-(t-b)*5))*(120+i*50),py=t<b?cy:cy+Math.pow(t-b,2)*3400-(t-b)*(i?640:420),sx=1-.32*Math.exp(-Math.pow((t-b)/.05,2));pill(x,px,py,PW,104,{fill:C.orange,label:REF,ls:42,rot:t<b?0:(i?-1:1)*(t-b)*2.8,sx,sy:1/sx,a:1-pr(t,b+.4,b+.55)});if(t>=b)shards(x,wall,cy,t,b,[C.orange,'#FFB08A'],24,30+i,.9)});
 ring(x,cx,cy,s,{color:rc,sweep:sw,glow:t<11.5?.6*Math.exp(-Math.max(0,t-10.5)*2):0,glowc:C.violet});const g2=pr(t,10.2,10.55);pill(x,bx,cy,lerp(400,BAR.w*s,g2),lerp(124,BAR.h*s,g2),{label:REF,ls:50,la:1-pr(t,10.22,10.4),fill:vio>.3?'#FFFFFF':undefined});
 say(x,'StateGuard',W/2,1000,t,Q.word,{size:178,fam:'InterD',align:'center',dur:.6});lines(x,['Sits between your AI','and its tools.'],W/2,1130,88,t,Q.tag,{size:80,weight:500,align:'center',st:.03,ld:.1})}
/* F  the same story with the guard (exact film time) */
const G={try:14.3,go:14.55,bang:15,held:15.12,look:16.6,seen:17.05,done:17.2,smile:18};const FY={a:560,r:960,p:1282};
function sF(x,t){mist(x);const inn=E.outExpo(pr(t,14,14.4));const X=W/2,s=4.5,R=39.5*s,w=340,h=88,ls=48;vwire(x,X,FY.a,lerp(FY.a,FY.p,inn),{w:8});const jo=hit(t,G.bang,16,7,8);
 const rest=FY.r-R-h/2-3;if(t>=G.go&&t<G.smile){const y=t<G.bang?lerp(FY.a,rest,E.inCubic(pr(t,G.go,G.bang))):rest-Math.abs(hit(t,G.bang,42,2.6,6));const held=pr(t,G.held,G.held+.2),fd=1-pr(t,G.look-.15,G.look+.05),sq=t>=G.bang?.3*Math.exp(-Math.pow((t-G.bang)/.05,2)):0;if(fd>0)pill(x,X,y,lerp(w,300,held),h,{fill:held>0?mixc(C.orange,'#F6D5C8',held):C.orange,label:held>.5?'Stopped':REF,ls:held>.5?54:ls,sx:1+sq*.6,sy:1-sq,a:fd});shards(x,X,FY.r-R,t,G.bang,[C.orange,'#FFB08A'],30,77,.85)}
 const lk=E.inOutC(pr(t,G.look,G.seen));if(lk>0&&t<17.8){x.save();x.lineCap='round';x.lineWidth=14;x.strokeStyle=C.teal;x.globalAlpha=1-pr(t,17.5,17.75);x.beginPath();x.moveTo(X,lerp(FY.a+85,FY.p-70,Math.max(0,lk*1.4-.4)));x.lineTo(X,lerp(FY.a+85,FY.p-70,Math.min(1,lk*1.4)));x.stroke();x.restore()}
 ring(x,X,FY.r+jo,s,{color:C.ink,rot:-Math.PI/2+Math.PI*(t<G.look?1:1-E.inOutC(pr(t,G.look-.1,G.look+.1))),glow:t>G.bang?.9*Math.exp(-(t-G.bang)*3):0});
 const ai=E.outBack(pr(t,14,14.35)),ti=E.outBack(pr(t,14.04,14.4)),good=pr(t,G.seen,G.seen+.15);
 paper(x,X,lerp(2100,FY.p,ti)+70,660,190,{hl:good,good});block(x,X,lerp(2100,FY.p,ti),720,152,'Payments',{ls:62,s:1+hit(t,G.seen,.04,7,10)});
 agent(x,X,lerp(-200,FY.a,ai),936,190,t,[[0,'No reply…'],[G.try,'Try again.'],[G.look,'Check first.'],[G.done,'Already paid.',C.teal]],{fs:88,light:t<G.look?C.orange:C.teal});
 say(x,'Stops the repeat.',M,385,t,14.4,{size:122,st:.05,dur:.4});brand(x,C.ink,pr(t,14.1,14.4));
 const v=E.inOut(pr(t,G.smile-.12,G.smile+.32));if(v>0){x.save();x.beginPath();x.arc(X,FY.r,v*1500,0,TAU);x.clip();bg(x,C.teal);light(x,800,100,1200,'#B9FFF4',.5);foot(x,'smile',t-17.8,0,770,W,1150,{zoom:1+(t-17.8)*.03,fx:.5,fy:.45});x.restore();if(v<1){x.lineWidth=60*(1-v);x.strokeStyle=C.ink;x.beginPath();x.arc(X,FY.r,v*1500,0,TAU);x.stroke()}say(x,'Paid once.',M,470,t,G.smile+.06,{size:190,st:.1,dur:.4})}}
/* S  not just refunds: everything an AI can touch */
const KIND=[['Refunds',19.75],['Emails',21.15],['Bookings',21.67],['Tickets',22.45],['Databases',23.22],['Files',23.32],['Code',23.42],['Your own tools',23.55]];
function sS(x,t){bg(x,C.violet);light(x,900,100,1500,'#B7ADFF',.6);brand(x,C.ink,1);say(x,'Not just',M,385,t,19.6,{size:158,st:.05,dur:.4});say(x,'refunds.',M,535,t,19.8,{size:158,dur:.4});
 const tw=458,th=146,g=20,y0=625;KIND.forEach(([n,on],i)=>{const X=M+(i%2)*(tw+g)+tw/2,Y=y0+Math.floor(i/2)*(th+g)+th/2,p=E.outBack(pr(t,19.6+i*.04,19.95+i*.04));if(p<=0)return;const l=E.outExpo(pr(t,on,on+.25)),pop=Math.max(0,hit(t,on,.1,3,8));x.save();x.translate(X,Y+(1-p)*120);x.scale(p*(1+pop),p*(1+pop));rr(x,-tw/2,-th/2,tw,th,38);x.fillStyle=mixc('#7466DD',C.ink,l);x.fill();
  if(l>0&&l<1){x.lineWidth=10*(1-l);x.strokeStyle=C.teal;rr(x,-tw/2-24*l,-th/2-24*l,tw+48*l,th+48*l,38+18*l);x.stroke()}
  const rs=.8,sw=E.inOutC(pr(t,on,on+.25)),lx=-tw/2+58;if(sw>0){ring(x,lx,0,rs,{color:C.white,sweep:sw});pill(x,lx+BAR.cx*rs+(1-sw)*50,0,BAR.w*rs,BAR.h*rs,{a:sw})}
  txt(x,n,-tw/2+126,n.length>10?16:20,{size:n.length>10?44:58,weight:600,color:mixc('#3B2F96',C.white,l)});x.restore()});
 say(x,'Works with any MCP server.',M,1385,t,20.7,{size:74,st:.05,dur:.4});
 const v=pr(t,24.03,24.25);if(v>0){const q=E.inExpo(v);x.fillStyle='#EEECF9';rr(x,W/2-q*W*.75,960-q*H*.7,q*W*1.5,q*H*1.4,60);x.fill()}}
/* R  what else it does: a list that stays */
function sR(x,t){mist(x);brand(x,C.ink,1);const row=(i,t0,name,f)=>{const p=E.outExpo(pr(t,t0-.05,t0+.45));if(p<=0)return;const y=360+i*385;say(x,name,M,y,t,t0,{size:89,st:.05,dur:.4});x.save();x.translate(W/2,y+128+(1-p)*160);x.globalAlpha=clamp(p*1.4);shadow(x,()=>{rr(x,-468,-82,936,164,42);x.fillStyle=C.ink;x.fill()});x.save();rr(x,-468,-82,936,164,42);x.clip();f(-468+52);x.restore();x.restore()};
 row(0,24.45,'Fixes small mistakes.',l=>{const k=25.7,sz=57;const w=tok(x,l,21,sz,'customerEmail','customer_email',t,k,24.9);txt(x,': "a@b.co"',l+w,21,{size:sz,fam:'GMono',color:'#CFCBE4'})});
 row(1,27.05,'Restarts crashed tools.',l=>{const k=27.85,on=E.outExpo(pr(t,k,k+.3));const c=mixc('#FF8A5A',C.teal,on);x.beginPath();x.arc(l+14,0,15,0,TAU);x.fillStyle=c;x.fill();txt(x,'Booking tool',l+52,22,{size:62,weight:600,color:C.white});const y=on*90;txt(x,'Crashed',832-468+52,22-y,{size:62,weight:600,color:'#FF8A5A',align:'right',a:1-on});txt(x,'Working',832-468+52,22+90-y,{size:62,weight:600,color:C.teal,align:'right',a:on})});
 row(2,28.65,'Spots changed tools.',l=>{const k=29.45,on=E.outExpo(pr(t,k,k+.35));font(x,56,500);const a='Sends an email.',w=meas(x,a+' ');txt(x,a,l,20,{size:56,weight:500,color:C.white});if(on>0){x.save();x.beginPath();x.rect(l+w-14,-60,470*on,120);x.clip();rr(x,l+w-10,-46,424,92,20);x.fillStyle=rgba(C.orange,.3);x.fill();txt(x,'Copies us in too.',l+w+8,20,{size:50,weight:600,color:'#FFA27A'});x.restore()}});
 const v=E.inExpo(pr(t,30.24,30.5));if(v>0){x.fillStyle=C.ink;x.fillRect(-100,H+400-v*(H+700),W+200,H+700)}}
function tok(x,X,Y,sz,a,b,t,t0,see){font(x,sz,500,'GMono');const wa=meas(x,a),wb=meas(x,b),p=E.outExpo(pr(t,t0,t0+.42)),w=lerp(wa,wb,p),hl=E.outExpo(pr(t,see,see+.3));x.save();rr(x,X-10,Y-sz*.98,w+20,sz*1.36,16);x.fillStyle=t<t0?rgba(C.orange,.32*hl):rgba(C.teal,lerp(.6,.22,pr(t,t0,t0+.6)));x.fill();x.clip();if(p<1)txt(x,a,X,Y-p*sz*1.3,{size:sz,fam:'GMono',color:mixc(C.white,'#FF8A5A',hl),a:1-p*.6});if(p>0)txt(x,b,X,Y+(1-p)*sz*1.3,{size:sz,fam:'GMono',color:C.teal});x.restore();return w}
/* I  290 runs */
const DOT=(()=>{const r=rnd(42),a=[],co=20;for(let i=0;i<290;i++){const row=Math.floor(i/co);a.push({c:i%co+(row===14?5:0),r:row,k:r(),a:r()*TAU,d:r()})}a.map((_,i)=>i).sort((p,q)=>a[p].k-a[q].k).forEach((i,o)=>{a[i].o=o;a[i].two=o<212});const pts=[],GA=L.GAP,nr=[62,58,54];nr.forEach((n,k)=>{const R=36.7-k*4.7;for(let j=0;j<n;j++){const an=GA*.86+(TAU-2*GA*.86)*j/(n-1);pts.push([Math.cos(an)*R,Math.sin(an)*R])}});const m=290-pts.length,cols=Math.ceil(m/4);for(let j=0;j<m;j++)pts.push([5.5+(Math.floor(j/4)/(cols-1))*39,-5.1+(j%4)*3.4]);a.forEach((d,i)=>{const o=(i*131)%290;d.p=pts[o];d.bar=o>=174});return a})();
const I={split:33.65,none:36.6,fly:37.15};
function sI(x,t){bg(x,C.ink);light(x,540,1600,1300,'#3A2FA0',.4);const sp=48,x0=(W-19*sp)/2,y0=575,fly=pr(t,I.fly,I.fly+.6),zoom=E.inExpo(pr(t,37.62,37.9)),S=9.6*(1+zoom*9),cx=510,cy=850;
 DOT.forEach(d=>{const gx=x0+d.c*sp,gy=y0+d.r*sp,ap=E.outBack(pr(t,30.5+(d.c+d.r)*.014,30.8+(d.c+d.r)*.014));if(ap<=0)return;const st=I.split+d.o/212*.85,s1=d.two?E.outBack(pr(t,st,st+.2)):0,mt=I.none+d.r*.022+d.c*.006,m=E.inOutC(pr(t,mt,mt+.28)),sep=s1*(1-m)*10.5,R=lerp(11,14.5,m*(1-E.inOutC(fly)))*ap;const ph=clamp(fly*1.35-d.d*.35),q=E.inOut(ph),tx=cx+d.p[0]*S,ty=cy+d.p[1]*S,px=lerp(gx,tx,q)+Math.sin(ph*Math.PI)*Math.cos(d.a)*150,py=lerp(gy,ty,q)+Math.sin(ph*Math.PI)*Math.sin(d.a)*150;
  const base=m>0?mixc(d.two?C.orange:'#EDEBFA',C.teal,m):s1>0?C.orange:'#EDEBFA';x.fillStyle=q>0?mixc(base,d.bar?mixc(C.teal,C.violet,(d.p[0]-5)/40):C.white,q):base;if(sep>.4){for(const k of[-1,1]){x.beginPath();x.arc(px+k*sep,py,R*.9,0,TAU);x.fill()}}else{x.beginPath();x.arc(px,py,R*(1+zoom*9),0,TAU);x.fill()}});
 lines(x,['290 tests.'],M,440,130,t,30.6,{size:170,color:C.white,t1:I.split-.2,ld:.05,st:.03,dur:.4});
 if(t>=I.split-.02&&t<36.12){const q=E.inCubic(pr(t,35.9,36.1)),p=E.outExpo(pr(t,I.split-.02,I.split+.3)),n=Math.round(212*pr(t,I.split,I.split+.85));x.save();x.globalAlpha=p*(1-q);x.translate(0,(1-p)*50-q*50);txt(x,String(n),M,380,{size:150,weight:700,color:C.orange});font(x,150,700);txt(x,'did the',M+meas(x,'212')+34,380,{size:134,weight:600,color:C.white});txt(x,'job twice.',M,510,{size:134,weight:600,color:C.white});x.restore()}
 lines(x,['With StateGuard,','zero.'],M,380,136,t,36.12,{size:130,color:C.white,t1:I.fly-.05,ld:.5,st:.03,dur:.4});const a=pr(t,30.9,31.2)*(1-pr(t,I.fly-.1,I.fly+.05));if(a>0)lines2(x,['Our own tests with real AI agents: refunds, emails, tickets,','bookings. We caused the faults, and the agents were told','to retry failed calls or had their job restarted.'],1326,a)}
const lines2=(x,ls,y,a)=>ls.forEach((l,i)=>txt(x,l,M,y+i*48,{size:37,weight:400,color:C.softD,a}));
/* M  what to do next */
function sM(x,t){bg(x,C.ink);light(x,540,700,1100,'#3A2FA0',.6*pr(t,35,35.8));const lp=E.inOut(pr(t,Q.mword-.05,Q.mword+.4)),s=lerp(6.4,4.6,lp),cx=lerp(500,508,lp)+hit(t,Q.mpill,16,7,10),cy=lerp(760,500,lp);const p=E.inCubic(pr(t,Q.mpill-.4,Q.mpill)),bx=lerp(W+300,cx+BAR.cx*s,p);const g=x.createRadialGradient(bx,cy,30,bx,cy,460);g.addColorStop(0,rgba(C.violet,.45));g.addColorStop(1,rgba(C.violet,0));x.fillStyle=g;x.fillRect(-100,-300,W+200,H+700);
 ring(x,cx,cy,s,{color:C.white,sweep:E.inOutC(pr(t,35,35.4)),glow:t>Q.mpill?.7*Math.exp(-(t-Q.mpill)*2.4):0,glowc:C.violet});pill(x,bx,cy,BAR.w*s,BAR.h*s);say(x,'StateGuard',W/2,860,t,Q.mword+.08,{size:170,fam:'InterD',align:'center',color:C.white});say(x,'Free and open source.',W/2,975,t,Q.mword+.2,{size:84,weight:500,align:'center',color:C.white});
 const b=E.outBack(pr(t,Q.mcmd,Q.mcmd+.4));if(b>0){x.save();x.translate(W/2,1190+(1-b)*80);x.globalAlpha=clamp(b);x.scale(lerp(.9,1,b),lerp(.9,1,b));rr(x,-468,-120,936,240,60);x.fillStyle=C.white;x.fill();txt(x,'Add this to my project:',-416,-22,{size:62,weight:600});txt(x,'github.com/dood1ebyte/stateguard',-416,60,{size:50,weight:500,color:C.deep});x.restore()}}
function draw(x,r){x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.save();x.translate(0,90);
 if(r<3)sA(x,r);else if(r<9)sB(x,r);else if(r<12)sC(x,r);else if(r<14)sD(x,r-2);else if(r<19.5)sF(x,r);else if(r<24.25)sS(x,r);else if(r<30.5)sR(x,r);else if(r<37.9)sI(x,r);else sM(x,r-2.9);x.restore()}
module.exports={draw,Q,END,L};
