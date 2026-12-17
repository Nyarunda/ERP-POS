#!/usr/bin/env bash
# Install ERP-POS on a fresh Ubuntu or Debian server (Contabo or any VPS), secured, in one go. As root:
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/Nyarunda/ERP-POS/main/docker/server/install.sh)
#
# It asks three questions (as a service or one shop, the domain, an email for HTTPS), then:
#   1. secures the server (docker/server/secure-server.sh: updates, firewall, fail2ban, admin user, SSH, Docker)
#   2. downloads ERP-POS to /opt/erp-pos
#   3. writes docker/.env with strong random passwords (kept only on the server, readable only by root and erpadmin)
#   4. downloads the tested image, starts everything and waits until the site is ready
#   5. installs the `erp-pos` command (status, logs, update, backup)
#
# Run it again at any time: it keeps an existing docker/.env and only updates the rest.
# Answers can be given in advance: MODE=saas|single DOMAIN=... EMAIL=... IMAGE_TAG=main (or sha-xxxxxxx)
# BRANCH=... installs another branch of the code (default main).
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/Nyarunda/ERP-POS.git}"
BRANCH="${BRANCH:-main}"
DIR="${DIR:-/opt/erp-pos}"
export ADMIN_USER="${ADMIN_USER:-erpadmin}"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\n\033[1;33m!!  %s\033[0m\n' "$*"; }

ask() {  # ask VAR "Question" default  (reads the keyboard even when this script itself comes from curl)
	local var="$1" question="$2" default="${3:-}" answer=""
	if [ -n "${!var:-}" ]; then return; fi
	local tries=0
	while [ -r /dev/tty ] && [ $tries -lt 5 ]; do
		read -r -p "$question${default:+ [$default]}: " answer < /dev/tty || true
		answer="${answer:-$default}"
		[ -n "$answer" ] && break
		echo "  This one is needed. Type an answer, or press Ctrl+C to stop."
		tries=$((tries + 1))
	done
	printf -v "$var" '%s' "${answer:-$default}"
}

secret() { openssl rand -base64 33 | tr -dc 'A-Za-z0-9' | head -c 32; }

compose_files() {  # the Compose files for a mode
	if [ "$1" = "saas" ]; then
		echo "-f docker/compose.yaml -f docker/compose.prod.yaml -f docker/compose.saas.yaml -f docker/compose.saas-prod.yaml"
	else
		echo "-f docker/compose.yaml -f docker/compose.prod.yaml"
	fi
}

write_env() {  # write_env <file>: docker/.env for MODE, DOMAIN, EMAIL, IMAGE_TAG
	local file="$1" site
	if [ "$MODE" = "saas" ]; then site="admin.$DOMAIN"; else site="$DOMAIN"; fi
	umask 077
	cat > "$file" <<ENV
# Written by docker/server/install.sh on $(date -u +%Y-%m-%d). Never commit this file or share it.
ERP_POS_MODE=$MODE
SITE_NAME=$site
ADMIN_PASSWORD=$(secret)
DB_ROOT_PASSWORD=$(secret)
ACME_EMAIL=$EMAIL
BACKUP_INTERVAL_SECONDS=86400
BACKUP_KEEP_DAYS=7
# the tested image; change the tag (e.g. sha-xxxxxxx) and run \`erp-pos update\` to move to another build
ERP_POS_IMAGE=ghcr.io/nyarunda/erp-pos:$IMAGE_TAG
ENV
	if [ "$MODE" = "saas" ]; then
		cat >> "$file" <<ENV
ADMIN_SITE=$site
PLATFORM_DOMAIN=$DOMAIN
PROVISION_ENVIRONMENT=production
ENV
	fi
}

valid_domain() { [[ "$1" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]; }

main() {
	[ "$(id -u)" -eq 0 ] || { echo "Run as root: sudo bash install.sh"; exit 1; }
	command -v git >/dev/null && command -v openssl >/dev/null || { apt-get update -q && apt-get install -y -q git openssl curl; }

	say "Downloading ERP-POS to $DIR"
	if [ -d "$DIR/.git" ]; then
		git -C "$DIR" fetch -q origin "$BRANCH"
		git -C "$DIR" checkout -q "$BRANCH"
		git -C "$DIR" pull -q --ff-only origin "$BRANCH"
	else
		git clone -q -b "$BRANCH" "$REPO_URL" "$DIR"
	fi

	say "Securing the server"
	bash "$DIR/docker/server/secure-server.sh"

	local env_file="$DIR/docker/.env"
	if [ -s "$env_file" ]; then
		say "Keeping the existing docker/.env"
		MODE="$(grep -E '^ERP_POS_MODE=' "$env_file" | cut -d= -f2 || true)"
		[ -n "$MODE" ] || { grep -q '^PLATFORM_DOMAIN=' "$env_file" && MODE=saas || MODE=single; }
	else
		say "Settings"
		ask MODE "Run as a service for many shops (saas) or for one shop (single)" "saas"
		[[ "$MODE" =~ ^(saas|single)$ ]] || { echo "Answer saas or single"; exit 1; }
		if [ "$MODE" = "saas" ]; then
			ask DOMAIN "Platform domain (shops get <name>.<domain>, the Control Center admin.<domain>)" ""
		else
			ask DOMAIN "The shop's address, e.g. pos.yourshop.co.ke" ""
		fi
		DOMAIN="$(echo "${DOMAIN:-}" | tr 'A-Z' 'a-z' | sed 's#^https\?://##; s#/.*##')"
		valid_domain "$DOMAIN" || { echo "'$DOMAIN' is not a domain name"; exit 1; }
		ask EMAIL "Email for the HTTPS certificates (Let's Encrypt)" ""
		[[ "$EMAIL" == *@*.* ]] || { echo "'$EMAIL' is not an email address"; exit 1; }
		ask IMAGE_TAG "Image to run (main = latest tested; or sha-xxxxxxx)" "main"
		write_env "$env_file"
		echo "Wrote $env_file (passwords generated)."
	fi
	chown -R "$ADMIN_USER:$ADMIN_USER" "$DIR"
	chmod 600 "$env_file"

	local files site
	files="$(compose_files "$MODE")"
	site="$(grep -E '^SITE_NAME=' "$env_file" | cut -d= -f2)"
	say "Checking DNS for $site"
	getent ahosts "$site" | awk '{print "  " $1}' | sort -u | head -4 || warn "$site does not resolve yet: add the DNS record first"

	say "Starting ERP-POS ($MODE)"
	cd "$DIR"
	# shellcheck disable=SC2086
	docker compose $files --env-file docker/.env pull -q
	# shellcheck disable=SC2086
	docker compose $files --env-file docker/.env up -d

	say "Waiting for the site to be created (5 to 15 minutes the first time)"
	local cid status=""
	# shellcheck disable=SC2086
	cid="$(docker compose $files --env-file docker/.env ps -aq create-site)"
	for _ in $(seq 1 240); do
		status="$(docker inspect -f '{{.State.Status}}' "$cid" 2>/dev/null || echo gone)"
		[ "$status" = "exited" ] && break
		sleep 5
	done
	# shellcheck disable=SC2086
	docker compose $files --env-file docker/.env logs --tail=8 create-site
	if [ "$(docker inspect -f '{{.State.ExitCode}}' "$cid")" != "0" ]; then
		warn "Site creation failed. See: erp-pos logs create-site"
		exit 1
	fi

	ln -sf "$DIR/docker/server/erp-pos" /usr/local/bin/erp-pos
	chmod +x "$DIR/docker/server/erp-pos"

	say "ERP-POS is running"
	echo "  Open:           https://$site"
	echo "  Sign in:        Administrator / the ADMIN_PASSWORD in $env_file"
	echo "                  (sudo grep ADMIN_PASSWORD $env_file); store it in your password manager"
	[ "$MODE" = "saas" ] && echo "  Then:           Shops Overview > Onboard a Shop"
	echo "  Later:          erp-pos status | logs | update | backup"
}

# run unless sourced; with bash <(curl ...) both are /dev/fd/NN
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
