#!/usr/bin/env bash
set -uo pipefail

if [ "$#" -lt 3 ]; then
  echo "usage: $0 <id> <title> <command> [args...]" >&2
  exit 2
fi

id="$1"
title="$2"
shift 2

reports_dir="${REPORTS_DIR:-reports}"
mkdir -p "$reports_dir"
log_file="$reports_dir/$id.log"
meta_file="$reports_dir/$id.meta"

echo "::group::[$id] $title"
echo "\$ $*"
start=$(date +%s)
"$@" 2>&1 | tee "$log_file"
status=${PIPESTATUS[0]}
end=$(date +%s)
echo "::endgroup::"

{
  printf 'title=%s\n' "$title"
  printf 'command=%s\n' "$*"
  printf 'exit_code=%s\n' "$status"
  printf 'duration=%s\n' "$((end - start))"
} > "$meta_file"

echo "[$id] $title -> exit code $status"
exit "$status"
