type Point={id:string;name:string;n:number;tasks:number;time:number;cost:number;met:number;required:number;ungraded:number};
type Box={x:number;y:number;w:number;h:number};
const colors:Record<string,string>={astra:"#5930c9",sonnet:"#ae4d1e",fable:"#a54018",neon:"#155ed2","deepseek-flash":"#03776f",kimi:"#285f87","qwen-35b":"#6d518b"};
const smallNames:Record<string,string>={astra:"GPT-6.3 Astra",sonnet:"Sonnet 5.5",fable:"Fable 5.2",neon:"Gemini 4 Neon","deepseek-flash":"DeepSeek V4.1",kimi:"Kimi K3.1 Pro","qwen-35b":"Qwen4 35B"};
const cents=(usd:number)=>(usd*100).toFixed(usd<.01?3:2)+"¢";
const pct=(d:Point)=>(d.n*100/d.tasks).toFixed(1)+"%";
const closest=(x:number,from:number,to:number)=>Math.min(to,Math.max(from,x));
const overlap=(a:Box,b:Box,space:number)=>Math.max(0,Math.min(a.x+a.w+space,b.x+b.w+space)-Math.max(a.x,b.x))*Math.max(0,Math.min(a.y+a.h+space,b.y+b.h+space)-Math.max(a.y,b.y));
const line=(x:number,y:number,u:number,v:number,color="#dfe4ed",width=1)=>
  `<line x1="${x}" y1="${y}" x2="${u}" y2="${v}" stroke="${color}" stroke-width="${width}"/>`;
const label=(x:number,y:number,s:string,size:number,anchor="middle")=>
  `<text x="${x}" y="${y}" font-family="inherit" font-size="${size}" fill="#53647b" text-anchor="${anchor}">${s}</text>`;

export function buildFrontier(root:HTMLElement){
  const el=<T extends HTMLElement=HTMLElement>(s:string)=>root.querySelector<T>(s)!;
  const points:Point[]=JSON.parse(root.dataset.frontier!);
  const field=el(".field");
  const svg=field.querySelector("svg")!;
  const guide=el(".guide"), share=el("[data-copy]"), download=el<HTMLAnchorElement>("[data-download]");
  const embed=el<HTMLTextAreaElement>("[data-embed-code]");
  const controls=root.querySelectorAll<HTMLButtonElement>("[data-axis]");
  const params=new URL(location.href).searchParams;
  const buttons=points.map(d=>el<HTMLButtonElement>('[data-point="'+d.id+'"]'));
  let axis=params.get("axis")==="time"?"time":"cost";
  let selected=points.find(d=>d.id===params.get("focus"))??points[0];
  function url(){
    const link=new URL("/completion/104#chart",location.origin);
    if(axis==="time")link.searchParams.set("axis","time");
    if(selected!==points[0])link.searchParams.set("focus",selected.id);
    return link;
  }
  function pick(d:Point){
    selected=d;
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(points[i]===d)));
    const a=el<HTMLAnchorElement>(".selected-model");
    a.textContent=d.name+" →";
    a.href="/completion/104#model-"+d.id;
    a.style.color=colors[d.id];
    el("[data-passes]").textContent=d.n+"/"+d.tasks+" · "+pct(d);
    el("[data-price]").textContent=cents(d.cost);
    el("[data-speed]").textContent=d.time.toFixed(1)+" s";
    el("[data-quality]").textContent=d.met+" / "+d.required;
    el("[data-quality]").parentElement!.title=d.ungraded+" ungraded checks";
    el("[data-ungraded]").textContent=d.ungraded?" · "+d.ungraded+" ungraded":"";
  }
  function draw(){
    const w=field.clientWidth,h=field.clientHeight;
    if(!w||!h)return;
    const mobile=w<690;
    const left=mobile?37:57,right=w-(mobile?14:22),top=mobile?21:25,bottom=h-32;
    const price=axis==="cost",min=price ? .007 : 8,max=price ? .65 : 120;
    const x=(v:number)=>left+Math.log(price ? v/min : max/v)/Math.log(max/min)*(right-left);
    const y=(v:number)=>bottom-(v-.5)*2*(bottom-top);
    const limit=price ? .10 : 30,threshold=x(limit),target=y(.8);
    const size=mobile?10:12;
    const p=points.map((d,i)=>{
      const value=price?d.cost:d.time;
      return {d,button:buttons[i],value,x:x(value),y:y(d.n/d.tasks)};
    });
    // Find actual observed options dominated by no other model along the two displayed axes.
    const front=p.filter(a=>!p.some(b=>b.value<=a.value&&b.d.n>=a.d.n&&(b.value<a.value||b.d.n>a.d.n))).sort((a,b)=>a.x-b.x);
    const grid=[`<rect x="${price?left:threshold}" y="${top}" width="${price?threshold-left:right-threshold}" height="${target-top}" fill="#eaf8f3"/>`];
    const ticks=price?(mobile?[.01,.03,.1,.5]:[.01,.02,.03,.05,.1,.2,.3,.5]):(mobile?[100,60,30,15,9]:[100,75,60,45,30,20,15,10,8]);
    for(const t of ticks){
      grid.push(line(x(t),top,x(t),bottom,limit===t?"#94c4bc":"#e2e7f0"),label(x(t),bottom+21,price?Math.round(t*100)+"¢":t+"s",size));
    }
    for(let t=50;t<=100;t+=10){
      grid.push(line(left,y(t/100),right,y(t/100),t===80?"#94c4bc":"#dfe4ed"),label(left-7,y(t/100)+4,t+"%",size,"end"));
    }
    const curve:Box[]=[];
    if(front.length>1){
      let path="M"+front[0].x+" "+front[0].y;
      for(let i=1;i<front.length;i++){
        const a=front[i-1],b=front[i],dx=b.x-a.x,dy=b.y-a.y;
        // Mirror the control points when the lower value is on the left.
        const [cx1,cy1,cx2,cy2]=price?[.32,.54,.6,.89]:[.4,.11,.68,.46];
        // Sample the same Bezier for label placement, keeping the frontier legible.
        for(let k=0;k<=48;k++){
          const t=k/48,u=1-t;
          const progress=(first:number,second:number)=>3*u*u*t*first+3*u*t*t*second+t*t*t;
          curve.push({x:a.x+dx*progress(cx1,cx2)-2,y:a.y+dy*progress(cy1,cy2)-2,w:4,h:4});
        }
        path+=" C"+[a.x+cx1*dx,a.y+cy1*dy,a.x+cx2*dx,a.y+cy2*dy,b.x,b.y].join(" ");
      }
      grid.push(`<path stroke="#7651c2" stroke-width="2.2" stroke-dasharray="6 5" stroke-linecap="round" fill="none" d="${path}"/>`);
    }
    const boxes:Box[]=[],dots=p.map(a=>({x:a.x-12,y:a.y-12,w:24,h:24}));
    // Place labels from the densest clusters outward using the actual loaded font metrics.
    const density=(a:typeof p[number])=>p.filter(b=>Math.abs(a.y-b.y)<70&&Math.abs(a.x-b.x)<180).length;
    for(const a of [...p].sort((u,v)=>density(v)-density(u))){
      const {d,button}=a;
      button.style.setProperty("--model",colors[d.id]);
      button.style.left=a.x+"px";button.style.top=a.y+"px";
      const tag=button.querySelector<HTMLElement>(".label")!;
      tag.querySelector("b")!.textContent=mobile?smallNames[d.id]:d.name;
      tag.querySelector(".score")!.textContent=pct(d)+(mobile?"":"  ·  "+cents(d.cost)+"  ·  "+d.time.toFixed(1)+"s");
      tag.style.fontWeight="normal";
      const tw=tag.offsetWidth+3,th=tag.offsetHeight;
      let best:Box={x:0,y:0,w:tw,h:th},score=Infinity;
      const fit=(dx:number,dy:number,extra:number)=>{
        const b={x:closest(a.x+dx,left+2,w-tw-1),y:closest(a.y+dy,2,bottom-th-3),w:tw,h:th};
        const endX=closest(a.x,b.x,b.x+tw),endY=closest(a.y,b.y,b.y+th);
        const penalty=boxes.reduce((sum,t)=>sum+overlap(t,b,6),0)+dots.reduce((sum,t)=>sum+overlap(t,b,4),0);
        const crossing=curve.reduce((sum,t)=>sum+Number(overlap(t,b,1)>0),0);
        const n=penalty*1000+Math.min(crossing*6,48)+Math.hypot(a.x-endX,a.y-endY)+.07*Math.hypot(a.x-b.x-tw/2,a.y-b.y-th/2)+extra;
        if(n<score){score=n;best=b}
      };
      for(const dist of [19,32,50,72,96,125,155]){
        for(const align of [.5,0,1,.25,.75]){
          const delta=2*Math.abs(.5-align);
          fit(dist,-th*align,delta);fit(-dist-tw,-th*align,delta+.1);
          fit(-tw*align,dist,delta+6);fit(-tw*align,-dist-th,delta+6);
        }
      }
      boxes.push(best);
      const tx=closest(a.x,best.x,best.x+tw),ty=closest(a.y,best.y,best.y+th);
      tag.style.textAlign=a.x>best.x+tw?"right":"left";
      if(Math.hypot(a.x-tx,a.y-ty)>25)grid.push(line(a.x,a.y,tx,ty,"#889bb0",1.15));
      tag.style.left=(best.x-a.x+button.offsetWidth/2)+"px";
      tag.style.top=(best.y-a.y+button.offsetHeight/2)+"px";
    }
    svg.innerHTML=grid.join("");
    guide.textContent="Higher means more tasks completed. "+(price?"Costs increase from left to right.":"Further right means faster responses.");
    el(".axis-title").textContent=price?"Cost per pass (US cents) →":"Faster median response →";
    const suitable=points.filter(d=>d.n/d.tasks>=.8&&(price?d.cost:d.time)<=limit);
    el("[data-best]").textContent=price?"↖ Lower cost · More passes":"Faster responses · More passes ↗";
    el(".target").textContent="Green zone · "+suitable.length+" models reached 80% completion "+(price?"at 10¢ or less per pass.":"with a median response time of 30s or less.")+
      (front.length>1?" The dashed line connects the best observed trade-offs.":"")+" The horizontal scale is logarithmic.";
    const asset=price?"/study-104.png":"/study-104-speed.png";
    download.href=asset; download.download="business-bench-"+(price?"cost":"speed")+".png";
    embed.value=embed.defaultValue.replace("/study-104.png",asset).replace("/104#chart",price?"/104#chart":"/104?axis=time#chart").replace("cost per pass",price?"cost per pass":"median response time");
    for(const b of controls)b.setAttribute("aria-pressed",String(axis===b.dataset.axis));
  }
  for(const b of controls)b.onclick=()=>{axis=b.dataset.axis!;draw()};
  for(const [i,b] of buttons.entries()){
    b.onclick=()=>pick(points[i]);b.onfocus=()=>pick(points[i]);
    b.onpointerenter=e=>{if(e.pointerType==="mouse")pick(points[i])};
  }
  let timer:number;
  share.onclick=async()=>{
    const href=url().href;
    try{
      await navigator.clipboard.writeText(href);
      const span=share.querySelector("span")!;
      span.textContent="Copied";clearTimeout(timer);timer=window.setTimeout(()=>span.textContent="Share",2000);
    }catch{
      const input=el<HTMLInputElement>(".manual");input.hidden=false;input.value=href;input.focus();input.select();input.onblur=()=>input.hidden=true;
    }
  };
  el(".interactive").hidden=false;el(".switch").hidden=false;
  pick(selected);draw();el("[data-fallback]").hidden=true;share.hidden=false;
  new ResizeObserver(draw).observe(field);void document.fonts.ready.then(draw);
}
