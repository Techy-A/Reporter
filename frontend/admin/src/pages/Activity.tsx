import { api, fmtDayTime, parseUtc } from "@pp/shared";
import type { AuditRow } from "../types";
import { useLoad } from "../useLoad";

const ACTOR: Record<string, string> = { admin: "Admin", employee: "Employee", candidate: "Candidate", system: "Assistant" };

// Audit actions are stored as codes; show them as plain words. Unknown codes fall back to "Code words".
const ACTION: Record<string, string> = {
  login: "Admin sign-in", login_mfa: "Two-factor code", portal_login: "Employee portal sign-in",
  mfa_enabled: "Turned on two-factor sign-in", setup_completed: "Set up the workspace",
  admin_access_reset: "Reset admin access", admin_user_created: "Added an admin",
  candidate_invited: "Invited candidate", candidate_viewed: "Opened candidate", candidates_uploaded: "Uploaded candidates",
  slot_booked: "Booked a slot", booking_cancelled: "Cancelled interview",
  bot_paused: "Took over chat", bot_resumed: "Handed chat back", recruiter_reply: "Replied as recruiter",
  messaging_paused: "Paused all messages", messaging_resumed: "Turned messages back on", send_blocked_paused: "Held a message (messages paused)",
  stale_or_invalid_button: "Ignored an old or invalid button", hr_ticket_opened: "Opened an HR request",
  employee_created: "Added a person", employee_deactivated: "Removed a person", round_created: "Created a round",
  leave_balances_imported: "Imported leave balances", evals_run: "Ran answer checks",
};
const RESULT: Record<string, string> = { ok: "Done", failed: "Failed", blocked: "Blocked", rejected: "Rejected" };

function words(code: string) {
  const s = code.replace(/[_:.]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}
function actionText(code: string) {
  if (ACTION[code]) return ACTION[code];
  const [head, rest] = code.split(":");
  if (rest !== undefined) {
    if (head === "channel_configured") return `Connected ${words(rest)}`;
    if (head === "handoff") return `Passed to recruiter (${words(rest).toLowerCase()})`;
    if (head === "outcome") return `Marked ${words(rest).toLowerCase()}`;
  }
  return words(code);
}

export default function Activity() {
  const log = useLoad(() => api<AuditRow[]>("/api/audit?limit=300"));
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Activity log</h1>
          <p className="summary">Who did what, and when. Message content is never stored here. Entries are kept for one year.</p>
        </div>
      </header>
      {log.error && <div className="notice notice-bad">{log.error}</div>}
      <section className="card table-card">
        <div className="table-scroll">
          <table className="table">
            <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Record</th><th>Result</th></tr></thead>
            <tbody>
              {(log.data ?? []).map((a, i) => (
                <tr key={i}>
                  <td className="num small">{fmtDayTime(parseUtc(a.at))}</td>
                  <td className="small">{ACTOR[a.actor_type] ?? a.actor_type}{a.actor_id ? <span className="muted"> #{a.actor_id}</span> : ""}</td>
                  <td className="small">{actionText(a.action)}</td>
                  <td className="small muted">{a.record_type ? `${words(a.record_type)} #${a.record_id}` : ""}</td>
                  <td>{a.result === "ok" ? <span className="pill pill-ok">Done</span> : <span className="pill pill-bad">{RESULT[a.result] ?? words(a.result)}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
