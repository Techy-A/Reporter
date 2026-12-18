"""Smoke test of the Postgres roles + row-level security (not part of the normal test run).

Run against a database that `python -m peoplepilot.migrate` has just set up (empty, no tenant yet),
with the same PP_*_DATABASE_URL variables the containers use:

    python -m tests.pg_roles_smoke

Each step runs with the role its real process uses, so a missing GRANT shows up here
instead of on the server.
"""
import os

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests import conftest as T  # sets the test keys (and the setup token) on import
from peoplepilot import db
from peoplepilot.config import get_settings

ROLE = {r: os.environ[f"PP_{r.upper()}_DATABASE_URL"] for r in ("admin", "portal", "bot", "worker")}


def as_role(role):
    os.environ["PP_DATABASE_URL"] = ROLE[role]
    get_settings.cache_clear()
    db.reset_engine()
    print(f"-- as pp_{role}")


def ok(r, code=200):
    assert r.status_code == code, (r.request.method, r.request.url, r.status_code, r.text[:300])
    return r


def main():
    from peoplepilot.apps.admin.main import app as admin_app
    from peoplepilot.apps.portal.main import _dev_outbox, app as portal_app
    from peoplepilot.apps.webhooks.main import app as webhook_app
    from peoplepilot.channels.base import FakeChannel, set_channel_override
    set_channel_override(FakeChannel())

    as_role("admin")
    admin, _ = T.setup_tenant(admin_app)
    rnd, emp = T.make_round(admin)
    T.upload(admin, rnd["id"])
    T.configure_whatsapp(admin)
    ok(admin.post("/api/policies", headers=T.H, files={"file": ("p.md", b"# Leave\nCasual leave is 12 days a year.", "text/markdown")},
                  data={"title": "Leave Policy", "version": "2026-01", "effective_from": "2026-01-01", "locations": ""}), 201)
    for path in ("/api/auth/me", "/api/employees", "/api/rounds", "/api/candidates", "/api/kpis", "/api/audit", "/api/policies"):
        ok(admin.get(path))

    as_role("portal")
    p = TestClient(portal_app, base_url="https://me.test")
    _dev_outbox.clear()
    ok(p.post("/api/auth/code", headers=T.H, json={"email": "iv@acme.co.in"}))
    ok(p.post("/api/auth/verify", headers=T.H, json={"email": "iv@acme.co.in", "code": _dev_outbox[-1][1]}), 204)
    for path in ("/api/me", "/api/me/interviews"):
        ok(p.get(path))
    ok(p.post("/api/ask", headers=T.H, json={"text": "How many casual leaves do I get?"}))
    ok(p.post("/api/tickets", headers=T.H, json={"kind": "question", "text": "Payslip is missing"}), 201)

    as_role("bot")
    w = TestClient(webhook_app)
    ok(T.wa_post(w, T.wa_msg(text="hi")))

    as_role("worker")
    from peoplepilot import worker
    worker.run_once()

    print("-- direct checks")
    portal = create_engine(ROLE["portal"].replace("+psycopg", "+psycopg"))
    with portal.connect() as c:
        for table in ("admin_users", "messages", "channel_configs", "action_nonces"):
            try:
                c.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))
                raise SystemExit(f"FAIL: pp_portal can read {table}")
            except Exception as e:
                assert "permission denied" in str(e), e
                c.rollback()
        try:
            c.execute(text("SELECT phone_enc FROM candidates LIMIT 1"))
            raise SystemExit("FAIL: pp_portal can read candidate phone numbers")
        except Exception as e:
            assert "permission denied" in str(e), e
            c.rollback()
    adm = create_engine(ROLE["admin"])
    with adm.connect() as c:
        n = c.execute(text("SELECT count(*) FROM candidates")).scalar()
        assert n == 0, f"FAIL: RLS let pp_admin see {n} candidates with no tenant set"
        c.execute(text("SELECT set_config('app.tenant_id', '1', false)"))
        assert c.execute(text("SELECT count(*) FROM candidates")).scalar() >= 1
    print("OK: every role worked for its own job and was blocked from the rest.")


if __name__ == "__main__":
    main()
