# Deploy Reporter on a free Oracle Cloud server

Everything here is free:

| Piece | What it is |
|---|---|
| Server | Oracle Cloud "Always Free" Ubuntu server |
| Web address | DuckDNS (`something.duckdns.org`) |
| HTTPS | Caddy, which gets free Let's Encrypt certificates |
| Private admin access | Tailscale, free for personal use |
| Sign-in emails | Gmail, using an app password |

How it fits together:

```
Anyone (showcase)      --->  https://your-name.duckdns.org/demo/  (read-only click-through demo, sample company)
Employees, candidates  --->  https://your-name.duckdns.org   (employee portal + Telegram/WhatsApp webhooks)
You (admin)            --->  https://reporter.<tailnet>.ts.net  (admin portal, only on your own devices via Tailscale)
```

The admin portal is never on the public internet. The server only opens ports 22 (SSH), 80 and 443.

---

## Part 1: Accounts (you do these yourself)

### 1. Oracle Cloud

1. Go to **oracle.com/cloud/free** and click **Start for free**.
2. Fill in your details.
   - **Home region:** pick **India South (Hyderabad)** or **India West (Mumbai)**. You can't change this later, and free servers only run in your home region.
   - **Card:** Oracle asks for a debit or credit card to check you're a real person. It may place a small temporary hold. The Always Free resources below never charge it, as long as you **don't** click "Upgrade to Pay As You Go".
3. Wait for the "Your account is ready" email. It can take a few minutes, sometimes longer.

### 2. DuckDNS (web address)

1. Go to **duckdns.org** and sign in with Google or GitHub.
2. Add a subdomain, for example `reporter-acme`. Your address is then `reporter-acme.duckdns.org`.
3. Leave the IP empty for now. You'll fill it in after Part 2.

### 3. Tailscale (private admin access)

1. Go to **tailscale.com**, sign up with Google or GitHub.
2. Install Tailscale on your laptop (and phone, if you want admin access there) and sign in with the same account.

### 4. Gmail app password (for employee sign-in codes)

1. Use a Gmail account that has 2-Step Verification on.
2. Go to **myaccount.google.com/apppasswords**, create one named "Reporter", and keep the 16 letters handy. You'll type them into the server once.

---

## Part 2: Create the server

In the Oracle Cloud console:

1. **Menu > Compute > Instances > Create instance.**
2. **Image:** Canonical **Ubuntu 24.04**.
3. **Shape:** click *Change shape* > **Ampere** > `VM.Standard.A1.Flex`, with **2 OCPUs and 12 GB memory** (free up to 4 and 24).
   - If it says *Out of capacity*, try again later or pick another availability domain.
   - As a fallback, use **AMD `VM.Standard.E2.1.Micro`** (always free, 1 GB). It's slower but works, because the setup script adds swap.
4. **Networking:** keep the defaults (new VCN, public subnet) and make sure **Assign a public IPv4 address** is on.
5. **SSH keys:** choose *Generate a key pair for me* and **download the private key**. Keep it safe; it's the only way in.
6. Click **Create** and wait until it's *Running*. Copy the **Public IP address**.
7. **Make the IP permanent:** on the instance page, go to *Attached VNICs > (the VNIC) > IPv4 Addresses > Edit* and choose **Reserved public IP**. Otherwise it can change after a restart.
8. **Open ports 80 and 443 in Oracle's network firewall:**
   1. Go to *Networking > Virtual cloud networks > (your VCN) > Security Lists > Default Security List > Add Ingress Rules*.
   2. Add two rules, both with Source CIDR `0.0.0.0/0`, IP protocol TCP:
      - destination port **80**
      - destination port **443**
9. Back in DuckDNS, put the server's public IP next to your subdomain and click **update ip**.

---

## Part 3: Install Reporter on the server

Connect from your laptop (PowerShell). Replace the key path and IP:

```powershell
ssh -i C:\path\to\ssh-key.key ubuntu@YOUR.SERVER.IP
```

Then, on the server:

```bash
git clone https://github.com/Techy-A/Reporter.git
cd Reporter
sudo bash deploy/server-setup.sh
sudo tailscale up --hostname reporter     # open the link it prints, sign in with your Tailscale account
exit                                       # log out once so the docker group applies
```

If the GitHub repository is private, `git clone` asks for a username and token. Create a read-only fine-grained token on GitHub (Settings > Developer settings) for this one repository, and paste it as the password.

Connect again, then:

```bash
cd Reporter
tailscale status --self --json | grep -m1 DNSName    # e.g. "reporter.tail1234.ts.net." -> your admin address
python3 deploy/make_env.py                           # answers: DuckDNS address, your email, admin address, Gmail + app password
cd backend
docker compose up -d --build                         # first build takes 5 to 15 minutes
docker compose ps                                    # everything "running", migrate "exited (0)"
sudo tailscale serve --bg 8080                       # publishes the admin portal to your Tailscale devices only
```

If `tailscale serve` says HTTPS isn't enabled, open the link it prints (or the Tailscale admin page > DNS), turn on **MagicDNS** and **HTTPS Certificates**, then run it again.

`make_env.py` creates every password and key at random and writes them only to `backend/.env` on the server. **Copy that file somewhere safe and offline** (for example `scp` it to a USB drive). If you lose `PP_DATA_KEY`, the encrypted phone numbers can't be recovered.

---

## Part 4: First sign-in

The showcase needs no sign-in: `https://your-name.duckdns.org/demo/` opens the click-through demo of both portals with the sample company. It runs entirely in the browser from recorded data, so visitors can't change anything or see real data. Put this link on your portfolio and LinkedIn.

For the real app:


1. On your laptop (Tailscale on), open `https://reporter.<tailnet>.ts.net`.
2. You'll see first-run setup. It asks for the setup token. Show it on the server with:
   ```bash
   grep PP_SETUP_TOKEN ~/Reporter/backend/.env
   ```
3. Create your organisation and owner account, then scan the QR code with an authenticator app (Google Authenticator, Microsoft Authenticator, Aegis).
4. Add employees under **People**. They sign in at `https://your-name.duckdns.org` with a code sent to their email.

### Candidate chat over Telegram (free)

1. In Telegram, message **@BotFather**, send `/newbot`, and copy the bot token.
2. In the admin portal, go to **Settings > Telegram**, paste the token and username, and save.
3. Open the `setWebhook` link the page shows, with `<your-domain>` replaced by your DuckDNS address, in any browser. Telegram should answer `"ok":true`.

---

## Everyday commands (on the server, in `~/Reporter/backend`)

| What | Command |
|---|---|
| See status | `docker compose ps` |
| Read logs | `docker compose logs -f --tail 100 portal` (or `admin`, `web`, `worker`) |
| Update to the latest code | `cd ~/Reporter && git pull && cd backend && docker compose up -d --build` |
| Back up the database | `docker compose exec db pg_dump -U pp_owner peoplepilot > ~/reporter-$(date +%F).sql` |
| Stop everything | `docker compose down` (data stays in Docker volumes) |

## If something goes wrong

- **The site doesn't load or there's a certificate error:**
  - Check that DuckDNS points to the right IP.
  - Check that both firewalls allow 80 and 443: Oracle's Security List, and `sudo iptables -L INPUT -n | grep -E "80|443"`.
  - Then read `docker compose logs web`.
- **The admin address doesn't open:**
  - Tailscale must be on, on your laptop.
  - `sudo tailscale serve status` should show port 8080.
- **No sign-in email arrives:**
  - Check `PP_SMTP_*` in `backend/.env`.
  - Then run `docker compose up -d` again and read `docker compose logs portal`.
- **The server runs out of memory while building:** use the A1 shape, or check that swap is on (`free -h`).
