#!/usr/bin/env bash
# Écrit un drop-in systemd pour DD_API_KEY, hors du dépôt, mode 0600.
set -euo pipefail

if [[ -z "${DD_API_KEY:-}" ]]; then
  printf 'DD_API_KEY est vide. Lancez ce script via Doppler.\n' >&2
  exit 2
fi

if [[ "${#DD_API_KEY}" -lt 32 ]]; then
  printf 'DD_API_KEY est trop courte.\n' >&2
  exit 2
fi

case "${DD_API_KEY}" in
  CHANGE_ME|placeholder|xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx)
    printf 'DD_API_KEY est une valeur fictive.\n' >&2
    exit 2
    ;;
esac

site="${DD_SITE:-us5.datadoghq.com}"
if [[ "$site" != "us5.datadoghq.com" ]]; then
  printf 'DD_SITE doit valoir us5.datadoghq.com pour ce homelab.\n' >&2
  exit 2
fi

dest="${1:-${HOME}/.config/voidlark/datadog-agent.drop-in.conf}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "$dest" in
  "$root"|"$root"/*)
    printf 'Refus : la destination est dans le dépôt git.\n' >&2
    exit 2
    ;;
esac

mkdir -p -- "$(dirname -- "$dest")"
umask 077
tmp="$(mktemp "${TMPDIR:-/tmp}/voidlark-dd.XXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
printf '[Service]\nEnvironment=DD_SITE=%s\nEnvironment=DD_API_KEY=%s\n' \
  "$site" "$DD_API_KEY" >"$tmp"
install -m 0600 -- "$tmp" "$dest"
printf 'Drop-in écrit en mode 0600 hors du dépôt.\n' >&2
printf 'Copie root : /etc/systemd/system/datadog-agent.service.d/10-doppler.conf\n' >&2
printf 'Puis : sudo systemctl daemon-reload && sudo systemctl restart datadog-agent\n' >&2
