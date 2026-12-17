# syntax=docker/dockerfile:1
# ERP-POS image: ERPNext v15 + POSNext (with the Supermarket KE M-Pesa patch)
# + supermarket_ke + barcode_resolver, and pos_control (the SaaS Control Center, installed on the admin site only).
# Based on frappe_docker's images/layered/Containerfile (MIT, Frappe Technologies).
#
# You normally do not build this: CI publishes it as ghcr.io/nyarunda/erp-pos (see docker/compose.yaml).
# Build from the repository root:
#   docker build -f docker/Dockerfile -t erp-pos:local .
#
# Layers go from what changes least to what changes most, so a change to our apps rebuilds (and re-downloads)
# only the last small layers:
#   core   Frappe + ERPNext + POSNext (pinned, patched, built)   changes with docker/apps.json, versions, the patch
#   ours   supermarket_ke, barcode_resolver, pos_control          changes with our code (seconds to build)
#   final  frappe/base + core's pieces as separate layers + ours

ARG FRAPPE_BRANCH=version-15

FROM frappe/build:${FRAPPE_BRANCH} AS core

ARG FRAPPE_BRANCH=version-15
# Exact versions this repository was tested with. Change together, then re-test.
ARG FRAPPE_VERSION=v15.130.1
# ERPNext version is set in docker/apps.json (v15.129.0)
ARG POSNEXT_COMMIT=4314b0365a360f365e2fda88433398c9d3fe00d3
ARG FRAPPE_PATH=https://github.com/frappe/frappe
# Change this to force a fresh download of ERPNext / POSNext
ARG CACHE_BUST=""

USER frappe

# 1. Frappe + ERPNext + POSNext from GitHub
COPY --chown=frappe:0 docker/apps.json /opt/frappe/apps.json
RUN : "${CACHE_BUST}" && \
  bench init --apps_path=/opt/frappe/apps.json \
    --frappe-branch=${FRAPPE_VERSION} \
    --frappe-path=${FRAPPE_PATH} \
    --no-procfile \
    --no-backups \
    --skip-redis-config-generation \
    --verbose \
    /home/frappe/frappe-bench

WORKDIR /home/frappe/frappe-bench

# 2. POSNext at the tested commit, plus our patch (M-Pesa dialog, stock line, weighed qty, eTIMS print wait, EOD fix)
COPY --chown=frappe:0 posnext_mpesa /tmp/posnext_mpesa
RUN git -C apps/pos_next fetch -q --depth 1 upstream ${POSNEXT_COMMIT} && \
  git -C apps/pos_next -c advice.detachedHead=false checkout -q ${POSNEXT_COMMIT} && \
  git -C apps/pos_next apply /tmp/posnext_mpesa/supermarket-ke-posnext.patch && \
  (cd apps/pos_next/POS && yarn install --non-interactive && yarn build) && \
  yarn cache clean && \
  find apps -mindepth 1 -path "*/.git" | xargs rm -fr && \
  rm -rf /tmp/posnext_mpesa apps/pos_next/POS/node_modules && \
  mkdir -p config && \
  chmod -R g=u /home/frappe/frappe-bench

FROM core AS ours

# 3. Our apps from this repository (built here; installed into the final image below)
COPY --chown=frappe:0 apps/supermarket_ke apps/supermarket_ke
COPY --chown=frappe:0 apps/barcode_resolver apps/barcode_resolver
COPY --chown=frappe:0 platform/pos_control apps/pos_control
RUN env/bin/pip install --no-cache-dir --no-deps -e apps/supermarket_ke -e apps/barcode_resolver -e apps/pos_control && \
  # the full app list (bench's file has no trailing newline, so appending glued names together)
  printf "frappe\nerpnext\npos_next\nsupermarket_ke\nbarcode_resolver\npos_control\n" > sites/apps.txt && \
  for app in $(cat sites/apps.txt); do test -d "apps/$app" || { echo "missing app: $app"; exit 1; }; done && \
  bench build --app supermarket_ke && \
  bench build --app barcode_resolver && \
  bench build --app pos_control && \
  echo "{}" > sites/common_site_config.json && \
  chmod -R g=u apps/supermarket_ke apps/barcode_resolver apps/pos_control sites

FROM frappe/base:${FRAPPE_BRANCH} AS backend

USER frappe
WORKDIR /home/frappe/frappe-bench

# The big, rarely changing pieces, one layer each: an update to our apps leaves these layers as they are, so a
# `docker compose pull` downloads only the small layers at the end.
COPY --from=core --chown=frappe:0 /home/frappe/frappe-bench/env env
COPY --from=core --chown=frappe:0 /home/frappe/frappe-bench/apps/frappe apps/frappe
COPY --from=core --chown=frappe:0 /home/frappe/frappe-bench/apps/erpnext apps/erpnext
COPY --from=core --chown=frappe:0 /home/frappe/frappe-bench/apps/pos_next apps/pos_next
COPY --from=core --chown=frappe:0 /home/frappe/frappe-bench/config config

# Our apps (small)
COPY --from=ours --chown=frappe:0 /home/frappe/frappe-bench/apps/supermarket_ke apps/supermarket_ke
COPY --from=ours --chown=frappe:0 /home/frappe/frappe-bench/apps/barcode_resolver apps/barcode_resolver
COPY --from=ours --chown=frappe:0 /home/frappe/frappe-bench/apps/pos_control apps/pos_control
COPY --from=ours --chown=frappe:0 /home/frappe/frappe-bench/sites sites

# Register our apps with the Python environment (they have no dependencies), and keep the assets in the image; the
# entrypoint links them into the sites volume
RUN env/bin/pip install --no-cache-dir --no-deps -e apps/supermarket_ke -e apps/barcode_resolver -e apps/pos_control >/dev/null && \
  env/bin/python -c "import supermarket_ke, barcode_resolver, pos_control, pos_next, erpnext" && \
  mkdir -p logs && \
  chmod g=u /home/frappe/frappe-bench && \
  cp -r sites/assets assets && \
  rm -rf sites/assets

VOLUME [ \
  "/home/frappe/frappe-bench/sites", \
  "/home/frappe/frappe-bench/logs" \
]

USER root
COPY docker/resources/main-entrypoint.sh /usr/local/bin/entrypoint.sh
COPY docker/resources/start.sh /usr/local/bin/start.sh
RUN chmod 755 /usr/local/bin/entrypoint.sh /usr/local/bin/start.sh

USER frappe
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["start.sh"]
