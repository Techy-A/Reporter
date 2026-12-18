#!/usr/bin/env bash
# One-time preparation of a fresh Oracle Cloud Ubuntu server for Reporter.
# Run it on the server, from the repository root:   sudo bash deploy/server-setup.sh
#
# Installs Docker (from Ubuntu's own packages), opens ports 80/443 in the server's firewall,
# adds swap on small machines, and installs Tailscale for private admin access.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo."; exit 1; fi
USER_NAME="${SUDO_USER:-ubuntu}"

echo "== Docker"
apt-get update -y
apt-get install -y docker.io docker-compose-v2 iptables-persistent git
systemctl enable --now docker
usermod -aG docker "$USER_NAME"

echo "== Firewall: allow web traffic (80 for the certificate check, 443 for HTTPS)"
# Oracle's Ubuntu images ship with iptables rules that reject everything except SSH.
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -j ACCEPT 2>/dev/null || \
    iptables -I INPUT 5 -m state --state NEW -p tcp --dport "$port" -j ACCEPT
done
netfilter-persistent save

echo "== Swap (helps the front-end build on 1 GB machines)"
if [ "$(swapon --show | wc -l)" -eq 0 ] && [ "$(free -m | awk '/Mem:/{print $2}')" -lt 4000 ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Tailscale (private network for the admin portal)"
if ! command -v tailscale >/dev/null; then
  curl -fsSL https://tailscale.com/install.sh | sh
fi

cat <<'MSG'

Done. Next:
  1. sudo tailscale up            (open the link it prints and sign in)
  2. log out and back in, so you can run docker without sudo
  3. python3 deploy/make_env.py
  4. cd backend && docker compose up -d --build
MSG
