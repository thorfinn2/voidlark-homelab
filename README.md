# Homelab Void Lark

Un petit réseau d'administration géré comme du code : ACL [Tailscale](https://tailscale.com/) en moindre privilège, **testées en CI**, durcissement Linux **réversible** avec Ansible, supervision Datadog, page de statut.

[![CI](https://github.com/thorfinn2/voidlark-homelab/actions/workflows/ci.yml/badge.svg)](https://github.com/thorfinn2/voidlark-homelab/actions/workflows/ci.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

*A homelab as code: default-deny Tailscale ACLs tested in CI, reversible Ansible hardening, Datadog, and a status page. This repository deploys nothing and stores no real secrets.*

## À quoi ça sert

Ce projet décrit comment gérer des machines à la maison **proprement et à distance**, comme du code : qui a le droit d'accéder à quoi, et comment les durcir de la même façon.

Exemple : autoriser l'accès SSH depuis un appareil d'administration (téléphone ou PC) vers les machines Linux, et refuser le reste (web, Bureau à distance). Cette règle est écrite dans la politique Tailscale et testée automatiquement à chaque modification. Ansible applique le même durcissement aux machines Linux déjà prévues dans l'inventaire, en une seule commande. Ce dépôt ne déploie rien tout seul.

Auteur : **Void Lark**.

Les adresses Tailscale, les noms MagicDNS, les clés et les jetons ne sont pas dans git. L'exécution lit des variables d'environnement. En pratique elles sont injectées par [Doppler](https://www.doppler.com/), sans SDK Doppler dans le code : les programmes ne voient que l'environnement.

Ce dépôt ne déploie rien. Il ne pousse pas la politique Tailscale, n'installe pas l'agent sur les machines, et ne crée pas l'application Heroku.

## À voir en deux minutes

1. [Politique Tailscale](policy/tailscale/policy.hujson) — refus par défaut, tags, SSH, tests exécutés en CI.
2. [Durcissement Ansible](docs/durcissement.md) — simulation `--check`, retour arrière, refus d'activer ufw hors de Tailscale.
3. [Modèle de menaces](docs/modele-de-menaces.md) — ce que le lab protège, et ce qu'il ne prouve pas.

## Machines

| Rôle | Système | Compte Unix | Identité Tailscale recommandée |
| --- | --- | --- | --- |
| Poste d'administration | Windows | — | utilisateur de `group:admin`, sans tag |
| Station | Linux | `vl-admin` | `tag:linux` |
| Portable | Linux | `HOMELAB_LAPTOP_USER` | `tag:linux` |
| Petit serveur (`lex`) | Linux, à confirmer | `HOMELAB_LEX_USER` | `tag:linux` |
| Hôte de services (`nexus`) | Linux, à confirmer | `HOMELAB_NEXUS_USER` | `tag:server` |

Les cinq sont sur le même tailnet. Le poste Windows n'est pas couvert par le playbook. `lex` et `nexus` sont déclarés dans le groupe `linux_pending` de l'inventaire et ne sont pas encore durcis par ce dépôt (voir [docs/durcissement.md](docs/durcissement.md)).

Le dépôt ne crée ni ne renomme le compte Unix : `vl-admin` doit déjà exister sur l'hôte, avec une clé dans `authorized_keys`, avant d'appliquer le playbook ou la politique SSH Tailscale.

## Carte du dépôt

| Chemin | Rôle |
| --- | --- |
| `policy/tailscale/policy.hujson` | Politique de moindre privilège, tags, SSH, tests |
| `ansible/` | Durcissement idempotent, simulation `--check`, retour arrière |
| `datadog/` | Agent, journaux, check réseau, moniteur JSON et Terraform |
| `status-page/` | Application Flask, `Procfile`, `app.json` |
| `docs/` | Architecture, modèle de menaces, runbook, post-mortem |
| `.github/workflows/` | CI, test ACL, application manuelle de l'ACL |

## Principes

- Déni par défaut sur le tailnet et sur le pare-feu des hôtes Linux.
- SSH Tailscale vers `tag:linux` et `tag:server` uniquement pour le compte `vl-admin`, jamais `root`.
- Le mode `check` (re-authentification 12 h) est réservé à `group:admin`. Un nœud tagué ne peut pas l'utiliser : c'est une contrainte Tailscale, documentée dans la politique.
- Aucun Funnel, aucun exit node, aucun subnet router.
- Les secrets vivent dans Doppler, puis dans les secrets GitHub ou l'environnement du service. Pas dans un fichier suivi.
- Le durcissement refuse de couper les mots de passe SSH s'il n'y a pas déjà une clé, et refuse d'activer ufw si la session n'arrive pas par `tailscale0`.

## Vérifier comme la CI

En une commande : `make check`.

Sinon, comme la CI :

```bash
python3 scripts/scan_secrets.py .
python3 scripts/validate_policy.py policy/tailscale/policy.hujson
python3 tests/test_policy.py
shellcheck scripts/*.sh

python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-ci.txt
ansible-galaxy collection install -r ansible/requirements.yml
( cd ansible && ansible-lint playbooks roles )
( cd ansible && ansible-playbook --syntax-check playbooks/harden.yml )
( cd ansible && ansible-playbook --syntax-check playbooks/rollback.yml )

python3 -m venv status-page/.venv
status-page/.venv/bin/pip install -r status-page/requirements-dev.txt
( cd status-page && .venv/bin/pytest -q )

terraform -chdir=datadog/terraform fmt -check
terraform -chdir=datadog/terraform init -backend=false
terraform -chdir=datadog/terraform validate
```

Le test distant Tailscale (`tailscale/gitops-acl-action`, action `test`) ne part jamais sur une pull request. Il tourne après fusion dans `main`, dans l'environnement `tailnet-test`, et seulement si le secret GitHub `TS_API_KEY` est présent. Sans ce secret, le job reste vert après la validation locale. Voir [docs/tailscale.md](docs/tailscale.md).

`scripts/check_compose_ports.py` refuse tout fichier compose qui publie un port ailleurs que sur `127.0.0.1` (Docker contourne ufw). Voir [docs/services-tailnet.md](docs/services-tailnet.md).

## Documentation

- [Architecture](docs/architecture.md)
- [Modèle de menaces](docs/modele-de-menaces.md)
- [Runbook](docs/runbook.md)
- [Modèle de post-mortem](docs/post-mortem.md)
- [Appliquer la politique Tailscale](docs/tailscale.md)
- [Durcissement Linux](docs/durcissement.md)
- [Services du tailnet (Docker, Serve)](docs/services-tailnet.md)
- [Datadog](docs/datadog.md)
- [Page de statut](docs/page-statut.md)

## Ce que la CI ne fait pas

- Elle n'applique pas l'ACL. Le workflow `Tailscale ACL (apply)` est manuel, ne part que depuis `main`, passe par l'environnement `tailnet-prod` et exige la saisie `apply`.
- Elle ne se connecte pas aux machines.
- Elle ne déploie pas Heroku et ne crée pas le moniteur Datadog (`terraform validate` ne fait pas `apply`).

## Licence

MIT. Copyright 2026 Void Lark. Voir [LICENSE](LICENSE).
