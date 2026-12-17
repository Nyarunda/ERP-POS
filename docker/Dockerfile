# syntax=docker/dockerfile:1
# ERP-POS image: ERPNext v15 + POSNext (with the Supermarket KE M-Pesa patch)
# + supermarket_ke + barcode_resolver, and pos_control (the SaaS Control Center, installed on the admin site only).
# Based on frappe_docker's images/layered/Containerfile (MIT, Frappe Technologies).
#
# Build from the repository root:
#   docker build -f docker/Dockerfile -t erp-pos:local .

ARG FRAPPE_BRANCH=version-15

FROM frappe/build:${FRAPPE_BRANCH} AS builder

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

# 2. Our apps from this repository
COPY --chown=frappe:0 apps/supermarket_ke apps/supermarket_ke
COPY --chown=frappe:0 apps/barcode_resolver apps/barcode_resolver
COPY --chown=frappe:0 platform/pos_control apps/pos_control
COPY --chown=frappe:0 posnext_mpesa /tmp/posnext_mpesa

RUN env/bin/pip install --no-cache-dir -e apps/supermarket_ke -e apps/barcode_resolver -e apps/pos_control && \
  # write the full app list (bench's file has no trailing newline, so appending glued names together)
  printf "frappe\nerpnext\npos_next\nsupermarket_ke\nbarcode_resolver\npos_control\n" > sites/apps.txt && \
  for app in $(cat sites/apps.txt); do test -d "apps/$app" || { echo "missing app: $app"; exit 1; }; done && \
  # 3. POSNext at the tested commit, plus our patch (M-Pesa dialog, weighed-qty fix, eTIMS print wait)
  git -C apps/pos_next fetch -q --depth 1 upstream ${POSNEXT_COMMIT} && \
  git -C apps/pos_next -c advice.detachedHead=false checkout -q ${POSNEXT_COMMIT} && \
  git -C apps/pos_next apply /tmp/posnext_mpesa/supermarket-ke-posnext.patch && \
  (cd apps/pos_next/POS && yarn install --non-interactive && yarn build) && \
  bench build --app supermarket_ke && \
  bench build --app barcode_resolver && \
  bench build --app pos_control && \
  echo "{}" > sites/common_site_config.json && \
  find apps -mindepth 1 -path "*/.git" | xargs rm -fr && \
  rm -rf /tmp/posnext_mpesa && \
  chmod -R g=u /home/frappe/frappe-bench

FROM frappe/base:${FRAPPE_BRANCH} AS backend

USER frappe

COPY --from=builder --chown=frappe:0 /home/frappe/frappe-bench /home/frappe/frappe-bench

WORKDIR /home/frappe/frappe-bench

# Keep assets in the image; the entrypoint links them into the sites volume
RUN chmod g=u /home/frappe/frappe-bench && \
  cp -r /home/frappe/frappe-bench/sites/assets /home/frappe/frappe-bench/assets && \
  rm -rf /home/frappe/frappe-bench/sites/assets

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
