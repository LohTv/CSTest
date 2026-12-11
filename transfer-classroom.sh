#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
source ./local/.env
if [[ ! -f classroom/.env ]]; then
  echo 'Run prepare.py first.' >&2
  exit 1
fi
project_name=$(sed -n 's/^COMPOSE_PROJECT_NAME=//p' classroom/.env)
if [[ ! "$project_name" =~ ^random-publisher-[a-f0-9]{8}$ ]]; then
  echo 'Invalid generated classroom project name.' >&2; exit 1
fi
# Optional assigned classroom folder, e.g. test/student-name.
remote_dir=${1:-$project_name}
if [[ $# -gt 1 || ! "$remote_dir" =~ ^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$ ]]; then
  echo 'Usage: bash transfer-classroom.sh [relative/classroom-directory]' >&2
  exit 1
fi
ssh_args=(
  -i "$PWD/local/tunnel/id_ed25519"
  -o IdentitiesOnly=yes
  -o BatchMode=yes
  -o StrictHostKeyChecking=yes
  -o "UserKnownHostsFile=$PWD/local/tunnel/known_hosts"
)
destination="$CLASSROOM_USER@$CLASSROOM_HOST"
ssh "${ssh_args[@]}" -p "$CLASSROOM_SSH_PORT" "$destination" \
  "umask 077; mkdir -p \"\$HOME/$remote_dir\" && cd \"\$HOME/$remote_dir\" || exit 1; for file in compose.yaml Dockerfile requirements.txt publisher.py .dockerignore .env; do if [ -e \"\$file\" ] || [ -L \"\$file\" ]; then echo 'Destination already contains publisher files; refusing to overwrite.' >&2; exit 1; fi; done"
scp_host="$CLASSROOM_HOST"
if [[ "$scp_host" == *:* ]]; then
  scp_host="[$scp_host]"
fi
scp -p "${ssh_args[@]}" -P "$CLASSROOM_SSH_PORT"   classroom/compose.yaml classroom/Dockerfile classroom/requirements.txt   classroom/publisher.py classroom/.dockerignore classroom/.env   "$CLASSROOM_USER@$scp_host:$remote_dir/"
echo "Copied the publisher to ~/$remote_dir on the classroom VM."
echo "On the classroom VM, run: cd ~/$remote_dir"
