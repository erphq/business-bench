import sharp from "sharp";
import { extendedRows, frontierDate, frontierRows } from "./frontier";

const ink="#142338", mid="#49596d", purple="#603dca", blue="#859ab6";
function text(x:number,y:number,s:string,size:number,color=ink,bold=false,end=false,serif=false) {
  return `<text x="${x}" y="${y}" text-anchor="${end?"end":"start"}" fill="${color}" font-weight="${bold?700:400}" font-family="${serif?"Georgia,serif":"Arial,sans-serif"}" font-size="${size}">${s.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;
}
const rect=(x:number,y:number,w:number,h:number,fill:string,rx=0)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" rx="${rx}"/>`;
const price=(n:number)=>"$"+n.toFixed(n<0.1?4:3);
export async function limitChart(preview=false) {
  const rows=extendedRows.map(high=>({high,base:frontierRows.find(r=>r.model===high.model)!}));
  const parts=[
    '<svg width="1200" height="630" viewBox="0 0 1200 630" xmlns="http://www.w3.org/2000/svg">',
    rect(0,0,1200,630,"white"),rect(42,25,34,34,ink,7),rect(50,42,4,9,"white"),rect(57,37,4,14,"#74abff"),rect(64,32,4,19,"white"),
    text(87,52,"Business Bench",30,ink,false,false,true),
    text(1158,49,"businessbench.org/research  ·  "+frontierDate,21,mid,false,true),
    text(42,114,"How many business tasks did each model finish?",49,ink,false,false,true),
    text(42,150,"Eight tasks at two output limits  ·  One response per task at each limit  ·  No tools",23,mid),
    text(42,200,"Model",20,mid),text(357,200,"8,192 tokens",20,mid,true),text(650,200,"32,768 tokens",20,purple,true),
    text(1158,200,"Cost by limit (USD)",20,mid,false,true),
    rect(42,215,1116,1,"#ced5df"),
  ];
  rows.forEach(({high,base},i)=>{
    const step=315/rows.length, y=216+(i+.5)*step;
    if(i%2===1)parts.push(rect(30,y-step/2,1140,step,"#f6f8fc",6));
    parts.push(text(42,y+7,high.name,high.name.length>21?20:22,ink,true));
    [base,high].forEach((r,index)=>{
      const x=index?650:357, color=index?purple:blue;
      for(let j=0;j<8;j++)parts.push(rect(x+23*j,y-11,20,22,j<r.passed?color:"#e2e8f1",3));
      parts.push(text(x+244,y+7,`${r.passed}/8`,22,index?purple:ink,true,true));
    });
    parts.push(text(1158,y+7,price(base.totalUsd)+" → "+price(high.totalUsd),21,ink,false,true));
  });
  parts.push(rect(42,532,1116,1,"#ced5df"),
    text(42,567,"A file passes only if it meets every requirement. A response cut off at the limit counts as a failure.",21,ink),
    text(42,603,"OpenRouter charges include failures. Caching and variation between runs can change costs and scores.",20,mid),
    "</svg>");
  const png=await sharp(Buffer.from(parts.join("")),{density:preview?72:144}).png().toBuffer();
  return new Response(new Uint8Array(png),{headers:{"Content-Type":"image/png"}});
}
