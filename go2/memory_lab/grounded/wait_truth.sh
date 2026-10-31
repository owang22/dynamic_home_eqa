#!/usr/bin/env bash
# Wait (up to 45 min) for a free GPU on the H100's :8300, then run truth.py.
cd "$(dirname "$0")"
for i in $(seq 1 45); do
  if curl -s -m 60 http://172.17.45.79:8300/v1/chat/completions -H 'Content-Type: application/json' \
     -d '{"model":"Qwen/Qwen3.6-35B-A3B-FP8","max_tokens":3,"messages":[{"role":"user","content":"hi"}],"chat_template_kwargs":{"enable_thinking":false}}' \
     | grep -q '"choices"'; then
    echo "h100 free at $(date +%T)"; exec python3 truth.py --workers 6
  fi
  sleep 60
done
echo "h100 still busy at $(date +%T), gave up"
