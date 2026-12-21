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

## Follow-up (PR #12, 21 Dec)

The first `erp-pos update` after PR #10 failed with "insufficient permission for adding an object to repository
database .git/objects": the update before it had pulled as root (with `safe.directory`), leaving root-owned folders in
`.git/objects`, and the new command pulls as `erpadmin`.

3. When run as root, `erp-pos update` first gives back to the folder's owner any file in `.git` that is not theirs.

Checked by: the exact error reproduced on a copy with root-owned object folders using the previous command; the fixed
command pulls and leaves no root-owned files.
