# Prebuilt image: requirements

*Branch `chore/prebuilt-image`. A build fix: requirements only.*

## Why

Building the image on the owner's Windows PC takes over an hour, and every `git pull` + `--build` repeated most of
it. Our apps were copied in before POSNext's `yarn install` / `yarn build`, so any change to our code rebuilt POSNext.
The final stage copied the whole bench as one layer, so any change made a new layer of several GB.

## What

1. CI builds the image with a layer cache and, after every check passes, publishes it to
   `ghcr.io/nyarunda/erp-pos` as `:sha-<commit>` and `:<branch>` (`:main` from `main`). Nothing is published for
   forks or the weekly POSNext check.
2. `docker/compose.yaml` runs the published image (`ERP_POS_IMAGE`, default `:main`). Users `pull` and `up -d`;
   nothing is built on their machine.
3. Building locally is optional: `docker/compose.build.yaml` (tag `erp-pos:local`).
4. The Dockerfile's layers go from what changes least to what changes most: Frappe + ERPNext, then POSNext with our
   patch, then our apps; the final stage copies the big pieces as separate layers. A change to our apps rebuilds and
   re-downloads only small layers.
5. A server can pin one tested build (`ERP_POS_IMAGE=...:sha-<commit>`).

## Checked by

CI: the same smoke test, Control Center tests and real shop build run on the image before it is published; then a
pull of the published image (manual: README commands on the owner's PC).
