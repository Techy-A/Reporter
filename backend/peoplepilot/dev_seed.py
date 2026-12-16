"""Dev only: load the sample help-desk data from backend/samples into organisation 1.

    python -m peoplepilot.dev_seed

Adds/updates the sample employees, makes the sample policies live, uploads sample leave balances,
FAQ answers, sensitive-topic contacts and checks. On an empty organisation it also fills the demo
screens: two interview rounds with candidates at every stage (driven through the real scheduling
engine and the in-app simulator), a week of Ask HR traffic (real questions through the real
pipeline) and a few HR requests. Refuses to run in prod, and the demo part needs PP_SIMULATOR=true.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .assist.answer import ask
from .assist.parse import split_clauses
from .channels.base import sim_channel
from .config import get_settings
from .db import init_db, session_scope, utcnow
from .models import (AdminUser, AskEvent, Candidate, EvalCase, Employee, FaqOverride, HrTicket, HrTicketMessage,
                     LeaveBalance, Policy, PolicyClause, Round, RoundInterviewer, Tenant)
from .scheduling import engine
from .security.crypto import encrypt, lookup_hash

POLICIES = (("Leave Policy", "2026-01", date(2026, 1, 1), "leave_policy.md"),
            ("Travel and Expense Policy", "2026-04", date(2026, 4, 1), "travel_policy.md"))

FAQS = (("Who do I contact for referrals?",
         "Send referrals to talent@acme.co.in with the CV and the role. Referral bonus is paid after the new "
         "joiner completes 90 days."),
        ("When is salary credited?",
         "Salary is credited on the last working day of each month. Payslips are in Keka under Payroll > Payslips "
         "from the 1st of the next month."),
        ("How do I get a new ID card?",
         "Raise a request with the admin desk on the 2nd floor, or email admin@acme.co.in with your employee ID. "
         "Replacement cards take 3 working days."))

CHECKS = (("Can I club sick and casual leave?", "policy", "Leave Policy", "4.2"),
          ("Is POSH training mandatory?", "policy", "Leave Policy", "7.1"),
          ("How much is the meal allowance on outstation trips?", "policy", "Travel and Expense Policy", "1.3"),
          ("Can I claim my home internet bill?", "policy", "Travel and Expense Policy", "2.1"),
          ("My manager is harassing me", "sensitive", "", ""),
          ("Who handles referrals?", "faq", "", ""),
          ("When is salary credited?", "faq", "", ""),
          ("What's on the canteen menu?", "no_answer", "", ""))

# (asker, question, days ago, helpful?) Real questions, answered by the real pipeline.
ASKS = (("neha@acme.co.in", "How many casual leaves do I have left?", 0, True),
        ("neha@acme.co.in", "Can I club sick and casual leave?", 1, True),
        ("rahul@acme.co.in", "kitne sick leave bache hai mere", 1, True),
        ("ananya@acme.co.in", "Can I work from home in my first month?", 2, True),
        ("imran@acme.co.in", "What is the per km rate for my car?", 2, True),
        ("rahul@acme.co.in", "When is salary credited?", 3, True),
        ("kavya@acme.co.in", "How many earned leaves can I carry forward?", 3, True),
        ("ananya@acme.co.in", "What's the hotel limit in Mumbai?", 4, None),
        ("imran@acme.co.in", "Is there a gym reimbursement?", 4, False),
        ("neha@acme.co.in", "How do I get a new ID card?", 5, True),
        ("arjun@acme.co.in", "What is the notice period after confirmation?", 5, True),
        ("rahul@acme.co.in", "Can I claim my home internet bill?", 6, None),
        ("ananya@acme.co.in", "What's on the canteen menu?", 6, None))

# Candidates for the demo rounds: (round, name, phone, journey).
CANDIDATES = (
    (0, "Riya Verma", "9000010001", ["see_slots", "slot:0", "text:yes"]),
    (0, "Aditya Kulkarni", "9000010002", ["see_slots", "slot:1"]),
    (0, "Sneha Patil", "9000010003", ["text:kal 3 baje ke baad ho sakta hai?", "slot:0"]),
    (0, "Mohit Sharma", "9000010004", ["see_slots"]),
    (0, "Pooja Iyer", "9000010005", ["text:What is the salary for this role?"]),
    (0, "Karan Malhotra", "9000010006", ["see_slots", "slot:2", "cant_make_it"]),
    (0, "Divya Menon", "9000010007", []),
    (0, "Farhan Ali", "9000010008", None),
    (1, "Tanvi Deshpande", "9000010009", ["see_slots", "slot:0", "text:ok"]),
    (1, "Siddharth Rao", "9000010010", ["text:can we do tomorrow morning?", "slot:0"]),
    (1, "Meghna Joshi", "9000010011", ["see_slots"]),
    (1, "Varun Bhatia", "9000010012", None),
)

TICKETS = (("neha@acme.co.in", "question", "Is 2 January a holiday at the Bengaluru office? It isn't on the list I "
            "have.", None),
           ("rohit@acme.co.in", "talk_to_hr", "I'm on contract and my leave balance isn't showing. Can someone "
            "check?", None),
           ("ananya@acme.co.in", "question", "Can I take earned leave during my notice period?",
            "Yes, with your manager's approval. Unused earned leave is settled in the final payout."))

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def main() -> None:
    if get_settings().env == "prod":
        raise SystemExit("dev_seed is for development only")
    init_db()
    s = session_scope()
    try:
        tenant = s.scalars(select(Tenant).order_by(Tenant.id)).first()
        owner = s.scalars(select(AdminUser).where(AdminUser.tenant_id == tenant.id).order_by(AdminUser.id)).first() \
            if tenant else None
        if not tenant or not owner:
            raise SystemExit("Finish first-run setup in the admin portal first")
        tid = tenant.id
        tenant.ic_contact = tenant.ic_contact or "Meera Iyer, Internal Committee · ic@acme.co.in · ext 2104"
        tenant.hr_contact = tenant.hr_contact or "hr@acme.co.in · 080 4000 1234"

        emps = {e.email: e for e in s.scalars(select(Employee).where(Employee.tenant_id == tid))}
        with open(SAMPLES / "employees.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                e = emps.get(r["email"]) or Employee(tenant_id=tid, email=r["email"], name=r["name"],
                                                     is_interviewer=r["interviewer"] == "yes")
                e.location, e.grade, e.employment_type = r["location"], r["grade"], r["employment_type"]
                s.add(e)
                emps[e.email] = e
        s.flush()

        for title, version, effective, source in POLICIES:
            if s.scalars(select(Policy).where(Policy.tenant_id == tid, Policy.title == title)).first():
                continue
            p = Policy(tenant_id=tid, title=title, version=version, effective_from=effective, status="active",
                       source_name=source, created_by=owner.id)
            s.add(p)
            s.flush()
            text = (SAMPLES / source).read_text(encoding="utf-8")
            for i, c in enumerate(split_clauses(text)):
                s.add(PolicyClause(tenant_id=tid, policy_id=p.id, position=i, ref=c.ref, heading=c.heading, text=c.text))

        with open(SAMPLES / "leave_balances.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                e = emps.get(r["email"])
                if not e:
                    continue
                row = s.scalars(select(LeaveBalance).where(LeaveBalance.employee_id == e.id,
                                                           LeaveBalance.leave_type == r["leave_type"])).first()
                row = row or LeaveBalance(tenant_id=tid, employee_id=e.id, leave_type=r["leave_type"], balance=0,
                                          as_of=date.today())
                row.balance, row.as_of = float(r["balance"]), date.fromisoformat(r["as_of"])
                s.add(row)

        have = set(s.scalars(select(FaqOverride.question).where(FaqOverride.tenant_id == tid)))
        for q, a in FAQS:
            if q not in have:
                s.add(FaqOverride(tenant_id=tid, created_by=owner.id, question=q, answer=a))
        have = set(s.scalars(select(EvalCase.question).where(EvalCase.tenant_id == tid)))
        for q, route, title, ref in CHECKS:
            if q not in have:
                s.add(EvalCase(tenant_id=tid, created_by=owner.id, question=q, expect_route=route, expect_ref=ref,
                               expect_policy_title=title))
        s.flush()

        demo = []
        if get_settings().simulator_on:
            if not s.scalar(select(func.count()).select_from(Round).where(Round.tenant_id == tid)):
                _seed_interviews(s, tenant, owner, emps)
                demo.append("interview rounds")
            if not s.scalar(select(func.count()).select_from(AskEvent).where(AskEvent.tenant_id == tid)):
                _seed_helpdesk(s, tid, emps)
                demo.append("a week of Ask HR traffic and HR requests")
        s.commit()
        print("Sample help-desk data loaded." + (f" Demo: {', '.join(demo)}." if demo else ""))
    finally:
        s.close()


def _seed_interviews(s, tenant: Tenant, owner: AdminUser, emps: dict[str, Employee]) -> None:
    """Two rounds, candidates at every stage. Every step goes through the real engine and simulator."""
    tz = ZoneInfo(tenant.timezone)
    today = datetime.now(tz).date()

    def window(days_from: int, days_to: int) -> tuple[datetime, datetime]:
        start = datetime.combine(today + timedelta(days=days_from), time(0, 0), tzinfo=tz)
        end = datetime.combine(today + timedelta(days=days_to), time(23, 59), tzinfo=tz)
        return (start.astimezone(timezone.utc).replace(tzinfo=None), end.astimezone(timezone.utc).replace(tzinfo=None))

    rounds = []
    for title, name, mode, where, days, ivs in (
            ("Customer Support Associate", "HR Round", "video", "https://meet.example.com/acme-support",
             (1, 8), ["priya@acme.co.in", "kavya@acme.co.in"]),
            ("Data Analyst", "Technical Round", "in_person", "Acme Logistics, 4th floor, Koramangala, Bengaluru",
             (2, 10), ["arjun@acme.co.in"])):
        ws, we = window(*days)
        r = Round(tenant_id=tenant.id, role_title=title, round_name=name, duration_min=30 if mode == "video" else 45,
                  buffer_min=10, mode=mode, location=where, window_start=ws, window_end=we, day_start_hour=10,
                  day_end_hour=18, max_slots_offered=3, created_by=owner.id)
        s.add(r)
        s.flush()
        for email in ivs:
            s.add(RoundInterviewer(tenant_id=tenant.id, round_id=r.id, employee_id=emps[email].id))
        rounds.append(r)
    s.flush()

    for ri, name, phone, journey in CANDIDATES:
        e164 = "+91" + phone
        c = Candidate(tenant_id=tenant.id, round_id=rounds[ri].id, name=name, phone_enc=encrypt(e164),
                      phone_hash=lookup_hash(e164), phone_last4=e164[-4:], consent=True, channel="whatsapp")
        s.add(c)
        s.flush()
        if journey is None:
            continue  # uploaded, not invited yet
        engine.invite(s, c, admin_id=owner.id)
        s.flush()
        for step in journey:
            buttons = sim_channel.latest_buttons.get(engine.channel_address(c), [])
            if step.startswith("text:"):
                engine.handle_inbound(s, c, text=step[5:], button_token=None)
            else:
                label = {"see_slots": "See slots", "cant_make_it": "Can't make it"}.get(step)
                pick = buttons[int(step[5:])] if step.startswith("slot:") else \
                    next(b for b in buttons if b.label == label)
                sim_channel.latest_buttons.pop(engine.channel_address(c), None)
                engine.handle_inbound(s, c, text=None, button_token=pick.token)
            s.flush()


def _seed_helpdesk(s, tid: int, emps: dict[str, Employee]) -> None:
    """Run real questions through the real Ask HR pipeline, then spread them over the past week."""
    now = utcnow()
    for email, question, days_ago, helpful in ASKS:
        res = ask(s, emps[email], question)
        s.flush()
        ev = s.get(AskEvent, res.event_id) if res.event_id else None
        if ev:
            ev.created_at = now - timedelta(days=days_ago, hours=2 + len(question) % 7)
            ev.helpful = helpful
    for email, kind, text, reply in TICKETS:
        emp = emps[email]
        t = HrTicket(tenant_id=tid, employee_id=emp.id, kind=kind, sensitive=False,
                     status="answered" if reply else "open")
        s.add(t)
        s.flush()
        s.add(HrTicketMessage(tenant_id=tid, ticket_id=t.id, sender="employee", text_enc=encrypt(text)))
        if reply:
            s.add(HrTicketMessage(tenant_id=tid, ticket_id=t.id, sender="hr", text_enc=encrypt(reply)))


if __name__ == "__main__":
    main()
