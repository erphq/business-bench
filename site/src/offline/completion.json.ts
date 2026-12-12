import { singlePilot } from "@/lib/direct-pilot";

export function GET() {
  return Response.json(singlePilot);
}
