import sharp from "sharp";
import { basket, processes, processCost, processRates } from "@/lib/process-costs";
import { checked } from "@/lib/pricing";
import { dateLabel } from "@/lib/model-comparison";

const ink = "#142338", muted = "#52647c", accent = "#6238cf";
const svgText = (x:number,y:number,txt:string,sz:number,color=ink,weight=400,align="start",font="Arial") =>
  `<text x="${x}" y="${y}" font-size="${sz}" fill="${color}" font-weight="${weight}" text-anchor="${align}" font-family="${font}">${txt.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;
const rect = (x:number,y:number,w:number,h:number,color:string,rx=0,opacity=1) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${color}" opacity="${opacity}"/>`;
const fmt = (n:number) => "$"+n.toFixed(2);

export async function GET() {
  const rows = processRates, W = 1700, first = 292, step = 51;
  const foot = first + (rows.length - 0.5)*step + 12, H = Math.ceil(foot + 145);
  const max = Math.max(...rows.flatMap(r => processes.map(g => processCost(r,g))));
  const scale = Math.max(...rows.map(r=>processCost(r,basket)));
  const cacheShare = 100*basket.cached / (basket.input+basket.cached);
  const parts = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`,
    rect(0,0,W,H,"white"), rect(45,30,42,42,ink,9),
    rect(55,51,5,12,"white"),rect(64,46,5,17,"#74abff"),rect(73,39,5,24,"white"),
    svgText(102,64,"Business Bench",37,ink,400,"start","Georgia"),
    svgText(1652,62,"businessbench.org/pricing    ·    "+dateLabel(checked),24,muted,400,"end"),
    svgText(44,144,"What would 100 business tasks cost?",65,ink,400,"start","Georgia"),
    svgText(46,186,`Estimated token cost per 100 attempts in USD   ·   Same historical token counts for all ${rows.length} models   ·   No new model runs`,26,muted),
    svgText(46,240,"AI model",23,muted,700),
    svgText(401,240,"All processes",22,muted,700),
    svgText(643,240,basket.tasks+" tasks",20,muted,400,"end"),
    rect(46,260,1607,1,"#cdd6e4"),
  ];
  const col = (j:number) => 737 + j*140;
  processes.forEach((group,j) => {
    parts.push(svgText(col(j),229,group.label,group.label.length>10 ? 19 : 21,muted,700,"middle"),
      svgText(col(j),250,group.tasks+" tasks",17,muted,400,"middle"));
  });
  rows.forEach((r,i) => {
    const y = first+i*step, value = processCost(r,basket), color = i ? ink : accent;
    const suffix = r.offPeak ? "*" : r.discount ? "†" : "";
    if (!i || i%2===0) parts.push(rect(30,y-25,1640,50,i ? "#f7f9fc" : "#f1edff",7));
    parts.push(svgText(46,y+8,r.name+suffix,24,color,700),
      rect(401,y-11,143,22,"#e9eef5",3), rect(401,y-11,143*value/scale,22,i ? "#8299ba":accent,3),
      svgText(643,y+8,fmt(value),24,color,700,"end"));
    processes.forEach((g,j) => {
      const cost = processCost(r,g);
      parts.push(rect(col(j)-66,y-20,132,40,i ? "#6294d9" : "#7950ec",5,0.035+cost/max*0.29),
        svgText(col(j),y+8,fmt(cost),23,color,i?400:700,"middle"));
    });
  });
  parts.push(rect(46,foot,1607,1,"#cdd6e4"),
    svgText(46,foot+36,`Usage from ${basket.n.toLocaleString("en-US")} attempts on 28–29 Sep 2026, including failures. ${cacheShare.toFixed(1)}% of input tokens were cached. Actual usage varies by model.`,23,muted),
    svgText(46,foot+71,"OpenRouter base rates for input, cache reads and output. Excludes cache writes, tools and long-context premiums.",23,muted),
    svgText(46,foot+106,"* DeepSeek weekend rates.   † Published route discounts included.   Darker cells indicate higher cost.   Overall cost is weighted by task count.",22,muted),
    "</svg>");
  const png = await sharp(Buffer.from(parts.join("")), {density:144}).png().toBuffer();
  return new Response(new Uint8Array(png), {headers:{"Content-Type":"image/png"}});
}
