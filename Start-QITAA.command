#!/bin/bash
cd "$(dirname "$0")" || exit 1
(
  for i in {1..25}; do
    if curl -fs --max-time 1 http://127.0.0.1:3456/health | grep -q 'qitaa-unified'; then
      open http://127.0.0.1:3456/source
      exit
    fi
    sleep 0.5
  done
) &
exec npm run unified
