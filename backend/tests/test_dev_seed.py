"""The sample data behind the demo loads cleanly and every demo screen has something to show."""
from collections import Counter

from peoplepilot import db
from peoplepilot.assist.answer import ask
from peoplepilot.channels.base import set_channel_override
from peoplepilot.config import get_settings
from peoplepilot.models import AskEvent, Candidate, Employee, HrTicket

from .conftest import setup_tenant


def test_dev_seed_fills_every_demo_screen(admin_app, monkeypatch):
    setup_tenant(admin_app)
    monkeypatch.setenv("PP_SIMULATOR", "true")
    get_settings.cache_clear()
    set_channel_override(None)
    from peoplepilot import dev_seed

    dev_seed.main()
    dev_seed.main()  # running it twice must not duplicate anything

    s = db.session_scope()
    try:
        states = Counter(c.status for c in s.query(Candidate))
        assert states["booked"] >= 2 and states["confirmed"] >= 1 and states["choosing"] >= 1
        assert states["needs_recruiter"] == 1 and states["cant_make_it"] == 1 and states["new"] >= 1
        assert s.query(Candidate).count() == len(dev_seed.CANDIDATES)
        assert s.query(AskEvent).count() == len(dev_seed.ASKS)
        assert s.query(HrTicket).count() == len(dev_seed.TICKETS)

        # The README's sample sign-in (Neha) gets a real leave balance.
        neha = s.query(Employee).filter_by(email="neha@acme.co.in").one()
        res = ask(s, neha, "How many casual leaves do I have left?", record=False)
        assert res.kind == "leave" and "Casual: 3" in res.text
    finally:
        s.close()
        get_settings.cache_clear()
