# erp-pos update works as root: requirements

*Branch `fix/erp-pos-git-owner`. A small fix: requirements only.*

## Why

On the Contabo VPS (21 Dec), `erp-pos update` run as root stopped with git's "detected dubious ownership in repository
at '/opt/erp-pos'". The installer gives `/opt/erp-pos` to the admin user (`erpadmin`); git refuses another user's
repository, and a pull as root would leave root-owned files the admin user cannot change.

## What

1. `erp-pos update` run as root pulls the code as the folder's owner (with `runuser`); run as the owner it pulls as
   before. New files stay owned by the folder's owner.
2. An unknown command (for example a typo, `erp-pos update~`) says "unknown command" before the help.

## Checked by

Tested with a repository owned by another user and Docker stubbed: the pull succeeds as root and the new file belongs
to the owner; shellcheck in CI. On the server: `erp-pos update` as root.
