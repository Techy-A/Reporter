import { demoMatch, demoReply, demoUnknown, installDemo, type Recording } from "@pp/shared/src/demo";
import data from "../../demo/portal.json";

export function startDemo(): void {
  const rec = data as unknown as Recording;
  const answers = rec.post["/api/ask"] as Record<string, unknown>;
  installDemo(rec, (path, body) => {
    if (path === "/api/ask") return body.quick ? rec.post["/api/ask#leave_balance"] : demoMatch(answers, body.text ?? "") ?? demoUnknown;
    // Sign-in works in the demo: any email of the sample organisation gets the code 123456.
    if (path === "/api/auth/code") return { detail: "Demo: your code is 123456.", dev_code: "123456" };
    if (path === "/api/auth/verify") return body.code === "123456" ? demoReply(204)
      : demoReply(401, { detail: "Invalid or expired code" });
    return undefined;
  });
}
