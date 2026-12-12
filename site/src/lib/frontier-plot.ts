import {onScope,studyUrl,type Scope} from "./study-scope";
import {axisTitle,cents,chartPng,colors,layout,matches,metrics,pct,smallNames,type Limits,type View} from "./frontier-export";

const line=(x:number,y:number,u:number,v:number,color="#dfe4ed",width=1)=>
  `<line x1="${x}" y1="${y}" x2="${u}" y2="${v}" stroke="${color}" stroke-width="${width}"/>`;
const label=(x:number,y:number,s:string,size:number,anchor="middle")=>
  `<text x="${x}" y="${y}" font-family="inherit" font-size="${size}" fill="#53647b" text-anchor="${anchor}">${s}</text>`;

export function buildFrontier(root:HTMLElement){
  const el=<T extends HTMLElement=HTMLElement>(s:string)=>root.querySelector<T>(s)!;
  const field=el(".field"),svg=field.querySelector("svg")!;
  const share=el("[data-copy]"),download=el<HTMLAnchorElement>("[data-download]");
  const embed=el<HTMLTextAreaElement>("[data-embed-code]");
  const controls=root.querySelectorAll<HTMLButtonElement>("[data-axis]");
  const params=new URL(location.href).searchParams;
  const inputs={
    minCompletion:el<HTMLInputElement>("[data-min-completion]"),
    maxCost:el<HTMLInputElement>("[data-max-cost]"),
    maxTime:el<HTMLInputElement>("[data-max-time]"),
  };
  const keys=Object.keys(inputs) as (keyof Limits)[];
  const limits={} as Limits;
  const view:View={points:[],limits,price:params.get("axis")!=="time",pin:params.get("focus")};
  const buttons=Array.from(root.querySelectorAll<HTMLButtonElement>("[data-point],[data-without]"));
  const byId=(id?:string|null)=>view.points.find(d=>d.id===id);
  const buttonFor=(id:string)=>el<HTMLButtonElement>('[data-point="'+id+'"]');
  const modelLink=el<HTMLAnchorElement>(".selected-model");
  const scopeLabel=el("[data-chart-scope]");
  let scope:Scope;

  function syncUrl(){
    const url=new URL(location.href);
    const update=(key:string,value:string|null)=>value===null?url.searchParams.delete(key):url.searchParams.set(key,value);
    update("axis",view.price?null:"time");
    update("focus",view.pin);
    for(const key of keys)update(key,limits[key]===+inputs[key].defaultValue?null:String(limits[key]));
    if(url.href!==location.href)history.replaceState(history.state,"",url);
  }
  function preview(id?:string){
    const d=byId(id)??byId(view.pin)??view.points[0];
    for(const b of buttons){
      const key=b.dataset.point??b.dataset.without;
      b.setAttribute("aria-pressed",String(key===view.pin));
      b.toggleAttribute("data-preview",!!id&&key===id);
    }
    modelLink.textContent=d.name+" →";
    modelLink.href=studyUrl("#model-"+d.id).href;
    modelLink.style.color=colors[d.id];
    el("[data-passes]").textContent=d.n+"/"+d.tasks+" · "+pct(d);
    el("[data-price]").textContent=cents(d.cost);
    el("[data-speed]").textContent=d.time.toFixed(1)+" s";
    el("[data-quality]").textContent=d.met+" / "+d.required;
    el("[data-ungraded]").textContent=d.ungraded?" · "+d.ungraded+" ungraded":"";
  }
  function draw(){
    const w=field.clientWidth,h=field.clientHeight;
    if(!w||!h||!view.points.length)return;
    const mobile=w<690,size=mobile?10:12;
    const {points,price}=view;
    for(const d of points){
      const tag=buttonFor(d.id).querySelector<HTMLElement>(".label")!;
      tag.querySelector("b")!.textContent=mobile?smallNames[d.id]:d.name;
      tag.querySelector(".score")!.textContent=mobile?pct(d):metrics(d);
    }
    const plot=layout(view,w,h,d=>{
      const tag=buttonFor(d.id).querySelector<HTMLElement>(".label")!;
      return {w:tag.offsetWidth+3,h:tag.offsetHeight};
    });
    const {zone,left,right,top,bottom,path,labels}=plot;
    const grid=[`<rect x="${zone.x}" y="${zone.y}" width="${zone.w}" height="${zone.h}" fill="#eaf8f3"/>`];
    for(const tick of plot.xticks)grid.push(line(tick.x,top,tick.x,bottom),label(tick.x,bottom+21,tick.label,size));
    for(const tick of plot.yticks)grid.push(line(left,tick.y,right,tick.y),label(left-7,tick.y+4,tick.label,size,"end"));
    grid.push(line(plot.threshold,top,plot.threshold,plot.target,"#94c4bc"),line(zone.x,plot.target,zone.x+zone.w,plot.target,"#94c4bc"));
    if(path)grid.push(`<path stroke="#7651c2" stroke-width="2.2" stroke-dasharray="6 5" stroke-linecap="round" fill="none" d="${path}"/>`);
    for(const {d,x,y,box,tx,ty,leader} of labels){
      const b=buttonFor(d.id),tag=b.querySelector<HTMLElement>(".label")!;
      b.style.left=x+"px";b.style.top=y+"px";
      tag.style.textAlign=x>box.x+box.w?"right":"left";
      tag.style.left=(box.x-x+b.offsetWidth/2)+"px";
      tag.style.top=(box.y-y+b.offsetHeight/2)+"px";
      if(leader)grid.push(line(x,y,tx,ty,colors[d.id],1.05));
    }
    svg.innerHTML=grid.join("");
    el(".target").textContent="Green shows the completion and "+(price?"cost":"time")+" limits."+
      (path?" The dashed line connects the best observed trade-offs.":"")+" The horizontal scale is logarithmic.";
  }

  // Only the two default charts have permanent static assets. Render other
  // selections on demand, without encoding a large image on each keystroke.
  let pending:number;
  function prepareAsset(){
    if(!download.hasAttribute("href"))download.href=chartPng(view,scopeLabel.textContent!,root.dataset.date!);
  }
  function updateExports(){
    clearTimeout(pending);
    const custom=scope.kind!=="all"||scope.open||view.pin||keys.some(key=>limits[key]!==+inputs[key].defaultValue);
    const axis=view.price?"cost":"speed";
    download.download=["business-bench",scope.id,scope.open?"open":null,axis,view.pin].filter(Boolean).join("-")+".png";
    if(custom){
      download.removeAttribute("href");
      pending=window.setTimeout(prepareAsset,160);
    }else download.href=view.price?"/study-104.png":"/study-104-speed.png";
  }
  download.addEventListener("click",prepareAsset);
  download.addEventListener("contextmenu",prepareAsset);
  el("[data-embed-chart]").addEventListener("click",()=>{
    prepareAsset();
    const link=document.createElement("a"),img=document.createElement("img");
    link.href=studyUrl("#chart").href;link.rel="noreferrer";
    img.src=download.href;
    img.alt="Business Bench · "+scopeLabel.textContent+" · Completion vs "+(view.price?"cost per pass":"response time")+
      (view.pin?" · "+byId(view.pin)!.name:"");
    img.style.cssText="max-width:100%;height:auto";img.loading="lazy";img.referrerPolicy="no-referrer";
    link.append(img);embed.value=link.outerHTML;
  },true);
  function render(){
    const {price,points}=view;
    if(!points.length)return;
    if(!byId(view.pin))view.pin=null;
    syncUrl();
    for(const b of buttons){
      const d=byId(b.dataset.point??b.dataset.without);
      b.hidden=!d||Boolean(b.dataset.without)!==(price&&d.cost===null);
      if(!b.hidden&&d){
        b.style.setProperty("--model",colors[d.id]);
        b.setAttribute("aria-label",d.name+", "+d.n+" of "+d.tasks+" passed, "+(d.cost===null?"no cost per pass":cents(d.cost)+" per pass")+", "+d.time.toFixed(1)+" seconds median");
      }
    }
    el(".missing").hidden=!price||points.every(d=>d.cost!==null);
    for(const b of controls)b.setAttribute("aria-pressed",String(price===(b.dataset.axis==="cost")));
    el(".guide").textContent="Select a model to pin it. "+(price?"Lower cost is to the left.":"Faster responses are to the right.");
    el(".axis-title").textContent=axisTitle(price);
    el("[data-best]").textContent=price?"↖ Lower cost · More passes":"Faster responses · More passes ↗";
    const suitable=matches(view);
    el(".matches").classList.toggle("empty",!suitable.length);
    el("[data-match-count]").textContent=suitable.length+" of "+points.length+" models "+(suitable.length===1?"meets":"meet")+" all three limits";
    el("[data-matches-list]").textContent=suitable.length?suitable.map(d=>d.name).join(" · "):"No matches. Try raising a limit or lowering the minimum completion.";
    preview();draw();updateExports();
  }

  for(const key of keys){
    const input=inputs[key];
    input.value=params.get(key)??input.defaultValue;
    if(!input.validity.valid||!Number.isFinite(input.valueAsNumber))input.value=input.defaultValue;
    limits[key]=input.valueAsNumber;
    input.oninput=()=>{
      if(input.validity.valid&&Number.isFinite(input.valueAsNumber)){
        limits[key]=input.valueAsNumber;render();
      }
    };
    input.onblur=()=>input.value=String(limits[key]);
  }
  el("[data-reset-targets]").onclick=()=>{
    for(const key of keys){inputs[key].value=inputs[key].defaultValue;limits[key]=inputs[key].valueAsNumber}
    render();
  };
  for(const b of controls)b.onclick=()=>{view.price=b.dataset.axis==="cost";render()};
  for(const b of buttons){
    const id=(b.dataset.point??b.dataset.without)!;
    b.onclick=()=>{view.pin=view.pin===id?null:id;syncUrl();preview();updateExports()};
    b.onfocus=()=>{if(b.matches(":focus-visible"))preview(id)};
    b.onblur=()=>preview();
    b.onpointerenter=e=>{if(e.pointerType==="mouse")preview(id)};
    b.onpointerleave=e=>{if(e.pointerType==="mouse")preview()};
  }
  modelLink.onclick=()=>{modelLink.href=studyUrl(modelLink.hash).href};
  let timer:number;
  share.onclick=async()=>{
    const href=studyUrl("#chart").href;
    try{
      await navigator.clipboard.writeText(href);
      const span=share.querySelector("span")!;
      span.textContent="Copied";clearTimeout(timer);timer=window.setTimeout(()=>span.textContent="Share",2000);
    }catch{
      const input=el<HTMLInputElement>(".manual");input.hidden=false;input.value=href;input.focus();input.select();input.onblur=()=>input.hidden=true;
    }
  };
  onScope(next=>{
    scope=next;
    view.points=scope.scores.map(d=>({id:d.id,name:d.name,n:d.passed,tasks:scope.n,time:d.median,cost:d.cost,
      met:d.met,required:d.required,ungraded:d.ungraded}));
    root.dataset.frontier=JSON.stringify(view.points);
    const count=scope.n*view.points.length;
    scopeLabel.textContent=[scope.kind==="all"?null:scope.label,scope.open?"Open weights":null,view.points.length+" models",
      scope.n+" file task"+(scope.n===1?"":"s"),count+" attempts"].filter(Boolean).join(" · ");
    el(".interactive").hidden=false;el(".switch").hidden=false;el("[data-fallback]").hidden=true;share.hidden=false;
    render();
  });
  new ResizeObserver(draw).observe(field);void document.fonts.ready.then(draw);
}
