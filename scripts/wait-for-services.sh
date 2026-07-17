#!/usr/bin/env bash
set -euo pipefail

host="${1:-127.0.0.1}"
api_port="${2:-8000}"
web_port="${3:-3000}"

until curl -fsS "http://${host}:${api_port}/api/health" >/dev/null; do
  echo "waiting for api..."
  sleep 2
done

until curl -fsS "http://${host}:${web_port}" >/dev/null; do
  echo "waiting for web..."
  sleep 2
done

echo "services are ready"
