#!/usr/bin/env bash
# Secure a fresh Ubuntu/Debian server for ERP-POS (Contabo VPS or any other). Run as root:
#
#   bash secure-server.sh
#
# Safe to run again. It never locks you out: SSH passwords and root login are switched off ONLY when the admin
# user already has a working SSH key (copied from root's). Run it once before adding the key, and again after.
#
# What it does
#   1. Updates the system and turns on automatic security updates
#   2. Creates an admin user (erpadmin) with sudo, and copies root's SSH keys to it
#   3. Firewall: only SSH (22), HTTP (80) and HTTPS (443) are open
#   4. fail2ban: blocks addresses that keep guessing SSH passwords
#   5. SSH: keys only, no root login (only when step 2 found a key)
#   6. Installs Docker with log rotation (logs cannot fill the disk)
#   7. Adds 4 GB of swap if there is none, sets the time zone to Africa/Nairobi
set -euo pipefail

ADMIN_USER="${ADMIN_USER:-erpadmin}"
TZ_NAME="${TZ_NAME:-Africa/Nairobi}"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\n\033[1;33m!!  %s\033[0m\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo bash $0)"; exit 1; }
. /etc/os-release
case "$ID" in ubuntu|debian) ;; *) echo "This script is for Ubuntu or Debian (found $ID)"; exit 1;; esac
export DEBIAN_FRONTEND=noninteractive

say "1/7 Updating the system and turning on automatic security updates"
apt-get update -q
apt-get -y -q -o Dpkg::Options::=--force-confold upgrade
apt-get install -y -q ufw fail2ban unattended-upgrades ca-certificates curl gnupg
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades
timedatectl set-timezone "$TZ_NAME" || true

say "2/7 Admin user '$ADMIN_USER' with sudo"
if ! id "$ADMIN_USER" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "ERP-POS admin" "$ADMIN_USER"
  warn "Set a password for $ADMIN_USER (used for sudo):"
  passwd "$ADMIN_USER"
fi
usermod -aG sudo "$ADMIN_USER"
HAS_KEY=0
if [ -s /root/.ssh/authorized_keys ]; then
  install -d -m 700 -o "$ADMIN_USER" -g "$ADMIN_USER" "/home/$ADMIN_USER/.ssh"
  touch "/home/$ADMIN_USER/.ssh/authorized_keys"
  # add root's keys that the admin user does not have yet
  grep -vxFf "/home/$ADMIN_USER/.ssh/authorized_keys" /root/.ssh/authorized_keys >> "/home/$ADMIN_USER/.ssh/authorized_keys" || true
  chown "$ADMIN_USER:$ADMIN_USER" "/home/$ADMIN_USER/.ssh/authorized_keys"
  chmod 600 "/home/$ADMIN_USER/.ssh/authorized_keys"
fi
[ -s "/home/$ADMIN_USER/.ssh/authorized_keys" ] && HAS_KEY=1

say "3/7 Firewall: only SSH, HTTP and HTTPS"
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
ufw status verbose | sed -n '1,12p'

say "4/7 fail2ban for SSH"
cat > /etc/fail2ban/jail.d/sshd.local <<'EOF'
[sshd]
enabled = true
maxretry = 5
findtime = 10m
bantime = 1h
EOF
systemctl enable --now fail2ban >/dev/null
systemctl restart fail2ban

say "5/7 SSH"
SSHD_DROPIN=/etc/ssh/sshd_config.d/10-erp-pos.conf
mkdir -p /etc/ssh/sshd_config.d
if [ "$HAS_KEY" -eq 1 ]; then
  cat > "$SSHD_DROPIN" <<'EOF'
# ERP-POS: keys only, no root login
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
MaxAuthTries 4
EOF
  if sshd -t; then
    systemctl reload ssh 2>/dev/null || systemctl reload sshd
    warn "SSH now accepts only keys, and not root. KEEP THIS WINDOW OPEN and test in a new one:  ssh $ADMIN_USER@<server-ip>"
  else
    rm -f "$SSHD_DROPIN"; warn "sshd config test failed; SSH left unchanged"
  fi
else
  rm -f "$SSHD_DROPIN"
  warn "No SSH key found for root, so password login is still ON. Add your key (see the guide), then run this script again."
fi

say "6/7 Docker"
if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
mkdir -p /etc/docker
if [ ! -s /etc/docker/daemon.json ]; then
  printf '{\n  "log-driver": "json-file",\n  "log-opts": {"max-size": "20m", "max-file": "5"}\n}\n' > /etc/docker/daemon.json
  systemctl restart docker
fi
systemctl enable --now docker >/dev/null
usermod -aG docker "$ADMIN_USER"
docker --version; docker compose version

say "7/7 Swap"
if [ -z "$(swapon --show)" ]; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo 'vm.swappiness=10' > /etc/sysctl.d/90-swappiness.conf && sysctl -q -p /etc/sysctl.d/90-swappiness.conf
fi
free -h | sed -n '1,3p'

say "Done"
echo "Firewall: 22, 80, 443 open; everything else closed. Docker publishes only 80/443 in ERP-POS production."
[ "$HAS_KEY" -eq 1 ] && echo "SSH: keys only, user $ADMIN_USER. Test a new login before closing this window." \
  || echo "SSH: passwords still allowed until you add a key and run this again."
