#!/usr/bin/env bash
# Durcit les hôtes Linux. Sans --check, exige hardening_apply côté playbook.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$script_dir/lib.sh"

usage() {
  cat <<'EOF'
Usage : scripts/harden.sh [--check] [--diff]

  --check   simulation Ansible (aucune modification)
  --diff    affiche le diff des fichiers

Variables requises (Doppler) : HOMELAB_STATION_HOST, HOMELAB_LAPTOP_HOST,
HOMELAB_LAPTOP_USER.

Retour arrière : scripts/rollback.sh et docs/durcissement.md
EOF
}

check=0
show_diff=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) check=1 ;;
    --diff) show_diff=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      printf 'Option inconnue.\n' >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

require_cmd ansible-playbook
require_homelab_env
print_console_rollback

args=(playbooks/harden.yml)
if [[ "$check" -eq 1 ]]; then
  args+=(--check)
else
  args+=(-e hardening_apply=true)
fi
if [[ "$show_diff" -eq 1 ]]; then
  args+=(--diff)
fi

root="$(repo_root)"
cd "$root/ansible"
exec ansible-playbook "${args[@]}"

