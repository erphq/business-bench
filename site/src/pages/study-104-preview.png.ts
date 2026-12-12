import study from "@/data/study104-display.json";
import sharp from "sharp";
import { studyRows, studyDate, taskCount } from "@/lib/study104";

// Social cards use the same axes as the default view, with short labels for legibility.
const labels:Record<string,[string,string,number,number]> = {
  "astra":["GPT-6.3 Astra","#5930c9",-16,-10],
  "fable":["Claude Fable 5.2","#a54018",-14,22],
  "sonnet":["Claude Sonnet 5.5","#a54018",16,15],
  "neon":["Gemini 4 Neon","#155ed2",16,-10],
  "deepseek-flash":["DeepSeek V4.1 Flash","#03776f",16,26],
  "kimi":["Kimi K3.1 Pro","#285f87",-16,9],
  "qwen-35b":["Qwen4 35B A3B","#6d518b",16,7],
};
const ink="#142338",muted="#52647b";
const text=(x:number,y:number,s:string,size=18,c=muted,anchor="start",bold=false)=>
  `<text x="${x}" y="${y}" fill="${c}" font-size="${size}" text-anchor="${anchor}" font-weight="${bold?700:400}">${s}</text>`;
export async function GET(){
  const L=88,R=1145,T=193,B=527;
  const x=(v:number)=>L+Math.log(v/.007)/Math.log(.65/.007)*(R-L);
  const y=(v:number)=>B-(v-.5)*2*(B-T);
  const pts=studyRows.map(r=>({...r,x:x(r.costPerPass!),y:y(r.rate)}));
  const best=pts.filter(a=>!pts.some(b=>b.costPerPass!<=a.costPerPass!&&b.passed>=a.passed&&(b.costPerPass!<a.costPerPass!||b.passed>a.passed))).sort((a,b)=>a.x-b.x);
  const parts=[
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" font-family="Arial, sans-serif">',
    '<rect width="1200" height="630" fill="white"/><rect x="42" y="30" width="37" height="37" fill="#142338" rx="7"/>',
    '<path d="M53 57v-8 M60 57V43 M67 57V38" stroke="white" stroke-width="4"/>',
    text(92,58,"Business Bench",28,ink,"start",true),text(1150,57,pts.length+" models · "+taskCount+" file tasks · "+pts.length*taskCount+" attempts   /   "+studyDate,20,muted,"end"),
    '<text x="42" y="125" fill="#142338" font-size="49" font-family="Georgia,serif">'+study.title+'</text>',
    text(43,169,"Tasks passed ↑",19,ink,"start",true),text(R,169,"↖ More passes at lower cost",19,"#067567","end",true),
    `<rect x="${L}" y="${T}" width="${x(.10)-L}" height="${y(.8)-T}" fill="#e8f8f3"/>`,
  ];
  for(const v of [.01,.02,.03,.05,.1,.2,.3,.5]){
    parts.push(`<path d="M${x(v)} ${T}V${B}" stroke="#d9e1ec"/>`,text(x(v),B+27,Math.round(100*v)+"¢",17,muted,"middle"));
  }
  for(let t=50;t<=100;t+=10){
    parts.push(`<path d="M${L} ${y(t/100)}H${R}" stroke="#d9e1ec"/>`,text(L-10,y(t/100)+6,t+"%",17,muted,"end"));
  }
  let curve="M"+best[0].x+" "+best[0].y;
  for(let i=1;i<best.length;i++){
    const a=best[i-1],b=best[i],dx=b.x-a.x,dy=b.y-a.y;
    curve+=" C"+[a.x+.32*dx,a.y+.54*dy,b.x-.4*dx,b.y-.11*dy,b.x,b.y].join(" ");
  }
  parts.push(`<path d="${curve}" fill="none" stroke="#8164c8" stroke-width="2.4" stroke-dasharray="6 5"/>`);
  for(const d of pts){
    const [name,color,dx,dy]=labels[d.id];
    parts.push(`<circle cx="${d.x}" cy="${d.y}" r="10" fill="${color}" stroke="white" stroke-width="3"/>`,
      text(d.x+dx,d.y+dy,name+"  "+(100*d.rate).toFixed(1)+"%",19,color,dx<0?"end":"start",true));
  }
  parts.push(text(44,601,"One reply per task · No tools · Cost includes failures",18),
    text(R,601,"Cost per pass in US cents →",19,ink,"end",true),"</svg>");
  const png=await sharp(Buffer.from(parts.join(""))).png().toBuffer();
  return new Response(new Uint8Array(png),{headers:{"Content-Type":"image/png"}});
}
