#!/usr/bin/env bash
# Fonctions partagées par les scripts d'exploitation. Ne pas exécuter seul.

repo_root() {
  (cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
}

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'Commande introuvable : %s\n' "$cmd" >&2
    exit 127
  fi
}

require_runtime_var() {
  local name="$1"
  local value="${!name-}"
  if [[ -z "$value" ]]; then
    printf '%s est vide. Injectez-le via Doppler, pas via un fichier suivi.\n' "$name" >&2
    exit 2
  fi
  case "$value" in
    *example.ts.net*|*PLACEHOLDER*|*example.com*)
      printf '%s est encore une valeur fictive.\n' "$name" >&2
      exit 2
      ;;
  esac
}

require_unix_user() {
  local name="$1"
  require_runtime_var "$name"
  local value="${!name}"
  if [[ ! "$value" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
    printf '%s ne ressemble pas à un compte Unix (minuscules, pas root).\n' "$name" >&2
    exit 2
  fi
  if [[ "$value" == "root" || "$value" == "remplacer_utilisateur_unix" ]]; then
    printf '%s est refusé (root ou valeur fictive).\n' "$name" >&2
    exit 2
  fi
}

require_homelab_env() {
  require_runtime_var HOMELAB_STATION_HOST
  require_runtime_var HOMELAB_LAPTOP_HOST
  require_unix_user HOMELAB_LAPTOP_USER
}

print_console_rollback() {
  cat <<'EOF' >&2
Si SSH est déjà perdu, devant la machine :
  sudo ufw disable
  sudo rm -f /etc/ssh/sshd_config.d/00-voidlark-hardening.conf
  sudo sshd -t && sudo systemctl reload ssh
  sudo rm -f /etc/fail2ban/jail.d/voidlark-sshd.local
  sudo systemctl reload fail2ban || true
  sudo rm -f /etc/audit/rules.d/voidlark-homelab.rules
  sudo augenrules --load || true
  sudo rm -f /etc/apt/apt.conf.d/20auto-upgrades /etc/apt/apt.conf.d/52voidlark-unattended-upgrades
Détail : docs/durcissement.md
EOF
}

