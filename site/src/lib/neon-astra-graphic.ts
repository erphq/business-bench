import sharp from "sharp";
import { astra, cents, colour, matchup, neon, result, usd } from "./neon-astra";
import { studyDate, taskCount } from "./study104";

// Keep the full resolution embed and its social card in sync.
export async function renderComparison(scale: 1 | 2) {
  const ink="#14233a", muted="#516077", line="#dce3ec", label="#344760";
  const text=(x:number,y:number,s:string,size:number,fill=ink,weight=400,end=false,serif=false)=>
    `<text x="${x}" y="${y}" text-anchor="${end?"end":"start"}" font-family="${serif?"Georgia,serif":"Arial,sans-serif"}" font-weight="${weight}" font-size="${size}" fill="${fill}">${s.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;
  const rect=(x:number,y:number,w:number,h:number,fill:string,r=0)=>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}"/>`;
  const drawing=[
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">',
    rect(0,0,1200,630,"white"),rect(46,32,36,36,ink,7),
    rect(55,51,4,9,"white"),rect(62,46,4,14,"#93baff"),rect(69,40,4,20,"white"),
    text(94,60,"Business Bench",29,ink,700,false,true),
    text(1154,58,studyDate+"   /   businessbench.org",20,muted,400,true),
    text(44,135,matchup,52,ink,400,false,true),
    text(46,182,`Neon passed ${result.extra} more tasks for an extra ${usd(result.premium)} across ${taskCount} attempts per model.`,27,ink),
    rect(46,213,1108,1,line),
    text(46,252,"Model",20,muted),text(326,252,"Total API spend",20,muted),
    text(833,252,"Passed",20,muted,400,true),text(991,252,"Cost / pass",20,muted,400,true),
    text(1154,252,"Median time",20,muted,400,true),
  ];
  for(const [i,m] of [neon,astra].entries()){
    const y=307+i*64, c=i===0?colour.neon:colour.astra;
    drawing.push(text(46,y,m.name,27,c,700),rect(326,y-23,280,26,"#edf1f7",4),
      rect(326,y-23,280*m.totalUsd/neon.totalUsd,26,c,4),text(719,y,usd(m.totalUsd),25,ink,700,true),
      text(833,y,m.passed+"/"+taskCount,24,ink,700,true),text(991,y,cents(m.costPerPass!),24,ink,400,true),
      text(1154,y,m.median.toFixed(1)+" s",24,ink,400,true));
  }
  drawing.push(rect(46,401,1108,1,line),
    text(46,446,"Where did the extra money go?",27,ink,700),
    text(1154,446,usd(result.perExtra)+" per net extra pass",24,label,700,true),
    rect(46,466,1108,22,line,4),rect(46,466,1108*result.both.fraction,22,colour.neon,4),
    text(46,527,(100*result.both.fraction).toFixed(1)+"% of the spending gap came from the "+result.both.count+" tasks both models passed.",24,ink),
    text(46,582,"One response per task, no tools. Costs include failures. We calculated differences before rounding.",20,muted),"</svg>");
  const bytes=await sharp(Buffer.from(drawing.join("")),{density:216}).resize(1200*scale,630*scale).png().toBuffer();
  return new Response(new Uint8Array(bytes),{headers:{"Content-Type":"image/png"}});
}
