#!/usr/bin/env bash
# Retire les réglages déposés par le rôle hardening.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$script_dir/lib.sh"

usage() {
  cat <<'EOF'
Usage : scripts/rollback.sh [--check] [--diff]

  --check   simulation Ansible
  --diff    affiche le diff

Hors SSH, utiliser les commandes locales affichées ci-dessous.
Les paquets installés ne sont pas désinstallés.
EOF
}

check=0
show_diff=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) check=1 ;;
    --diff) show_diff=1 ;;
    -h|--help)
      usage
      print_console_rollback
      exit 0
      ;;
    *)
      printf 'Option inconnue.\n' >&2
      exit 2
      ;;
  esac
  shift
done

require_cmd ansible-playbook
require_homelab_env
print_console_rollback

args=(playbooks/rollback.yml)
if [[ "$check" -eq 1 ]]; then
  args+=(--check)
else
  args+=(-e hardening_rollback_apply=true)
fi
if [[ "$show_diff" -eq 1 ]]; then
  args+=(--diff)
fi

root="$(repo_root)"
cd "$root/ansible"
exec ansible-playbook "${args[@]}"
