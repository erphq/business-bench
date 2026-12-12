import { money, percent } from "./format-study";
import type { Scope } from "./study-scope";

type Score = Scope["scores"][number];
export type Match = {
  scope: Scope;
  left: Score;
  right: Score;
  groups: { label: string; count: number }[];
  date: string;
};

// Draw from the same ordered comparison that supplies the on-screen summaries.
// No external images or fonts are needed, so the canvas can be exported offline.
function pairImage({ scope, left, right, groups, date }: Match) {
  const canvas = document.createElement("canvas");
  canvas.width = 2400;
  canvas.height = 1400;
  const ctx = canvas.getContext("2d")!;
  ctx.scale(2, 2);
  const ink = "#142338", muted = "#536477", rule = "#dce3ec";
  const colors = ["#633fd2", "#aabbd3", "#00796e", "#e3e8ef"];
  function box(x:number,y:number,w:number,h:number,color:string,r=0) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(x,y,w,h,r);
    ctx.fill();
  }
  function label(x:number,y:number,text:string,size:number,color=ink,bold=false,end=false,maxWidth=1116,serif=false) {
    ctx.font = (bold?"bold ":"")+size+"px "+(serif?"Georgia, serif":"Arial, sans-serif");
    ctx.fillStyle = color;
    ctx.textAlign = end?"right":"left";
    ctx.fillText(text,x,y,maxWidth);
  }
  const n = scope.n;
  box(0,0,1200,700,"white");
  box(42,29,40,40,ink,8);
  [10,16,22].forEach((height,i)=>box(52+8*i,60-height,5,height,i===1?"#91bfff":"white"));
  label(96,61,"Business Bench",34,ink,false,false,400,true);
  label(1158,57,"businessbench.org/completion/104   ·   "+date,22,muted,false,true);
  label(42,132,left.name+" vs "+right.name,46,ink,false,false,1116,true);
  label(42,176,[scope.label,scope.open?"Open weights only":"",n+(n===1?" task":" tasks"),"One reply, no tools","32,768-token limit"].filter(Boolean).join("   ·   "),23,muted);
  label(42,230,"Model",20,muted);
  label(385,230,"Completion rate",20,muted);
  label(785,230,"Passed",20,muted,false,true);
  label(956,230,"Median time",20,muted,false,true);
  label(1158,230,"Cost per pass",20,muted,false,true);
  box(42,246,1116,1,rule);
  [left,right].forEach((row,i)=>{
    const y=289+i*66, color=colors[i*2];
    label(42,y,row.name,24,color,true,false,319);
    box(385,y-18,174,20,"#e8edf4",4);
    if(row.rate)box(385,y-18,174*row.rate,20,color,4);
    label(672,y,percent(row.rate),24,color,true,true);
    label(785,y,row.passed+"/"+n,24,ink,false,true);
    label(956,y,row.median.toFixed(1)+" s",24,ink,false,true);
    label(1158,y,row.cost===null?"No passes":money(row.cost),24,ink,true,true);
    box(42,y+24,1116,1,rule);
  });
  label(42,431,"How often did both models pass?",31,ink,false,false,710,true);
  label(1158,428,"One square per task, grouped by outcome",20,muted,false,true);
  let pos=0;
  const columns=n>52?26:n>26?18:14;
  const step=n>52?28:n>26?37:48;
  groups.forEach(({label:name,count},i)=>{
    for(let j=0;j<count;j++,pos++)box(42+(pos%columns)*step,464+Math.floor(pos/columns)*step,step-4,step-4,colors[i],4);
    const y=478+i*32;
    box(766,y-16,18,18,colors[i],3);
    label(796,y,name,20,ink,false,false,302);
    label(1158,y,String(count),22,ink,true,true);
  });
  box(42,604,1116,1,rule);
  label(42,640,n===1?"This single task cannot establish a general ranking.":n<10?"Small sample. A task passed only if every mandatory check passed.":"A task passed only if every mandatory check passed.",21);
  label(42,673,"Median time includes failures. Cost per pass divides all OpenRouter charges in USD by passes.",21,muted);
  return canvas;
}

// Each comparison owns one temporary URL. Discard asynchronous results from older selections.
export function pairDownload(link: HTMLAnchorElement) {
  let current = "", objectURL = "";
  return (match: Match) => {
    const {scope,left,right} = match;
    const pair = left.id+"-vs-"+right.id;
    const key = pair+"-"+scope.id+(scope.open?"-open":"");
    if (current===key) return;
    current = key;
    if (objectURL) { URL.revokeObjectURL(objectURL); objectURL=""; }
    link.download = "business-bench-"+key+".png";
    if (scope.kind==="all" && !scope.open && left.id < right.id) {
      link.href = "/study-104/pairs/"+pair+".png";
      return;
    }
    link.removeAttribute("href");
    pairImage(match).toBlob(blob=>{
      if (current!==key || !blob) return;
      objectURL = URL.createObjectURL(blob);
      link.href = objectURL;
    },"image/png");
  };
}
