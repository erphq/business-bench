import {extendedLedgers} from "@/lib/frontier";
export const GET = () => Response.json(extendedLedgers);
