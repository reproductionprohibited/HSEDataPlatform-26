#!/usr/bin/env bash
set -euo pipefail
# Оставить этот терминал открытым; Ctrl+C закрывает только туннель.
exec ssh -N -L "127.0.0.1:${LOCAL_PORT:-18088}:${SUPERSET_HOST:-127.0.0.1}:8088" \
  -i "${SSH_KEY:-$HOME/.ssh/id_ed25519}" \
  -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=15 \
  -o ServerAliveInterval=30 -o ServerAliveCountMax=3 team15@171.22.73.82
