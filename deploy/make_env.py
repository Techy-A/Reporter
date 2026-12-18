#!/usr/bin/env python3
"""Write backend/.env for a Reporter server, with fresh random secrets.

Run it ON THE SERVER, from the repository root:   python3 deploy/make_env.py

Secrets are generated here and written only to backend/.env (mode 600). They are never
printed, so nothing ends up in your terminal history, chat or git. Needs only the
Python that ships with Ubuntu.
"""
from __future__ import annotations

import base64
import getpass
import os
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / "backend" / ".env"


def ask(prompt: str, default: str = "", required: bool = True) -> str:
    while True:
        shown = f" [{default}]" if default else ""
        value = input(f"{prompt}{shown}: ").strip() or default
        if value or not required:
            return value
        print("  This one is needed.")


def token(n: int = 48) -> str:
    return secrets.token_urlsafe(n)


def main() -> None:
    if ENV.exists():
        sys.exit(f"{ENV} already exists. Move it away first if you really want new secrets "
                 "(new keys make existing encrypted data unreadable).")

    print("Reporter server setup. Press Enter to accept a [default].\n")
    domain = ask("Public address for the employee portal (e.g. reporter-acme.duckdns.org)")
    acme_email = ask("Your email, for the free HTTPS certificate notices")
    admin_host = ask("Admin address from Tailscale (e.g. reporter.tail1234.ts.net). Leave blank to fill in later",
                     required=False) or "reporter.your-tailnet.ts.net"
    print("\nEmployee sign-in codes go out by email. A Gmail account with an app password works for free.")
    smtp_user = ask("Gmail address that sends the codes (blank to skip for now)", required=False)
    smtp_password = getpass.getpass("Its 16-letter app password (hidden; blank to skip): ").replace(" ", "") if smtp_user else ""

    db = {role: token(24) for role in ("owner", "admin", "portal", "bot", "worker")}
    url = lambda role: f"postgresql+psycopg://pp_{role}:{db[role]}@db:5432/peoplepilot"  # noqa: E731
    setup_token = token(24)

    lines = [
        "# Written by deploy/make_env.py. NEVER commit this file. Back it up offline (PP_DATA_KEY above all).",
        "PP_ENV=prod",
        "PP_SIMULATOR=false",
        f"PP_ADMIN_JWT_KEY={token()}",
        f"PP_PORTAL_JWT_KEY={token()}",
        f"PP_DATA_KEY={base64.urlsafe_b64encode(os.urandom(32)).decode()}",
        f"PP_HMAC_KEY={token()}",
        f"PP_SETUP_TOKEN={setup_token}",
        "",
        f"PORTAL_DOMAIN={domain}",
        f"ACME_EMAIL={acme_email}",
        f"PP_PORTAL_ORIGIN=https://{domain}",
        f"PP_ADMIN_ORIGIN=https://{admin_host}",
        "PP_ADMIN_ALLOWED_CIDRS=127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16",
        "",
        f"PP_DB_OWNER_PASSWORD={db['owner']}",
        f"PP_DATABASE_URL={url('owner')}",
        f"PP_ADMIN_DATABASE_URL={url('admin')}",
        f"PP_PORTAL_DATABASE_URL={url('portal')}",
        f"PP_BOT_DATABASE_URL={url('bot')}",
        f"PP_WORKER_DATABASE_URL={url('worker')}",
        "",
        "PP_MESSAGE_RETENTION_DAYS=30",
        "PP_AUDIT_RETENTION_DAYS=365",
        "",
        "# Optional AI. Leave empty: buttons and policy search work without it.",
        "PP_LLM_BASE_URL=",
        "PP_LLM_API_KEY=",
        "PP_LLM_MODEL=",
        "",
        "PP_SMTP_HOST=smtp.gmail.com" if smtp_user else "PP_SMTP_HOST=",
        "PP_SMTP_PORT=587",
        f"PP_SMTP_USER={smtp_user}",
        f"PP_SMTP_PASSWORD={smtp_password}",
        f"PP_SMTP_FROM=Reporter <{smtp_user or 'no-reply@localhost'}>",
        "",
    ]
    old_umask = os.umask(0o077)
    try:
        ENV.write_text("\n".join(lines), encoding="utf-8")
    finally:
        os.umask(old_umask)
    os.chmod(ENV, 0o600)
    print(f"\nWrote {ENV} (only you can read it).")
    print("You'll need the setup token once, to create the first admin. Show it with:")
    print("  grep PP_SETUP_TOKEN backend/.env")


if __name__ == "__main__":
    main()
