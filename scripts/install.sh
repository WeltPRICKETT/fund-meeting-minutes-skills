#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
target_root="${CODEX_HOME:-${HOME}/.codex}/skills"

if [[ "${1:-}" == "--target" ]]; then
  if [[ -z "${2:-}" ]]; then
    echo "--target requires an absolute directory" >&2
    exit 2
  fi
  target_root="$2"
fi

if [[ "$target_root" != /* ]]; then
  echo "Target must be an absolute directory: $target_root" >&2
  exit 2
fi

mkdir -p "$target_root"

# Preflight both destinations so installation is all-or-nothing.
for skill_name in private-fund-minutes public-fund-minutes; do
  destination_dir="$target_root/$skill_name"
  if [[ -e "$destination_dir" ]]; then
    echo "Refusing to overwrite existing skill: $destination_dir" >&2
    exit 2
  fi
done

for skill_name in private-fund-minutes public-fund-minutes; do
  source_dir="$project_root/skills/$skill_name"
  destination_dir="$target_root/$skill_name"
  cp -R "$source_dir" "$destination_dir"
  echo "Installed $skill_name -> $destination_dir"
done

echo "Templates were not installed. Import each user's own DOCX template before first use."
