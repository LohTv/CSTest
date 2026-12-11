#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ ! -f .env ]]; then
  echo 'Run python3 prepare.py from the project directory first.' >&2
  exit 1
fi
# prepare.py writes validated host/user values and hexadecimal passwords.
source ./.env
umask 077
if [[ ! -f tunnel/id_ed25519 ]]; then
  ssh-keygen -t ed25519 -N '' -C 'random-number-tunnel' -f tunnel/id_ed25519
fi
chmod 600 tunnel/id_ed25519
touch tunnel/known_hosts
chmod 600 tunnel/known_hosts
echo 'Compare any new SSH host fingerprint with the teacher before accepting it.'
echo 'Enter the classroom SSH password when ssh-copy-id asks for it.'
ssh-copy-id \
  -i tunnel/id_ed25519.pub \
  -p "$CLASSROOM_SSH_PORT" \
  -o UserKnownHostsFile="$PWD/tunnel/known_hosts" \
  "$CLASSROOM_USER@$CLASSROOM_HOST"
echo 'Testing unattended key login (there should be no password prompt)...'
ssh \
  -i tunnel/id_ed25519 \
  -p "$CLASSROOM_SSH_PORT" \
  -o IdentitiesOnly=yes \
  -o BatchMode=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$PWD/tunnel/known_hosts" \
  "$CLASSROOM_USER@$CLASSROOM_HOST" hostname
echo 'Key login succeeded. You can now start the Compose tunnel profile.'
