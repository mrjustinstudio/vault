#!/usr/bin/env bash
# Start a throwaway copy of The Vault for the quality checks that need one
# running (.github/workflows/quality.yml), from the image the image job built.
#
#   .github/scripts/start_copy.sh [--no-people]
#
# 1. Loads the image (vault-image.tar.gz in the working folder).
# 2. Shuts the copy in: anything it starts toward the internet is refused, so
#    nothing a check makes it do can reach IGDB, Arcadarr or anyone else. It
#    can still answer this runner. A test connection proves the wall is up.
# 3. Starts it on http://127.0.0.1:6809 with background jobs off and an empty
#    data folder, as this runner's user (PUID/PGID), and waits for it.
# 4. Adds made-up games (ci_seed.py).
# 5. Unless --no-people: makes ci-admin and ci-member (ci_people.py). With
#    --no-people the setup code goes to VAULT_SETUP_CODE instead, for a check
#    that makes the first admin the way a person does, on the setup page.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
url="http://127.0.0.1:6809"
data="${RUNNER_TEMP:-/tmp}/vault-data"

docker load --input vault-image.tar.gz
mkdir -p "$data"

subnet="$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Subnet}}')"
sudo iptables -I DOCKER-USER -s "$subnet" ! -d "$subnet" -m conntrack --ctstate NEW -j REJECT
echo "The copy's network ($subnet) can't start connections outside itself"

# unless-stopped, as docker-compose.yml has it: Restart (in the account menu,
# which ZAP's crawler can click) ends the process for the restart policy to
# start it again, and without one the copy would stay down.
docker run --detach --name vault --restart unless-stopped \
  --publish 127.0.0.1:6809:6809 \
  --env PUID="$(id -u)" --env PGID="$(id -g)" \
  --env THEVAULT_BACKGROUND_JOBS=false \
  --volume "$data:/data" \
  --volume "$here:/ci:ro" \
  vault-ci:test

for _ in $(seq 1 90); do
  if curl --silent --fail "$url/api/system/health" > /dev/null; then break; fi
  sleep 1
done
if ! curl --silent --fail "$url/api/system/health"; then
  docker logs vault
  exit 1
fi
echo

if docker exec vault python -c "import socket; socket.create_connection(('1.1.1.1', 443), timeout=5)" 2> /dev/null; then
  echo "The copy reached the internet: the wall isn't up" >&2
  exit 1
fi
echo "Checked: the copy can't reach the internet"

docker exec --user "$(id -u):$(id -g)" vault python /ci/ci_seed.py

echo "VAULT_URL=$url" >> "${GITHUB_ENV:-/dev/null}"
if [ "${1:-}" = "--no-people" ]; then
  code="$(tr -d '[:space:]' < "$data/setup-code.txt")"
  echo "::add-mask::$code"
  echo "VAULT_SETUP_CODE=$code" >> "${GITHUB_ENV:-/dev/null}"
else
  VAULT_URL="$url" python3 "$here/ci_people.py" "$data/setup-code.txt"
fi
