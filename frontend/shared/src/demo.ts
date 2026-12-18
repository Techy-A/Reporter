/** Static demo mode (`npm run build:demo`). Replays what the real API returned for the sample
 * organisation (recorded by `python -m peoplepilot.demo_export`), so the demo runs with no server.
 * Never part of a normal build: it is only imported when VITE_DEMO is set. */

export type Recording = { get: Record<string, unknown>; post: Record<string, unknown> };

const READ_ONLY = "This is a demo with sample data, so changes aren't saved.";

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();

function reply(status: number, body?: unknown): Response {
  if (status === 204) return new Response(null, { status });
  return new Response(JSON.stringify(body ?? {}), { status, headers: { "content-type": "application/json" } });
}

function match(answers: Record<string, unknown>, text: string): unknown {
  const want = norm(text);
  const hit = Object.keys(answers).find((q) => norm(q) === want);
  return hit ? answers[hit] : undefined;
}

const UNKNOWN = {
  kind: "no_answer",
  text: "This demo replays answers recorded from the real assistant, so it only knows the suggested questions. "
    + "Try one of them, or run Reporter yourself to ask anything.",
  citations: [], actions: [], contacts: [], event_id: null,
  meta: { used_llm: false, tokens_in: 0, tokens_out: 0, agent_steps: 0, tools_used: [] },
};

export function installDemo(rec: Recording, onPost?: (path: string, body: any) => unknown): void {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(raw, window.location.href);
    if (!url.pathname.startsWith("/api/")) return realFetch(input, init);
    const method = (init?.method ?? "GET").toUpperCase();
    const key = url.pathname + url.search;
    await new Promise((r) => setTimeout(r, method === "GET" ? 60 : 350));
    if (method === "GET") {
      const hit = rec.get[key] ?? rec.get[url.pathname];
      if (hit === undefined) return reply(404, { detail: "Not in this demo" });
      if (typeof hit === "string") return new Response(hit, { headers: { "content-type": "text/calendar" } });
      return reply(200, hit);
    }
    let body: any = {};
    try {
      body = typeof init?.body === "string" ? JSON.parse(init.body) : {};
    } catch { /* not JSON */ }
    const custom = onPost?.(url.pathname, body);
    if (custom instanceof Response) return custom;
    if (custom !== undefined) return reply(200, custom);
    if (url.pathname.endsWith("/logout") || url.pathname.endsWith("/feedback")) return reply(204);
    return reply(403, { detail: READ_ONLY });
  };
  const tag = document.createElement("div");
  tag.className = "demo-ribbon";
  tag.setAttribute("role", "note");
  tag.textContent = "Demo with sample data · changes aren't saved";
  document.body.prepend(tag); // a plain bar above the app, so it never covers the phone tab bar or the Ask box
}

/** In the demo a plain link to /api/... can't reach the fetch stand-in, so fetch the file
 * through it and save it from memory instead. */
export async function demoDownload(path: string, filename: string): Promise<void> {
  const res = await fetch(path);
  if (!res.ok) return;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export { match as demoMatch, UNKNOWN as demoUnknown, reply as demoReply };
