"""Export a click-through demo of both portals as JSON, for the static demo build.

    python -m peoplepilot.demo_export ../frontend/demo

Runs entirely in memory against a throwaway SQLite file: first-run setup, `dev_seed`, then it
records what the real API returns for every screen (admin as the HR owner, portal as Priya, an
interviewer) and the real Ask HR answers for a set of questions. Nothing here touches your own
database or `.env`. The static build (`npm run build:demo` in frontend/) replays these answers,
so the demo needs no server and can be hosted for free.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

ADMIN_QUESTIONS = (
    "Can I club sick and casual leave?",
    "Can I work from home in my first month?",
    "What's on the canteen menu?",
    "How much is the meal allowance on outstation trips?",
    "kitne sick leave bache hai",
    "My manager is harassing me",
)

PORTAL_QUESTIONS = (
    "Can I club sick and casual leave?",
    "When is overtime credited?",
    "How many work from home days are allowed?",
    "Can I buy out my notice period?",
    "How many casual leaves do I have left?",
    "kitne sick leave bache hai",
    "What is the per km rate for my car?",
    "How much is the meal allowance on outstation trips?",
    "Can I claim my home internet bill?",
    "When is salary credited?",
    "How do I get a new ID card?",
    "Who do I contact for referrals?",
    "How many earned leaves can I carry forward?",
    "Is POSH training mandatory?",
    "What is the notice period after confirmation?",
    "My manager is harassing me",
    "What's on the canteen menu?",
)

SETUP_TOKEN = "demo-export-setup-token"


def _env(tmp: Path) -> None:
    from cryptography.fernet import Fernet
    import secrets

    os.environ.update({
        "PP_ENV_FILE": str(tmp / "none.env"),
        "PP_ENV": "dev",
        "PP_SIMULATOR": "true",
        "PP_DATABASE_URL": f"sqlite:///{tmp / 'demo.db'}",
        "PP_ADMIN_JWT_KEY": secrets.token_urlsafe(48),
        "PP_PORTAL_JWT_KEY": secrets.token_urlsafe(48),
        "PP_HMAC_KEY": secrets.token_urlsafe(48),
        "PP_DATA_KEY": Fernet.generate_key().decode(),
        "PP_SETUP_TOKEN": SETUP_TOKEN,
    })
    for k in [k for k in os.environ if k.startswith(("PP_LLM_", "PP_EMBED_", "PP_SMTP_"))]:
        del os.environ[k]  # the demo shows the no-model path, the one that always works


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        _env(Path(t))
        import pyotp
        from fastapi.testclient import TestClient

        from . import dev_seed
        from .apps.admin.main import app as admin_app
        from .apps.portal.main import app as portal_app
        from .config import get_settings
        from .db import init_db, reset_engine

        get_settings.cache_clear()
        reset_engine()
        init_db()
        H = {"x-pp-request": "1"}
        here = ("127.0.0.1", 50000)  # admin portal only answers allow-listed addresses

        a = TestClient(admin_app, base_url="https://localhost", client=here)
        r = a.post("/api/setup", headers=H, json={"setup_token": SETUP_TOKEN, "org_name": "Acme Logistics",
                                                  "org_kind": "company", "email": "hr@acme.co.in",
                                                  "password": "demo-export-password"})
        assert r.status_code == 201, r.text
        uri = a.post("/api/auth/mfa/setup", headers=H).json()["otpauth_uri"]
        totp = pyotp.TOTP(re.search(r"secret=([A-Z2-7]+)", uri).group(1))
        assert a.post("/api/auth/mfa/confirm", headers=H, json={"code": totp.now()}).status_code == 204
        dev_seed.main()

        def grab(client, paths) -> dict:
            got = {}
            for p in paths:
                res = client.get(p)
                assert res.status_code == 200, f"{p}: {res.status_code} {res.text[:200]}"
                got[p] = res.json()
            return got

        admin = grab(a, ["/api/setup/status", "/api/auth/me", "/api/kpis", "/api/rounds", "/api/candidates",
                         "/api/employees", "/api/health", "/api/settings/helpdesk", "/api/helpdesk/stats",
                         "/api/policies", "/api/faqs", "/api/evals", "/api/leave-balances/summary",
                         "/api/audit?limit=300", "/api/tickets"])
        for st in ("open", "answered", "closed"):
            admin.update(grab(a, [f"/api/tickets?status={st}"]))
        admin.update(grab(a, [f"/api/candidates/{c['id']}" for c in admin["/api/candidates"]]))
        admin.update(grab(a, [f"/api/dev/sim/{c['id']}" for c in admin["/api/candidates"]]))
        admin.update(grab(a, [f"/api/tickets/{t['id']}" for t in admin["/api/tickets"]]))
        admin.update(grab(a, [f"/api/policies/{p['id']}" for p in admin["/api/policies"]]))
        runs = a.post("/api/evals/run", headers=H)
        assert runs.status_code == 200, runs.text
        tries = {}
        for q in ADMIN_QUESTIONS:
            res = a.post("/api/helpdesk/try", headers=H, json={"question": q})
            assert res.status_code == 200, res.text
            tries[q] = res.json()
        admin_post = {"/api/evals/run": runs.json(), "/api/helpdesk/try": tries}
        admin.update(grab(a, ["/api/evals"]))  # now with last-run results

        p = TestClient(portal_app, base_url="https://localhost", client=here)
        email = "priya@acme.co.in"
        code = p.post("/api/auth/code", headers=H, json={"email": email}).json()["dev_code"]
        assert p.post("/api/auth/verify", headers=H, json={"email": email, "code": code}).status_code == 204
        portal = grab(p, ["/api/me", "/api/me/interviews", "/api/me/leave", "/api/tickets"])
        portal.update(grab(p, [f"/api/tickets/{t['id']}" for t in portal["/api/tickets"]]))
        for i in portal["/api/me/interviews"]:  # calendar files, stored as text
            res = p.get(f"/api/me/interviews/{i['id']}.ics")
            assert res.status_code == 200, res.text
            portal[f"/api/me/interviews/{i['id']}.ics"] = res.text
        answers = {}
        for q in PORTAL_QUESTIONS:
            res = p.post("/api/ask", headers=H, json={"text": q})
            assert res.status_code == 200, res.text
            answers[q] = res.json()
        quick = p.post("/api/ask", headers=H, json={"quick": "leave_balance"}).json()
        portal_post = {"/api/ask": answers, "/api/ask#leave_balance": quick}

    for name, data in (("admin", {"get": admin, "post": admin_post}),
                       ("portal", {"get": portal, "post": portal_post})):
        (out / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n",
                                          encoding="utf-8")
    print(f"Wrote {out / 'admin.json'} and {out / 'portal.json'}")


if __name__ == "__main__":  # pragma: no cover - CLI
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m peoplepilot.demo_export OUT_DIR")
    main(sys.argv[1])
