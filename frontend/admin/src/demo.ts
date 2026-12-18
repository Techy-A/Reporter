import { demoMatch, demoUnknown, installDemo, type Recording } from "@pp/shared/src/demo";
import data from "../../demo/admin.json";

export function startDemo(): void {
  const rec = data as unknown as Recording;
  const tries = rec.post["/api/helpdesk/try"] as Record<string, unknown>;
  installDemo(rec, (path, body) => {
    if (path === "/api/helpdesk/try") return demoMatch(tries, body.question ?? "") ?? { ...demoUnknown, route: "no_answer" };
    if (path === "/api/evals/run") return rec.post["/api/evals/run"];
    return undefined;
  });
}
