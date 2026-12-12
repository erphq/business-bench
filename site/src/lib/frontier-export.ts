// Shared geometry for the interactive chart and its portable PNG.
export type Point={id:string;name:string;n:number;tasks:number;time:number;cost:number|null;met:number;required:number;ungraded:number};
export type Limits={minCompletion:number;maxCost:number;maxTime:number};
export type View={points:Point[];price:boolean;limits:Limits;pin:string|null};
type Box={x:number;y:number;w:number;h:number};
export const colors:Record<string,string>={astra:"#5930c9",sonnet:"#ae4d1e",fable:"#a54018",neon:"#155ed2","deepseek-flash":"#03776f",kimi:"#285f87","qwen-35b":"#6d518b"};
export const smallNames:Record<string,string>={astra:"GPT-6.3 Astra",sonnet:"Sonnet 5.5",fable:"Fable 5.2",neon:"Gemini 4 Neon","deepseek-flash":"DeepSeek V4.1",kimi:"Kimi K3.1 Pro","qwen-35b":"Qwen4 35B"};
export const cents=(usd:number|null)=>usd===null?"No passes":(usd*100).toFixed(usd<.01?3:2)+"¢";
export const pct=(d:Point)=>(d.n*100/d.tasks).toFixed(1)+"%";
export const metrics=(d:Point)=>pct(d)+"  ·  "+cents(d.cost)+"  ·  "+d.time.toFixed(1)+"s";
export const matches=({points,limits}:View)=>points.filter(d=>d.n*100/d.tasks>=limits.minCompletion&&d.cost!==null&&d.cost*100<=limits.maxCost&&d.time<=limits.maxTime);
export const axisTitle=(price:boolean)=>price?"Cost per pass (US cents) →":"Faster median response →";
const closest=(x:number,from:number,to:number)=>Math.min(to,Math.max(from,x));
const overlap=(a:Box,b:Box,space:number)=>Math.max(0,Math.min(a.x+a.w+space,b.x+b.w+space)-Math.max(a.x,b.x))*Math.max(0,Math.min(a.y+a.h+space,b.y+b.h+space)-Math.max(a.y,b.y));

export function layout({points,price,limits}:View,w:number,h:number,measure:(d:Point)=>{w:number;h:number}){
  const mobile=w<690;
  const left=mobile?37:57,right=w-(mobile?19:28),top=mobile?21:25,bottom=h-32;
  const visible=points.filter(d=>!price||d.cost!==null);
  const value=(d:Point)=>price?d.cost!:d.time;
  const min=Math.min(price ? .007 : 8,...visible.map(d=>value(d)*.87));
  const max=Math.max(price ? .65 : 120,...visible.map(d=>value(d)*1.1));
  const x=(v:number)=>left+Math.log(price?v/min:max/v)/Math.log(max/min)*(right-left);
  const floor=Math.min(50,...points.map(d=>d.tasks<5?0:Math.floor(d.n*10/d.tasks)*10));
  const y=(v:number)=>bottom-(v-floor)/(100-floor)*(bottom-top);
  const limit=price?limits.maxCost/100:limits.maxTime;
  const threshold=x(closest(limit,min,max)),target=y(Math.max(floor,limits.minCompletion));
  const dots=visible.map(d=>({d,value:value(d),x:x(value(d)),y:y(d.n*100/d.tasks)}));
  const front=dots.filter(a=>!dots.some(b=>b.value<=a.value&&b.d.n>=a.d.n&&(b.value<a.value||b.d.n>a.d.n))).sort((a,b)=>a.x-b.x);
  const zone={x:price?left:threshold,y:top,w:price?threshold-left:right-threshold,h:target-top};
  const ticks=price?[.0003,.001,.002,.003,.005,.01,.02,.03,.05,.1,.2,.3,.5,1]:[150,120,100,75,60,45,30,20,15,10,8,6,4,3];
  const xticks:{x:number;label:string}[]=[];
  for(const t of ticks){
    if(t<min||t>max||xticks.some(a=>Math.abs(a.x-x(t))<(mobile?39:57)))continue;
    xticks.push({x:x(t),label:price?+(t*100).toFixed(2)+"¢":t+"s"});
  }
  const yticks=[];
  for(let t=100;t>=floor;t-=floor<30?20:10)yticks.push({y:y(t),label:t+"%"});
  const curve:Box[]=[];
  let path="";
  if(front.length>1){
    path="M"+front[0].x+" "+front[0].y;
    for(let i=1;i<front.length;i++){
      const a=front[i-1],b=front[i],dx=b.x-a.x,dy=b.y-a.y;
      const [cx1,cy1,cx2,cy2]=price?[.32,.54,.6,.89]:[.4,.11,.68,.46];
      for(let k=0;k<=32;k++){
        const t=k/32,u=1-t;
        const progress=(first:number,second:number)=>3*u*u*t*first+3*u*t*t*second+t*t*t;
        curve.push({x:a.x+dx*progress(cx1,cx2)-2,y:a.y+dy*progress(cy1,cy2)-2,w:4,h:4});
      }
      path+=" C"+[a.x+cx1*dx,a.y+cy1*dy,a.x+cx2*dx,a.y+cy2*dy,b.x,b.y].join(" ");
    }
  }
  // Move the labels, never the data. Dense ties may need two or more rows of callouts.
  const boxes:Box[]=[],obstacles=dots.map(a=>({x:a.x-12,y:a.y-12,w:24,h:24}));
  const density=(a:typeof dots[number])=>dots.filter(b=>Math.abs(a.y-b.y)<70&&Math.abs(a.x-b.x)<180).length;
  const labels=[...dots].sort((u,v)=>density(v)-density(u)).map(a=>{
    const {w:tw,h:th}=measure(a.d);
    let best:Box={x:0,y:0,w:tw,h:th},score=Infinity;
    const fit=(dx:number,dy:number,extra:number)=>{
      const b={x:closest(a.x+dx,left+2,w-tw-1),y:closest(a.y+dy,2,bottom-th-3),w:tw,h:th};
      const endX=closest(a.x,b.x,b.x+tw),endY=closest(a.y,b.y,b.y+th);
      const penalty=boxes.reduce((sum,t)=>sum+overlap(t,b,6),0)+obstacles.reduce((sum,t)=>sum+overlap(t,b,4),0);
      if(penalty*1000>=score)return;
      const crossing=curve.reduce((sum,t)=>sum+Number(overlap(t,b,1)>0),0);
      const n=penalty*1000+Math.min(crossing*6,48)+Math.hypot(a.x-endX,a.y-endY)+.07*Math.hypot(a.x-b.x-tw/2,a.y-b.y-th/2)+extra;
      if(n<score){score=n;best=b}
    };
    for(const dist of [19,32,50,72,96,125,155,195,235,280,325]){
      for(const align of [.5,0,1,.25,.75]){
        const delta=2*Math.abs(.5-align);
        fit(dist,-th*align,delta);fit(-dist-tw,-th*align,delta+.1);
        fit(-tw*align,dist,delta+6);fit(-tw*align,-dist-th,delta+6);
      }
    }
    if(score>=1000){
      for(let dy=3;dy<bottom-th;dy+=th+6)for(let dx=left+2;dx<w-tw;dx+=tw+6)fit(dx-a.x,dy-a.y,0);
    }
    boxes.push(best);
    const tx=closest(a.x,best.x,best.x+tw),ty=closest(a.y,best.y,best.y+th);
    return {...a,box:best,tx,ty,leader:Math.hypot(a.x-tx,a.y-ty)>25};
  });
  return {left,right,top,bottom,zone,xticks,yticks,path,labels,threshold,target};
}

// No remote assets or rendering service. A custom embed contains the actual PNG,
// so the image remains valid on other sites after the original tab closes.
export function chartPng(view:View,scope:string,date:string){
  const canvas=document.createElement("canvas");
  canvas.width=2400;canvas.height=1660;
  const ctx=canvas.getContext("2d")!;
  ctx.scale(2,2);
  const ink="#172239",muted="#53647b",green="#007466";
  const font=(size:number,bold=false)=>ctx.font=(bold?"600 ":"400 ")+size+'px "Inter",Arial,sans-serif';
  const text=(s:string,x:number,y:number,size:number,color=ink,bold=false,align:CanvasTextAlign="left")=>{
    font(size,bold);ctx.textAlign=align;ctx.fillStyle=color;ctx.fillText(s,x,y);
  };
  const line=(x:number,y:number,u:number,v:number,color="#dfe4ed")=>{
    ctx.strokeStyle=color;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.stroke();
  };
  const {price,points,pin,limits}=view;
  const chosen=matches(view);
  const plot=layout(view,1120,455,d=>{
    font(17,true);const title=ctx.measureText(d.name).width;
    font(15);return {w:Math.max(title,ctx.measureText(metrics(d)).width)+4,h:43};
  });
  const {zone,left,right,top,bottom,path,labels}=plot;
  ctx.fillStyle="#fff";ctx.fillRect(0,0,1200,830);
  ctx.fillStyle=ink;
  ctx.beginPath();ctx.roundRect(40,16,32,32,6);ctx.fill();
  [8,13,18].forEach((h,i)=>{
    ctx.fillStyle=i===1?"#74abff":"white";
    ctx.fillRect(48+6*i,41-h,4,h);
  });
  ctx.fillStyle=ink;ctx.font="bold 25px Georgia,serif";
  ctx.fillText("Business Bench",82,41);
  text(date,1160,41,17,muted,false,"right");
  ctx.fillStyle=ink;ctx.font="bold 33px Georgia,serif";ctx.textAlign="left";
  ctx.fillText("Model performance across business processes",40,92,680);
  text(scope,40,127,19,muted);
  const pinned=points.find(d=>d.id===pin);
  if(pinned){
    text(pinned.name+" · "+pinned.n+"/"+pinned.tasks+" passed",1160,92,20,colors[pinned.id],true,"right");
    text(metrics(pinned),1160,126,17,muted,false,"right");
  }
  text("Tasks passed ↑",40,168,16,muted,true);
  text(price?"↖ Lower cost · More passes":"Faster responses · More passes ↗",1160,168,16,green,true,"right");
  ctx.save();ctx.translate(40,175);
  ctx.fillStyle="#eaf8f3";ctx.fillRect(zone.x,zone.y,zone.w,zone.h);
  for(const tick of plot.xticks){line(tick.x,top,tick.x,bottom);text(tick.label,tick.x,bottom+24,15,muted,false,"center")}
  for(const tick of plot.yticks){line(left,tick.y,right,tick.y);text(tick.label,left-9,tick.y+5,15,muted,false,"right")}
  line(plot.threshold,top,plot.threshold,plot.target,"#94c4bc");
  line(zone.x,plot.target,zone.x+zone.w,plot.target,"#94c4bc");
  if(path){
    ctx.save();ctx.strokeStyle="#7651c2";ctx.lineWidth=2.2;ctx.setLineDash([6,5]);ctx.stroke(new Path2D(path));ctx.restore();
  }
  for(const p of labels)if(p.leader)line(p.x,p.y,p.tx,p.ty,"#889bb0");
  for(const {d,x,y,box} of labels){
    const focus=pin===d.id,color=colors[d.id];
    ctx.fillStyle=color;ctx.strokeStyle="white";ctx.lineWidth=3;
    ctx.beginPath();ctx.arc(x,y,focus?11:9,0,Math.PI*2);ctx.fill();ctx.stroke();
    if(focus){ctx.beginPath();ctx.arc(x,y,15,0,Math.PI*2);ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke()}
    ctx.fillStyle=focus?"#efeaff":"#ffffffdc";ctx.fillRect(box.x-3,box.y-2,box.w+6,box.h+4);
    text(d.name,box.x,box.y+16,17,focus?color:ink,true);
    text(metrics(d),box.x,box.y+37,15,color);
  }
  ctx.restore();
  text(axisTitle(price)+"   ·   Log scale",600,650,17,muted,true,"center");
  const missing=points.filter(d=>d.cost===null);
  const note=price&&missing.length?"No cost per pass for "+missing.map(d=>d.name).join(", ")+" (0 passed).":"Green shows the two plotted limits."+(path?" The dashed line connects the best observed trade-offs.":"");
  text(note,40,683,16,muted);
  line(40,703,1160,703);
  text(chosen.length+" of "+points.length+" meet all three limits",40,738,19,green,true);
  text("Completion ≥ "+limits.minCompletion+"%    ·    Cost ≤ "+limits.maxCost+"¢    ·    Median time ≤ "+limits.maxTime+"s",1160,738,17,ink,false,"right");
  const result=chosen.length?chosen.map(d=>smallNames[d.id]).join("   ·   "):"No matching models";
  text(result,40,770,16,ink,true);
  text("Cost and median time include failed attempts.",40,808,15,muted);
  text("businessbench.org",1160,808,16,"#6138c6",true,"right");
  return canvas.toDataURL("image/png");
}
