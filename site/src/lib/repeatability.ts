import { DESK_CAMPAIGN, deskCampaign, deskTasks, taskBootstrap, type DeskCampaign } from "./archive-data";

// These results belong exclusively to the 28 September three-run study.
export const archive = deskCampaign(DESK_CAMPAIGN);
export const fileTasks = deskTasks().map(t=>t.id);

export function checkRepeats(c:DeskCampaign) {
  const records = c.attempts;
  const expected = fileTasks.length * c.arms.length * c.repetitions;
  if (c.label!==DESK_CAMPAIGN || c.repetitions!==3 || fileTasks.length!==187 || c.arms.length!==3 ||
      records.length!==expected || new Set(records.map(r=>r.receipt_sha256)).size!==expected)
    throw Error("Incomplete or duplicate September records");

  return c.arms.map(arm=>{
    const s=c.summary[arm.id];
    const counts=fileTasks.map(task=>{
      const attempts=c.matrix[task]?.[arm.id];
      if(attempts?.length!==3 || attempts.some((a,i)=>a.run!==i+1 || a.task!==task || a.harness!==arm.id))
        throw Error("Missing or repeated attempt for "+arm.id+" / "+task);
      for(const a of attempts) {
        const checks=a.checks.filter(x=>x.required);
        if(!checks.length || a.grader_error_count!==0 || checks.every(x=>x.passed)!==a.passed)
          throw Error("Inconsistent frozen verdict for "+arm.id+" / "+task);
      }
      return attempts.filter(a=>a.passed).length;
    });
    const bins=[0,1,2,3].map(n=>counts.filter(k=>k===n).length);
    const passed=counts.reduce((a,b)=>a+b,0);
    if(s.passed!==passed || s.all_repetitions_pass!==bins[3] || s.attempts!==counts.length*3)
      throw Error("September counts disagree with the summary for "+arm.id);
    const [agent,model]=arm.system.split(" / ");
    return {arm,model,agent,bins,passed,attempts:s.attempts,rate:passed/s.attempts,all:bins[3]/counts.length,counts};
  }).sort((a,b)=>b.all-a.all);
}
export const repetitions=checkRepeats(archive);
export const repeatRanges=repetitions.map(r=>({
  label:r.model+" · "+r.agent,
  each:taskBootstrap(r.counts.map(n=>n/3)),
  every:taskBootstrap(r.counts.map(n=>Number(n===3))),
}));
