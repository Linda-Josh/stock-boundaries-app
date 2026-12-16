const COMPANIES=[["NVDA","Nvidia","Semiconductors","US"],["AMD","Advanced Micro Devices","Semiconductors","US"],["INTC","Intel","Semiconductors","US"],["TSM","Taiwan Semiconductor","Semiconductors","US"],
 ["AAPL","Apple","Technology","US"],["MSFT","Microsoft","Technology","US"],["GOOGL","Alphabet (Google)","Technology","US"],["META","Meta Platforms","Technology","US"],["AMZN","Amazon","Consumer","US"],
 ["TSLA","Tesla","Automotive","US"],["NFLX","Netflix","Media","US"],["JPM","JPMorgan Chase","Banks","US"],["BAC","Bank of America","Banks","US"],["XOM","Exxon Mobil","Energy","US"],
 ["JNJ","Johnson & Johnson","Healthcare","US"],["PFE","Pfizer","Healthcare","US"],["KO","Coca-Cola","Consumer","US"],["WMT","Walmart","Consumer","US"],["DIS","Disney","Media","US"],
 ["CHKP","Check Point Software","Technology","US"],["WIX","Wix.com","Technology","US"],["MNDY","monday.com","Technology","US"],["NICE","NICE Ltd","Technology","US"],
 ["TEVA.TA","Teva Pharmaceutical","Healthcare","TASE"],["LUMI.TA","Bank Leumi","Banks","TASE"],["POLI.TA","Bank Hapoalim","Banks","TASE"],["DSCT.TA","Israel Discount Bank","Banks","TASE"],
 ["ESLT.TA","Elbit Systems","Defense","TASE"],["ICL.TA","ICL Group","Materials","TASE"],["NVMI.TA","Nova","Semiconductors","TASE"],["TSEM.TA","Tower Semiconductor","Semiconductors","TASE"],
 ["BEZQ.TA","Bezeq","Telecom","TASE"],["ORL.TA","Bazan (Oil Refineries)","Energy","TASE"],
 ["CL=F","Crude oil (WTI)","Energy","Commodities"],["BZ=F","Crude oil (Brent)","Energy","Commodities"],["HO=F","Heating oil","Energy","Commodities"],["NG=F","Natural gas","Energy","Commodities"],
 ["CVX","Chevron","Energy","US"],["OXY","Occidental Petroleum","Energy","US"],["AZRG.TA","Azrieli Group","Real estate","TASE"],["DLEKG.TA","Delek Group","Energy","TASE"]];
const CO=Object.fromEntries(COMPANIES.map(c=>[c[0],{name:c[1],sector:c[2],ex:c[3]}]));
const TICKERS={"CL=F":{p:83.5,v:.28,trend:-.004,shocks:[["2026-12-01T15",3.6],["2026-12-03T15",-2.2],["2026-12-11T15",-4.6]]},"BZ=F":{p:91,v:.3,trend:-.004,shocks:[["2026-12-01T15",3.6],["2026-12-03T15",-2.2],["2026-12-11T15",-4.6]]},"HO=F":{p:2.9,v:.012,trend:0,shocks:[["2026-12-07T15",2.5],["2026-12-11T15",-3.5]]},NVDA:{p:170,v:.9,trend:.02,crash:true},AAPL:{p:230,v:.5,trend:.03},TSLA:{p:340,v:1.4,trend:-.01},"TEVA.TA":{p:6200,v:20,trend:1}};
// Real headlines (paraphrased) gathered on 13 Dec 2026. cat: company | world | weather. s = tone -1..1, imp = weight
const OIL_NEWS=[
 {d:"2026-12-11T20",out:["EnergyNow","Investing.com"],cat:"world",s:-.8,imp:3,src:"EnergyNow",url:"https://energynow.com/2026/12/closing-the-week-oil-prices-plunge-on-iran-peace-hopes-wti-and-brent-lose-more-than-7-for-the-week/",title:"Iran peace hopes sink oil: WTI and Brent each lose over 7% on the week (WTI $77.20, Brent $84.77)"},
 {d:"2026-12-10T12",out:["Equentis"],cat:"world",s:-.5,imp:1,src:"Equentis",url:"https://www.equentis.com/blog/oil-prices-tumble-over-6-in-a-week-5-factors-driving-the-decline-in-brent-and-wti/",title:"Selling pressure returns: Brent slips under $90 and WTI under $82"},
 {d:"2026-12-07T12",out:["WCAX"],cat:"weather",s:.4,imp:1,src:"WCAX",url:"https://www.wcax.com/2026/12/07/home-heating-bills-rise-temperatures-drop/?outputType=amp",title:"Temperatures drop in the US Northeast; heating oil prices climb as global diesel demand stays tight"},
 {d:"2026-12-04T21",out:["Oil Monitor"],cat:"world",s:-.4,imp:1,src:"Oil Monitor",url:"https://unbiasednews.substack.com/p/oil-monitor-weekly-summary-shipping",title:"Rising US supply erases most of the Hormuz-driven rally by Friday"},
 {d:"2026-12-02T12",out:["OilPrice.com","Bloomberg (cited)"],cat:"weather",s:-.4,imp:1,src:"OilPrice.com",url:"https://oilprice.com/Energy/Energy-General/El-Nio-Is-Spoiling-the-Party-for-Natural-Gas-Bulls.html",title:"El Niño keeps the eastern US warmer than normal into mid-December, cutting heating demand"},
 {d:"2026-12-01T15",out:["Oil Monitor","OilPrice.com","Investing.com"],cat:"world",s:.8,imp:3,src:"Oil Monitor",url:"https://unbiasednews.substack.com/p/oil-monitor-weekly-summary-shipping",title:"Tankers hit mines leaving the Strait of Hormuz; WTI jumps 4.9% to $86.41"},
 {d:"2026-11-30T12",out:["Oil & Gas Journal","Reuters / Al-Monitor","News On AIR","Proactive Investors","Zawya","The Financial","EnergyNews.pro","Digg"],cat:"world",s:.15,imp:3,src:"Oil & Gas Journal",url:"https://www.ogj.com/general-interest/economics-markets/news/55421942/opec-defers-2027-output-decision-amid-production-capacity-disputes",title:"OPEC+ keeps current output policy and postpones 2027 quotas to June amid capacity disputes"},
 {d:"2026-11-30T09",out:["EIA","AJOT"],cat:"weather",s:.3,imp:1,src:"EIA",url:"https://www.eia.gov/todayinenergy/detail.php?id=68264",title:"EIA: US distillate (diesel/heating oil) stocks heading into winter about 11% below the 5-year average"}];
OIL_NEWS.push({d:"2026-11-01T17",out:["World Oil / Bloomberg","Saudi Gazette","Star-Advertiser / Reuters","Enerdata","Bernama","Daily Sabah","OPEC.org","China Daily HK","Engineering News","Devdiscourse"],cat:"world",s:.1,imp:3,src:"World Oil",url:"https://www.worldoil.com/news/2026/10/30/opec-subgroup-keeps-oil-production-quotas-unchanged-for-december",title:"OPEC+ keeps December output quotas unchanged for a third month"});
const spreadW=n=>1+.25*Math.log2(Math.max(1,(n.out||[n.src||1]).length));
const OIL_LINKED={"CL=F":1,"BZ=F":1,"HO=F":1,"NG=F":.7,"XOM":.6,"CVX":.6,"OXY":.8,"ORL.TA":.5,"DLEKG.TA":.4};
const NEWS={
 NVDA:[["CEO resigns unexpectedly, shares plunge in early trading",-40],["Chipmaker beats earnings estimates and raises guidance",-150],["Analyst upgrade lifts chip stocks",-90],["Regulators open investigation into export practices",-60],["Company announces new data-center partnership",-200]],
 AAPL:[["Phone maker reports record services revenue",-120],["Analyst downgrade on slowing hardware demand",-70],["New product launch event announced",-30]],
 TSLA:[["Carmaker misses delivery estimates",-50],["Recall announced for 200,000 vehicles",-110],["Robotaxi approval expands to new city",-160]],
 "TEVA.TA":[["Drugmaker wins FDA approval for new treatment",-60],["Company raises full-year guidance",-130],["Lawsuit settlement weighs on shares",-25]]};
const POS={beat:1,beats:1,record:.8,surge:1,soar:1,jump:.8,rally:.8,upgrade:1,lifts:.6,"raises guidance":1.2,approval:.8,wins:.6,partnership:.6,launch:.3,expands:.5};
const NEG={miss:1,misses:1,plunge:1.2,tumble:1,crash:1.3,falls:.6,downgrade:1,lawsuit:.9,probe:1,investigation:1,fraud:1.5,recall:1,resigns:1.3,"steps down":1.2,weighs:.6,slowing:.6,ban:1};
const HIGH=["ceo","founder","resign","earnings","guidance","investigation","fda","recall","export","lawsuit"];
function sentiment(t){t=' '+t.toLowerCase()+' ';let h=0,k=[];for(const[w,v]of Object.entries(POS))if(new RegExp('\\b'+w+'\\b').test(t)){h+=v;k.push('+'+w)}for(const[w,v]of Object.entries(NEG))if(new RegExp('\\b'+w+'\\b').test(t)){h-=v;k.push('−'+w)}const imp=HIGH.some(x=>t.includes(x))?3:1;return{score:Math.tanh(h/1.5),imp,k}}

function rng(seed){return()=>{seed=(seed*1664525+1013904223)%4294967296;return seed/4294967296}}
function gauss(r){return Math.sqrt(-2*Math.log(r()+1e-12))*Math.cos(2*Math.PI*r())}
let state={},cur="CL=F",timer=null,alerts=[],lastState={},lastSig={};
function gen(t){const h=[...t].reduce((a,ch)=>a*31+ch.charCodeAt(0),7)%1e6,r0=rng(h);const c=TICKERS[t]||(()=>{const p=CO[t]?.ex==='TASE'?800+r0()*9000:20+r0()*400;return{p,v:p*(.003+r0()*.004),trend:p*(r0()-.45)*.0003}})(),r=rng([...t].reduce((a,ch)=>a+ch.charCodeAt(0),7)*97),n=300,bars=[];let base=c.p;const t0=Date.UTC(2026,11,11,21)-(n-1)*3600e3;const shock={};(c.shocks||[]).forEach(([d,pc])=>shock[Math.round((Date.parse(d+':00:00Z')-t0)/3600e3)]=pc);
 for(let i=0;i<n;i++){base+=c.trend+c.v*0.45*gauss(r)+Math.sin(i/16)*c.v*.55;if(c.crash&&i>n-40&&i<n-28)base-=c.v*2.6;if(shock[i])base*=1+shock[i]/100;bars.push(candle(t0+i*3600e3,base,c.v,r))}
 return{bars,r,base,c}}
function candle(ts,base,v,r){const o=base+v*.3*gauss(r),cl=base+v*.3*gauss(r);return{t:ts,o,c:cl,h:Math.max(o,cl)+Math.abs(v*.6*gauss(r)),l:Math.min(o,cl)-Math.abs(v*.6*gauss(r))}}
function step(s){if(s.real)return;const c=s.c,r=s.r;const last=s.bars[s.bars.length-1];s.base+=c.trend+c.v*.6*gauss(r)+(r()<.08?c.v*3*(r()<.5?-1:1):0);s.bars.push(candle(last.t+3600e3,s.base,c.v,r))}

function pivots(b,w){const ph=[],pl=[];for(let i=w;i<b.length-w;i++){let hi=true,lo=true;for(let j=i-w;j<=i+w;j++){if(b[j].h>b[i].h)hi=false;if(b[j].l<b[i].l)lo=false}if(hi&&(!ph.length||i-ph.at(-1)>1))ph.push(i);if(lo&&(!pl.length||i-pl.at(-1)>1))pl.push(i)}return{ph,pl}}
function fit(xs,ys){const n=xs.length;if(n===1)return{s:0,b:ys[0]};const mx=xs.reduce((a,x)=>a+x,0)/n,my=ys.reduce((a,y)=>a+y,0)/n;let nu=0,de=0;for(let i=0;i<n;i++){nu+=(xs[i]-mx)*(ys[i]-my);de+=(xs[i]-mx)**2}const s=nu/de;return{s,b:my-s*mx}}
function channel(b,hx,lx){// one shared slope (parallel lines): pooled regression of highs and lows
 const mh=hx.reduce((a,i)=>a+i,0)/hx.length,ml=lx.reduce((a,i)=>a+i,0)/lx.length,yh=hx.reduce((a,i)=>a+b[i].h,0)/hx.length,yl=lx.reduce((a,i)=>a+b[i].l,0)/lx.length;
 let nu=0,de=0;hx.forEach(i=>{nu+=(i-mh)*(b[i].h-yh);de+=(i-mh)**2});lx.forEach(i=>{nu+=(i-ml)*(b[i].l-yl);de+=(i-ml)**2});const s=de?nu/de:0;
 // blue touches the highest max point, red touches the lowest min point
 return{up:{s,b:Math.max(...hx.map(i=>b[i].h-s*i))},lo:{s,b:Math.min(...lx.map(i=>b[i].l-s*i))}}}
function lines(b,w,u){const{ph,pl}=pivots(b,w);if(!ph.length||!pl.length)return null;const hx=ph.slice(-u),lx=pl.slice(-u),c=channel(b,hx,lx),from=Math.min(hx[0],lx[0]);return{up:{...c.up,from},lo:{...c.lo,from},ph,pl}}
const at=(L,x)=>L.s*x+L.b;
// ---- swing channels: one parallel channel per leg (peak -> low, low -> peak)
function zigzag(b,ph,pl,mp){const pts=ph.map(i=>({i,t:'H',v:b[i].h})).concat(pl.map(i=>({i,t:'L',v:b[i].l}))).sort((a,c)=>a.i-c.i),z=[];
 for(const p of pts){const q=z.at(-1);if(!q){z.push(p);continue}
  if(p.t===q.t){if(p.t==='H'?p.v>q.v:p.v<q.v)z[z.length-1]=p;continue}
  if(p.i>q.i&&Math.abs(p.v/q.v-1)*100>=mp)z.push(p)}return z}
function leg(b,a,e){let n=0,sx=0,sy=0;for(let i=a;i<=e;i++){n++;sx+=i;sy+=(b[i].h+b[i].l)/2}const mx=sx/n,my=sy/n;let nu=0,de=0;
 for(let i=a;i<=e;i++){nu+=(i-mx)*((b[i].h+b[i].l)/2-my);de+=(i-mx)**2}const s=de?nu/de:0;let ub=-Infinity,lb=Infinity;
 for(let i=a;i<=e;i++){ub=Math.max(ub,b[i].h-s*i);lb=Math.min(lb,b[i].l-s*i)}return{s,ub,lb,a,e}}
function swingRolling(b,w,mp){const{ph,pl}=pivots(b,w),U=[],D=[];for(let i=0;i<b.length;i++){const z=zigzag(b,ph.filter(p=>p+w<=i),pl.filter(p=>p+w<=i),mp),q=z.at(-1);
 if(!q||i-1-q.i<3){U.push(NaN);D.push(NaN);continue}const c=leg(b,q.i,i-1);U.push(c.s*i+c.ub);D.push(c.s*i+c.lb)}return{U,D}}
function swingTraces(b,AX,w,mp){const{ph,pl}=pivots(b,w),z=zigzag(b,ph,pl,mp),TT=[],x=b.length-1;
 const add=(c,a,e,wd,op,nm)=>{const xs=AX.slice(a,e+1);TT.push({x:xs,y:xs.map((_,k)=>c.s*(a+k)+c.ub),mode:'lines',line:{color:'#1f6feb',width:wd},opacity:op,name:T('lg_blue_'+nm),legendgroup:'b'+nm,showlegend:!TT.some(t=>t.legendgroup==='b'+nm),hoverinfo:'skip'},{x:xs,y:xs.map((_,k)=>c.s*(a+k)+c.lb),mode:'lines',line:{color:'#e5383b',width:wd},opacity:op,name:T('lg_red_'+nm),legendgroup:'r'+nm,showlegend:!TT.some(t=>t.legendgroup==='r'+nm),hoverinfo:'skip'})};
 for(let k=0;k+1<z.length;k++){const c=leg(b,z[k].i,z[k+1].i);add(c,c.a,c.e,2,.8,'each')}
 const q=z.at(-1);if(q&&x-1-q.i>=3)add(leg(b,q.i,x-1),q.i,AX.length-1,3.5,1,'cur');
 return TT}
function rolling(b,w,u){const{ph,pl}=pivots(b,w),U=[],D=[];for(let i=0;i<b.length;i++){const hx=ph.filter(p=>p+w<=i).slice(-u),lx=pl.filter(p=>p+w<=i).slice(-u);if(hx.length&&lx.length){const c=channel(b,hx,lx);U.push(c.up.s*i+c.up.b);D.push(c.lo.s*i+c.lo.b)}else{U.push(NaN);D.push(NaN)}}return{U,D}}
function signals(b,U,D,ent,exr,t,w,mp,F={conf:1,cool:0}){t/=100;let lastExit=-1e9;const above=i=>{for(let k=0;k<F.conf;k++){const j=i-k;if(j<0||isNaN(U[j])||!(b[j].c>U[j]*(1+t)))return false}return true};const{ph,pl}=pivots(b,w),sig=[],tr=[],turns=[],downs=[];let pos=null;const belowR=i=>{for(let k=0;k<F.conf;k++){const j=i-k;if(j<0||isNaN(D[j])||!(b[j].c<D[j]*(1-t)))return false}return true};
 // live turning-point detector: a low is confirmed when price closes mp% above it, a peak when it closes mp% below it
 let dir=-1,ext=b[0].l,exti=0;
 for(let i=1;i<b.length;i++){const u=U[i],l=D[i],C=b[i].c;let ev=null;
  if(dir===1){if(b[i].h>=ext){ext=b[i].h;exti=i}else if(C<=ext*(1-mp/100)){ev={k:'peak',at:exti,v:ext};turns.push(ev);dir=-1;ext=b[i].l;exti=i}}
  else{if(b[i].l<=ext){ext=b[i].l;exti=i}else if(C>=ext*(1+mp/100)){ev={k:'low',at:exti,v:ext};turns.push(ev);dir=1;ext=b[i].h;exti=i}}
  if(!pos){let why=null;
   if(i-lastExit<F.cool){}else if(ent==="breakout"&&!isNaN(u)&&above(i)&&!above(i-1))why=T("w_above");
   else if(i-lastExit>=F.cool&&ent==="bounce"&&!isNaN(l)&&b[i].l<=l*(1+t)&&C>l)why=T("w_bounce");
   else if(i-lastExit>=F.cool&&ent==="swinglow"&&ev&&ev.k==='low')why=T("w_swinglow",fmt(ev.v));
   if(why){pos={i,p:C,kind:"entry",why};
    const z=zigzag(b,ph.filter(q=>q+w<=i),pl.filter(q=>q+w<=i),mp),q=z.at(-1),st=q?q.i:Math.max(0,i-20);let m=st;for(let k=st;k<=i;k++)if(b[k].l<b[m].l)m=k;
    if(ev&&ev.k==='low')m=ev.at;pos.stop=b[m].l;pos.low=m;pos.path=[{i,s:pos.stop}];pos.mins=[m];sig.push(pos)}}
  else{for(const q of pl)if(q+w===i&&q>pos.mins.at(-1)&&b[q].l>pos.stop){pos.stop=b[q].l;pos.mins.push(q);pos.path.push({i,s:pos.stop})}
   let why=null,px=C,peak=null;
   if((()=>{for(let k=0;k<F.conf;k++){const j=i-k;if(j<=pos.i||!(b[j].c<pos.stop*(1-t)))return false}return true})())why=T("w_below_min");
   else if(exr==="peak"&&ev&&ev.k==='peak'&&ev.at>=pos.i){why=T("w_peak",fmt(ev.v));peak=ev.at}
   else if(exr==="target"&&i-1-pos.i>=2){const c=leg(b,pos.i,i-1),u2=c.s*i+c.ub;if(b[i].h>=u2){why=T("w_target");px=u2}}
   if(why){if(peak==null){peak=pos.i;for(let k=pos.i;k<=i;k++)if(b[k].h>b[peak].h)peak=k}
    sig.push({i,p:px,kind:"exit",why});lastExit=i;tr.push({ei:pos.i,ep:pos.p,xi:i,xp:px,pnl:(px/pos.p-1)*100,why,path:pos.path,mins:pos.mins,low:pos.low,peak});pos=null}}
  if(!pos&&lastExit!==i&&belowR(i)&&!belowR(i-1))downs.push({i,p:b[i].c,line:D[i],why:T("w_below_red",fmt(D[i]))})}
 return{sig,tr,open:pos,turns,downs}}
function projection(s,b,x,vol,extra=[]){const H=D1?PJD*5:PJD*24,now=b[x].t;let raw=0,nUp=0,nDn=0,nOff=0,rawP=0;const items=[];
 for(const q of extra){raw+=q.push;rawP+=q.push;if(q.push>0)nUp++;else if(q.push<0)nDn++;if(Math.abs(q.push)>1e-6)items.push({n:{title:q.title,src:q.src},push:q.push,pat:1})}
 for(const n of s.news||[]){if(!n.on){nOff++;continue}if(n.i>x)continue;const ageD=Math.max(0,(now-(b[Math.max(0,n.i)]?.t??now))/864e5),dec=Math.pow(.5,ageD/3);
  const push=n.score*n.imp*vol*(n.cat==='weather'?.6:1)*spreadW(n)*dec;raw+=push;if(push>0)nUp++;else if(push<0)nDn++;if(Math.abs(push)>1e-6)items.push({n,push})}
 // realistic size: many headlines do not add up linearly - the total is capped near one normal move over the horizon
 const C=Math.max(.5,vol*Math.sqrt(D1?PJD*5:PJD)*.9),drift=C*Math.tanh(raw/C),scale=raw?drift/raw:0;
 // each headline is priced in step by step: the biggest first (hours), smaller ones later (up to ~2 days)
 items.sort((p,q)=>Math.abs(q.push)-Math.abs(p.push));
 const st=items.map((it,r)=>({it,c:it.push*scale,tau:D1?Math.min(H*.7,.6+r*.5):Math.min(H*.7,4+r*10)}));
 const trend=k=>st.reduce((a,q)=>a+q.c*(1-Math.exp(-k/q.tau)),0),endT=trend(H);
 // natural up-and-down: a fixed (seeded) random walk tied back to the path at the end, so the line is wavy but repeatable
 let seed=(Math.round(b[x].t/36e5)*2654435761+Math.round(b[x].c*1000))>>>0;const rnd=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296-.5};
 const hv=D1?vol:vol/Math.sqrt(7),w=[0];for(let k=1;k<=H;k++)w.push(w[k-1]*.92+rnd()*hv*.55);
 const path=[...Array(H+1)].map((_,k)=>{const t=trend(k)*(endT?drift/endT:1),wg=w[k]-w[H]*k/H;return{k,m:t+wg,t,wg,band:hv*Math.sqrt(k)}});
 const steps=st.slice(0,5).map(q=>{const k=Math.max(1,Math.min(H,Math.round(q.tau)));return{k,m:path[k].m,c:q.c,title:q.it.n.title,src:q.it.n.src}});
 return{H,drift,nUp,nDn,nOff,path,steps,partP:rawP*scale,partN:(raw-rawP)*scale}}
function stopTrace(b,X,AX,path,mins,from,to,dash,nm,show){const xs=[],ys=[];let k=0;for(let i=from;i<=to;i++){while(k+1<path.length&&path[k+1].i<=i)k++;xs.push(AX[i]);ys.push(path[k].s)}
 return[{x:xs,y:ys,mode:'lines',line:{color:'#e0115f',width:3,shape:'hv',dash},name:nm,legendgroup:nm,showlegend:show,hoverinfo:'skip'},
  {x:mins.filter(m=>m>=0).map(m=>X[m]),y:mins.map(m=>b[m].l),mode:'markers',marker:{size:13,color:'#e0115f',line:{width:2,color:'#fff'}},name:T('lg_swingmin'),legendgroup:'mins',showlegend:show,hovertext:mins.map(m=>T('lg_swingmin')+' '+fmt(b[m].l)),hoverinfo:'text'}]}
// ---- trading patterns: chart patterns from the price swings + candlestick patterns, with what happened after each one
function ptSwings(b,k,mm){const{ph,pl}=pivots(b,k);const pts=ph.map(i=>({i,t:'H',v:b[i].h})).concat(pl.map(i=>({i,t:'L',v:b[i].l}))).sort((a,c)=>a.i-c.i),z=[];
 for(const p of pts){const q=z.at(-1);if(!q){z.push(p);continue}if(q.t===p.t){if((p.t==='H'&&p.v>q.v)||(p.t==='L'&&p.v<q.v))z[z.length-1]=p;continue}if(Math.abs(p.v/q.v-1)<mm)continue;z.push(p)}return z}
function patterns(b,after){if(!b||b.length<20)return{chart:[],cdl:[]};
 let mv=0;for(let i=1;i<b.length;i++)mv+=Math.abs(b[i].c/b[i-1].c-1);mv/=b.length-1;const tol=Math.max(.003,mv*1.2),z=ptSwings(b,3,tol*1.5),N=b.length;
 const near=(a,c,t=tol)=>Math.abs(a/c-1)<=t;
 const lineAt=(i0,y0,i1,y1,i)=>y0+(y1-y0)*(i-i0)/((i1-i0)||1);
 const firstClose=(from,test)=>{for(let k=from+1;k<N;k++)if(test(k))return k;return null};
 const res=(key,dir,pts,lines,conf,target,extra={})=>{const last=pts.at(-1).i,d=conf??last;return{key,dir,pts:pts.map(p=>p.i),lines,conf,target,d,last,...extra}};
 const out=[],used=new Set();
 for(let j=0;j<z.length;j++){
  // head and shoulders (top) / inverse (bottom): 5 swings
  if(j>=4){const[s1,n1,h,n2,s2]=z.slice(j-4,j+1),top=h.t==='H';
   if(s1.t===h.t&&s2.t===h.t&&((top&&h.v>s1.v*(1+tol)&&h.v>s2.v*(1+tol))||(!top&&h.v<s1.v*(1-tol)&&h.v<s2.v*(1-tol)))&&near(s1.v,s2.v,tol*2.2)&&!used.has(h.i)){
    const nk=k=>lineAt(n1.i,n1.v,n2.i,n2.v,k),conf=firstClose(s2.i,k=>top?b[k].c<nk(k):b[k].c>nk(k)),end=conf??Math.min(N-1,s2.i+6),hgt=Math.abs(h.v-nk(h.i));
    out.push(res(top?'hs':'ihs',top?-1:1,[s1,n1,h,n2,s2],[{p:[s1,n1,h,n2,s2]},{i0:n1.i,y0:n1.v,i1:end,y1:nk(end),neck:1}],conf,nk(end)+(top?-hgt:hgt)));[s1,n1,h,n2,s2].forEach(p=>used.add(p.i));continue}}
  // double top / bottom: 3 swings
  if(j>=2){const[a,m,c]=z.slice(j-2,j+1),top=a.t==='H';
   if(a.t===c.t&&near(a.v,c.v)&&Math.abs(m.v/a.v-1)>=tol*2&&c.i-a.i>=4&&!used.has(a.i)&&!used.has(c.i)){
    const conf=firstClose(c.i,k=>top?b[k].c<m.v:b[k].c>m.v),end=conf??Math.min(N-1,c.i+6),hgt=Math.abs((a.v+c.v)/2-m.v);
    out.push(res(top?'dtop':'dbot',top?-1:1,[a,m,c],[{p:[a,m,c]},{i0:m.i,y0:m.v,i1:end,y1:m.v,neck:1}],conf,m.v+(top?-hgt:hgt)));[a,m,c].forEach(p=>used.add(p.i));continue}}
  // triangles: 4 swings (two highs, two lows) getting closer
  if(j>=3){const q=z.slice(j-3,j+1),H=q.filter(p=>p.t==='H'),L=q.filter(p=>p.t==='L');if(H.length===2&&L.length===2&&!q.some(p=>used.has(p.i))){
   const hf=near(H[0].v,H[1].v,tol*.8),lf=near(L[0].v,L[1].v,tol*.8),hd=H[1].v<H[0].v*(1-tol*.8),lu=L[1].v>L[0].v*(1+tol*.8);
   let key=null;if(hf&&lu)key='tri_asc';else if(hd&&lf)key='tri_desc';else if(hd&&lu)key='tri_sym';
   if(key){const up=k=>lineAt(H[0].i,H[0].v,H[1].i,H[1].v,k),dn=k=>lineAt(L[0].i,L[0].v,L[1].i,L[1].v,k),st=q[0].i,ls=q.at(-1).i;
    if(up(ls)-dn(ls)<(up(st)-dn(st))*.85&&up(ls)>dn(ls)){
     const conf=firstClose(ls,k=>b[k].c>up(k)||b[k].c<dn(k)),end=conf??Math.min(N-1,ls+8),dir=conf!=null?(b[conf].c>up(conf)?1:-1):(key==='tri_asc'?1:key==='tri_desc'?-1:0),hgt=up(st)-dn(st);
     out.push(res(key,dir,q,[{i0:H[0].i,y0:H[0].v,i1:end,y1:up(end)},{i0:L[0].i,y0:L[0].v,i1:end,y1:dn(end)}],conf,conf!=null?(dir>0?up(conf)+hgt:dn(conf)-hgt):null,{bias:key==='tri_asc'?1:key==='tri_desc'?-1:0}));q.forEach(p=>used.add(p.i))}}}}
 }
 // candlestick patterns
 const cdl=[],rng=c=>Math.max(1e-9,c.h-c.l),body=c=>Math.abs(c.c-c.o),avgR=b.reduce((a,c)=>a+rng(c),0)/N;
 for(let i=5;i<N;i++){const c=b[i],p=b[i-1],down=b[i-1].c<b[i-5].c*(1-tol),up=b[i-1].c>b[i-5].c*(1+tol),bd=body(c),r=rng(c),lw=Math.min(c.o,c.c)-c.l,uw=c.h-Math.max(c.o,c.c);let key=null,dir=0;
  if(r<avgR*.6){}
  else if(i>=2&&(()=>{const a=b[i-2];return body(a)>avgR*.5&&body(p)<body(a)*.4&&bd>avgR*.5})()){const a=b[i-2];if(down&&a.c<a.o&&c.c>c.o&&c.c>(a.o+a.c)/2){key='c_mstar';dir=1}else if(up&&a.c>a.o&&c.c<c.o&&c.c<(a.o+a.c)/2){key='c_estar';dir=-1}}
  if(!key&&r>=avgR*.6){
   if(down&&p.c<p.o&&c.c>c.o&&c.o<=p.c&&c.c>=p.o&&bd>body(p)){key='c_beng';dir=1}
   else if(up&&p.c>p.o&&c.c<c.o&&c.o>=p.c&&c.c<=p.o&&bd>body(p)){key='c_seng';dir=-1}
   else if(down&&bd<=r*.35&&lw>=bd*2&&lw>=r*.55&&uw<=r*.15){key='c_hammer';dir=1}
   else if(up&&bd<=r*.35&&uw>=bd*2&&uw>=r*.55&&lw<=r*.15){key='c_star';dir=-1}}
  if(key)cdl.push({key,dir,i,d:i})}
 // what happened after: move in the pattern's direction a few candles later (in this chart's candles)
 for(const q of out)if(q.target!=null&&Math.abs(q.target/b[q.d].c-1)>.25)q.target=null;
 const K=Math.max(3,Math.min(10,Math.round(N/40))),B=b.concat(after||[]);
 for(const q of out.concat(cdl)){const e=q.d+K,dir=q.dir||0;if(e<B.length){const m=(B[e].c/B[q.d].c-1)*100;q.mv=m;q.v=!dir?'neutral':Math.abs(m)<mv*100*.5?'none':Math.sign(m)===dir?'ok':'opp'}else q.v='wait'}
 return{chart:out,cdl,K}}

// how reliable each pattern type has been for THIS stock (its own history), blended with a small textbook prior
const PT_PRIOR={dtop:.3,dbot:.3,hs:.35,ihs:.35,tri_asc:.3,tri_desc:.3,tri_sym:.2,c_beng:.15,c_seng:.15,c_hammer:.1,c_star:.1,c_mstar:.2,c_estar:.2};
function patternStats(all){const P=patterns(all,[]),st={};for(const q of P.chart.concat(P.cdl)){const s=st[q.key]||(st[q.key]={ok:0,opp:0,none:0,n:0,mv:0});if(q.v==='ok'||q.v==='opp'||q.v==='none'){s[q.v]++;s.n++;s.mv+=Math.abs(q.mv||0)}}
 for(const k in st){const s=st[k];s.rel=((PT_PRIOR[k]||.1)*4+(s.ok-s.opp))/(4+s.n);s.avg=s.n?s.mv/s.n:null}return{P,st}}
function patternPush(PS,all,vol){const N=all.length,K=PS.P.K||5,out=[];
 for(const q of PS.P.chart.concat(PS.P.cdl)){const age=N-1-q.d;if(age>K*3||!q.dir)continue;const s=PS.st[q.key]||{rel:PT_PRIOR[q.key]||.1,avg:null},rel=s.rel??(PT_PRIOR[q.key]||.1);
  const tgt=q.target!=null?Math.abs(q.target/all[q.d].c-1)*100:null,mag=tgt!=null?Math.min(tgt,vol*3)*.6:(s.avg||vol)*.8,dec=Math.pow(.5,age/(K*1.5));
  const push=q.dir*rel*mag*dec;if(Math.abs(push)>1e-4)out.push({key:q.key,d:q.d,dir:q.dir,rel,push,title:'📐 '+T('pt_'+q.key)+(q.dir>0?' ↑':' ↓'),src:T('pt_rec',s.ok||0,s.n||0)})}
 return out}

// horizontal levels touched at least twice (old peaks / old lows) and the breakout through them
function levelBreaks(all){const N=all.length;if(N<30)return{lv:[],st:{}};let mv=0;for(let i=1;i<N;i++)mv+=Math.abs(all[i].c/all[i-1].c-1);mv/=N-1;
 const tol=Math.max(.004,mv*.8),w=Math.max(2,Math.min(5,Math.round(N/80))),{ph,pl}=pivots(all,w),K=Math.max(3,Math.min(10,Math.round(N/40))),lv=[];
 const build=(idx,hi)=>{const pts=idx.map(i=>({i,v:hi?all[i].h:all[i].l}));for(let a=0;a<pts.length;a++)for(let b=a+1;b<pts.length;b++){const p=pts[a],q=pts[b];if(q.i-p.i<4||Math.abs(q.v/p.v-1)>tol)continue;
   const L=(p.v+q.v)/2;let ok=true;for(let k=p.i+1;k<q.i;k++){if(hi?all[k].c>L*(1+tol):all[k].c<L*(1-tol)){ok=false;break}}if(!ok)continue;
   let brk=null;for(let k=q.i+1;k<N;k++){if(hi?all[k].c>L*(1+tol*.5):all[k].c<L*(1-tol*.5)){brk=k;break}}
   if(lv.some(o=>o.hi===hi&&Math.abs(o.p/L-1)<tol&&(Math.abs(o.t2-q.i)<6||(o.brk===brk&&brk!=null))))continue;
   const end=brk??N-1,tch=pts.filter(r=>r.i>=p.i&&r.i<=end&&Math.abs(r.v/L-1)<=tol),zlo=Math.min(...tch.map(r=>r.v)),zhi=Math.max(...tch.map(r=>r.v));
   let bi=p.i;for(let k=p.i;k<=end;k++){if(hi?all[k].l<all[bi].l:all[k].h>all[bi].h)bi=k}const base=hi?all[bi].l:all[bi].h,edge=hi?zhi:zlo,tgt=edge+(edge-base);
   // rising line of higher lows (falling line of lower highs for a support break)
   const piv=(hi?pl:ph).filter(k=>k>bi&&k<end),tl=piv.length?{i0:bi,v0:base,i1:piv.at(-1),v1:hi?all[piv.at(-1)].l:all[piv.at(-1)].h}:null,tlOk=tl&&(hi?tl.v1>tl.v0:tl.v1<tl.v0);
   lv.push({hi,p:L,t1:p.i,t2:q.i,brk,dir:hi?1:-1,key:hi?'brk_up':'brk_dn',touches:tch.map(r=>r.i),zlo,zhi,base,bi,tgt,tl:tlOk?tl:null})}};
 build(ph,true);build(pl,false);
 const st={};for(const o of lv){if(o.brk==null)continue;const e=o.brk+K,s=st[o.key]||(st[o.key]={ok:0,opp:0,none:0,n:0,mv:0});if(e<N){const m=(all[e].c/all[o.brk].c-1)*100;o.mv=m;const v=Math.abs(m)<mv*50?'none':Math.sign(m)===o.dir?'ok':'opp';s[v]++;s.n++;s.mv+=Math.abs(m);o.v=v}else o.v='wait'}
 for(const k in st){const s=st[k];s.rel=(.35*4+(s.ok-s.opp))/(4+s.n);s.avg=s.n?s.mv/s.n:null}
 return{lv,st,K}}
