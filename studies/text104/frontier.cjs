/* Render both views directly from the same graded measurements. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {chromium}=require(execFileSync('python3',['-c','import playwright,pathlib;print(pathlib.Path(playwright.__file__).parent/"driver/package")'],{encoding:'utf8'}).trim());
const digest=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const site=path.resolve(__dirname,'../../site');
const display=require('../../site/src/data/study104-display.json');
const root=path.resolve(process.argv[2] || path.join(site,'../results/text-104-summary'));
fs.mkdirSync(root,{recursive:true});
const font=n=>fs.readFileSync(path.join(site,'node_modules/@fontsource-variable/'+n+'/files/'+n+'-latin-wght-normal.woff2')).toString('base64');
const rows=JSON.parse(fs.readFileSync(path.join(site,'src/data/study104.json'),'utf8'));
const names=require('./names.json'),plan=require('./plan.json'),n=104,q=597;
assert.equal(rows.length,n*7);
const models=plan.cells.map(id=>{
 const data=rows.filter(a=>a.cell===id);
 assert.equal(data.length,n);
 assert.deepEqual(data.map(a=>a.task),Object.keys(plan.tasks));
 assert.ok(data.every(a=>a.prompt_sha256===plan.tasks[a.task].prompt_sha256));
 const passed=data.filter(a=>a.passed).length;
 const sum=f=>data.reduce((s,a)=>s+f(a),0);
 const spend=sum(a=>a.reported_usd);
 const times=data.map(a=>a.seconds).sort((a,b)=>a-b);
 return {id,name:names[id],tasks:data.length,n:passed,spend,cost:spend/passed,time:(times[51]+times[52])/2,
   required:sum(a=>a.required),met:sum(a=>a.met??0),failed_checks:sum(a=>a.met===null?0:a.required-a.met),
   ungraded:sum(a=>a.met===null?a.required:0),pass_rate:passed/data.length};
}).sort((a,b)=>b.n-a.n||a.time-b.time);
assert.equal(models.length,7);
assert.equal(new Set(models.map(d=>d.id)).size,7);
assert.ok(models.every(d=>d.tasks===n&&d.required===q&&d.n/n===d.pass_rate&&d.n>0&&d.cost>0&&d.time>0&&Math.abs(d.cost*d.n-d.spend)<1e-6&&d.met+d.ungraded+d.failed_checks===q));
const W=1740,H=1270,L=137,R=1664,T=304,B=1032;
const ink='#13233a',muted='#455a74',teal='#087b72',grid='#dce3ed';
const esc=s=>(''+s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const txt=(x,y,s,size=20,w=470,c=ink,anchor='start',ls=0,f='BB',extra='')=>
 '<text x="'+x+'" y="'+y+'" fill="'+c+'" font-size="'+size+'" font-weight="'+w+'" text-anchor="'+anchor+'" letter-spacing="'+ls+'" font-family="'+f+'" '+extra+'>'+esc(s)+'</text>';
const rect=(x,y,w,h,c,r=0)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="'+c+'" rx="'+r+'"/>';
const line=(x,y,u,v,c=grid,sw=1.3,attr='')=>'<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+c+'" stroke-width="'+sw+'" '+attr+'/>';
const cents=c=>(100*c).toFixed(c<.01?3:2)+'¢';
const pct=d=>(100*d.n/n).toFixed(d.n===n?0:1)+'%';
const med=d=>d.time.toFixed(1)+'s';
const dot=(x,y,r,c,ext='')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'" '+ext+'/>';
const key=id=>({'astra':'#5432cc','sonnet':'#b14b1c','fable':'#b14b1c','neon':'#155dd6','deepseek-flash':'#03776f','kimi':'#23618c','qwen-35b':'#6e548e'})[id];
const serif='BBSerif';
function render(price) {
 const field=price?'cost':'time',lo=price ? .007 : 8,hi=price?1:140;
 const X=t=>L+(R-L)*Math.log(price ? t/lo : hi/t)/Math.log(hi/lo);
 const Y=p=>T+(B-T)*(1-p)/.50;
 const x0=X(price ? .10 : 30),y0=Y(.8);
 const data=models.map(d=>({...d,x:X(d[field]),y:Y(d.pass_rate)}));
 const front=data.filter(d=>!data.some(e=>e[field]<=d[field] && e.n>=d.n && (e[field]<d[field]||e.n>d.n))).sort((a,b)=>a.x-b.x);
 const axis=price?'COST PER PASSED TASK (US CENTS)':'FASTER MEDIAN RESPONSE';
 const elements=['<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-labelledby="title summary">',
 '<title id="title">'+esc(display.title)+'</title><desc id="summary">'+data.map(d=>esc(d.name+' passed '+d.n+' of '+n+', '+cents(d.cost)+' per pass, '+med(d)+' median, '+d.met+' checks verified and '+d.ungraded+' ungraded.')).join(' ')+'</desc>',
 '<defs><style>@font-face{font-family:BB;src:url(data:font/woff2;base64,'+font('inter')+');font-weight:100 900}@font-face{font-family:BBSerif;src:url(data:font/woff2;base64,'+font('source-serif-4')+');font-weight:200 900} text{font-variant-numeric:tabular-nums}</style>',
 '<linearGradient id="focus" x1="'+(price?100:0)+'%" y1="100%" x2="'+(price?0:100)+'%" y2="0%"><stop offset="0%" stop-color="#f6fafa"/><stop offset="100%" stop-color="#daf6ed"/></linearGradient></defs>',
 rect(0,0,W,H,'white'),fs.readFileSync(site+'/public/favicon.svg','utf8').trim().replace('<svg ','<svg x="63" y="38" width="41" height="41" '),
 txt(119,71,'Business Bench',38,565,ink,'start',-1.5,serif),
 txt(W-63,69,'11 Dec 2026     /     businessbench.org',24,505,muted,'end',-.4),
 txt(60,158,display.title,62,530,ink,'start',-2.4,serif,'id="headline"'),
 txt(64,205,data.length+' models   ·   '+n+' file tasks   ·   '+(data.length*n)+' attempts   ·   One reply per task   ·   No tools   ·   32,768-token limit',25,470,muted,'start',-.4),
 txt(66,265,'TASK COMPLETION  ↑',19,710,muted,'start',1.3),
 txt(R,265,price?'↖  HIGHER COMPLETION  +  LOWER COST':'HIGHER COMPLETION  +  FASTER RESPONSE  ↗',19,710,teal,'end',1.25),
 rect(price?L:x0,T,price?x0-L:R-x0,y0-T,'url(#focus)')];
 const ticks=price?[.007,.01,.015,.02,.03,.05,.07,.1,.15,.2,.3,.5,.7,1]:[140,100,80,60,45,30,20,15,10,8];
 for(const v of ticks){
   const x=X(v),active=Math.abs(x-x0)<.01;
   elements.push(line(x,T,x,B,active?'#65a89b':grid,active?1.8:1.2),txt(x,B+39,price?Number((v*100).toFixed(2))+'¢':v+' s',22,active?720:510,active?teal:muted,'middle'));
 }
 for(let p=100;p>=50;p-=10){
   const y=Y(p/100);elements.push(line(L,y,R,y,p===80?'#65a89b':grid,p===80?1.8:1.25),txt(L-20,y+8,p+'%',22,p===80?710:510,p===80?teal:muted,'end'));
 }
 if(front.length>1){
  let curve='M '+front[0].x+' '+front[0].y;
  for(let i=1;i<front.length;i++){
   const a=front[i-1],b=front[i],dx=b.x-a.x,dy=b.y-a.y;
   const control=price?[a.x+.32*dx,a.y+.54*dy,b.x-.42*dx,b.y-.13*dy]:[a.x+.42*dx,a.y+.13*dy,b.x-.32*dx,b.y-.54*dy];
   curve+=' C '+[...control,b.x,b.y].join(' ');
  }
  elements.push('<path d="'+curve+'" stroke="#7f67d0" stroke-dasharray="9 7" stroke-linecap="round" stroke-width="3.3" fill="none"/>',
    line(1310,145,1375,145,'#7f67d0',3.3,'stroke-dasharray="9 7"'),txt(1392,154,price?'Cost frontier':'Speed frontier',25,605,ink));
 }
 function label(d){
   const {x,y,id,name,met,ungraded}=d;
   // Label offsets for the frozen study. Points always retain their measured coordinates.
   const layouts=price?{
      astra:[-30,-82,'end'],neon:[35,-34,'start'],fable:[32,12,'start'],sonnet:[33,7,'start'],
      'deepseek-flash':[-130,-110,'start'],kimi:[-34,3,'end'],'qwen-35b':[34,7,'start']
   }:{
      astra:[-34,32,'end'],neon:[-34,-10,'end'],fable:[-33,5,'end'],sonnet:[-33,35,'end'],
      'deepseek-flash':[-34,20,'end'],kimi:[34,12,'start'],'qwen-35b':[34,7,'start']
   };
   const [dx,dy,anc]=layouts[id],xx=x+dx,yy=y+dy;
   const color=key(id);
   const bg=(price?xx<x0:xx>x0)&&yy<y0?'#eef9f5':'#fff';
   const halo='paint-order="stroke" stroke="'+bg+'" stroke-width="6" stroke-linejoin="round"';
   const title=name+'  ·  '+pct(d);
   if(dy< -90)elements.push(line(x,y-19,x,yy+73,'#91a2b7',1.6));
   let body=txt(xx,yy,title,27,710,ink,anc,-.82,'BB',halo);
   body+=txt(xx,yy+34,d.n+'/'+n+' passed   ·   '+cents(d.cost)+'   ·   '+med(d),23.7,625,color,anc,-.45,'BB',halo);
   body+=txt(xx,yy+64,met+' checks met'+(ungraded?'   ·   '+ungraded+' ungraded':''),20.4,470,muted,anc,-.15,'BB',halo);
   return '<g class="label" data-id="'+id+'">'+body+'</g>';
 }
 for(const d of data)elements.push(label(d));
 for(const d of data) {
   assert.ok(d.x>=L && d.x<=R && d.y>=T && d.y<=B);
   const c=key(d.id);
   elements.push(dot(d.x,d.y,20,'white'),dot(d.x,d.y,15,c),dot(d.x,d.y,5,'white'));
 }
 elements.push(txt((L+R)/2,B+85,axis+'  →',20,685,muted,'middle',1.4),
   line(63,1142,W-63,1142,'#cbd5e1',1.6),
   txt(64,1182,'Target zone',21,690,teal),txt(226,1182,'At least 80% passed and '+(price?'at most 10¢ per pass':'at most 30 seconds median')+'. '+(front.length>1?'The curve joins the best observed trade-offs. ':'')+'The horizontal axis uses a log scale.',21.5,460,muted),
   txt(64,1215,'Quality',21,690,ink),txt(226,1215,'Each model faced '+q+' required checks. Cutoffs and invalid files fail the task and leave its checks ungraded.',21.5,460,muted),
   txt(64,1248,'Cost & time',21,690,ink),txt(226,1248,'US cents per successful task and median response time include failures. Provider load and input caching varied.',21.5,460,muted),'</svg>');
 return [elements.join('\n'),data];
}
(async()=>{
 const browser=await chromium.launch();
 try{for(const price of [true,false]){
    const [svg,data]=render(price);
    const name='business-bench-'+n+'-'+(price?'cost':'speed');
    const out=path.join(root,name);
    fs.writeFileSync(out+'.svg',svg);
    for(const scale of [1,2]){
      const page=await browser.newPage({viewport:{width:W,height:H},deviceScaleFactor:scale});
      await page.setContent('<!DOCTYPE html><style>body{margin:0}svg{display:block}</style>'+svg);
      await page.evaluate(()=>document.fonts.ready);
      if(scale===1){
        const heading=await page.locator('#headline').boundingBox();
        assert.ok(heading && heading.x+heading.width<1280, 'Headline too wide for chart legend');
        const rects=await page.locator('.label').evaluateAll(els=>els.map(el=>{const b=el.getBoundingClientRect();return [el.dataset.id,b.x,b.y,b.right,b.bottom]}));
        console.log(name,rects.map(([id,...pts])=>id+' '+pts.map(Math.round).join(' ')).join(', '));
        for(const [name,x,y,r,b] of rects){
         if(x<L||y<T-20||r>R||b>B)throw Error('Outside grid '+name);
         for(const [other,l,t,u,v] of rects)if(other!==name&&x<u&&r>l&&y<v&&b>t)throw Error('Overlapping labels '+name+' and '+other);
         for(const d of data)if(Math.hypot(d.x-Math.max(x,Math.min(r,d.x)),d.y-Math.max(y,Math.min(b,d.y)))<23)throw Error('Point overlaps label '+name+' and '+d.id);
        }
      }
      await page.screenshot({path:scale===2?out+'.png':path.join(root,price?'cost-preview.png':'speed-preview.png')});
      await page.close();
    }
 }
 const hashes={
   'study104-display.json':digest(path.join(site,'src/data/study104-display.json')),
   'study104.json':digest(path.join(site,'src/data/study104.json')),
   'frontier.cjs':digest(__filename),
   'study-104.png':digest(path.join(root,'business-bench-104-cost.png')),
   'study-104-speed.png':digest(path.join(root,'business-bench-104-speed.png'))
 };
 fs.writeFileSync(path.join(root,'study-104-hashes.json'),JSON.stringify(hashes,null,2)+'\n');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1;});
