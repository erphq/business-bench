import {archive, fileTasks, repetitions} from "@/lib/repeatability";
export function GET(){
  const rows=[["campaign","model","agent","task","run","passed_frozen_v7","passed_original","original_grader_errors","timed_out","exit_code","required_checks","required_passed","receipt_sha256"]];
  for(const {arm,model,agent} of repetitions) for(const task of fileTasks){
    for(const a of archive.matrix[task][arm.id]){
      const checks=a.checks.filter(x=>x.required);
      rows.push([archive.label,model,agent,task,a.run,a.passed,a.raw_passed,a.raw_grader_error_count,a.timed_out,a.exit_code??"",checks.length,checks.filter(x=>x.passed).length,a.receipt_sha256].map(String));
    }
  }
  return new Response(rows.map(row=>row.map(v=>'"'+v.replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n",
    {headers:{"Content-Type":"text/csv; charset=utf-8"}});
}
