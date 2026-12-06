# Modèle de menaces

Périmètre : le tailnet, les hôtes Linux (y compris `lex` et `nexus`, pas encore durcis), la politique versionnée, l'agent Datadog, la page de statut. Le poste Windows est un client d'administration, pas une cible du playbook.

Le dépôt est un portfolio. Il peut être public. La politique ne doit donc pas dépendre du secret de sa propre existence : pas d'adresse, pas de nom MagicDNS réel, pas de jeton.

## Actifs

| Actif | Pourquoi il compte |
| --- | --- |
| Session d'administration SSH | Porte d'entrée des hôtes Linux |
| Politique Tailscale | Décide qui joint quel port |
| Clés SSH et clé API Tailscale | Vol = accès ou modification de la politique |
| `DD_API_KEY`, `DD_APP_KEY` | Écriture et lecture de la supervision |
| `HEARTBEAT_TOKEN`, `SENTRY_DSN` | Faux signaux de vie, fuite d'erreurs |
| Journaux `auth.log` | Preuve des échecs SSH, parfois des commandes sudo |
| Disponibilité du homelab | Usage personnel, pas un service tiers |

Il n'y a pas de donnée de production ni de compte d'une autre personne.

## Acteurs

- Void Lark, opérateur unique, depuis le poste Windows.
- Quelqu'un sur Internet qui trouve un port SSH exposé par erreur.
- Quelqu'un qui vole un des portables Linux, allumé ou éteint.
- Un processus déjà sur un `tag:linux` qui tente de joindre l'autre machine.
- Un lecteur du dépôt public, ou un workflow GitHub modifié.

Tailscale, GitHub, Doppler, Datadog, Heroku et Sentry sont des tiers acceptés. Leur compromission sort du périmètre de correction de ce dépôt.

## Hypothèses

- Un seul humain. `group:admin` ne doit contenir que son identifiant de tailnet.
- Les hôtes Linux sont tagués `tag:linux` et ne restent pas authentifiés comme l'utilisateur.
- Le poste Windows n'est pas tagué, pour conserver le SSH `check`.
- Une clé SSH est déjà dans `authorized_keys` avant le durcissement.
- L'opérateur sait revenir en console physique si ufw ou sshd se ferment.
- Le matériel ancien n'a pas de Secure Boot utile. Le chiffrement de disque n'est pas mis en place par ce playbook.

## Surfaces

1. Coordination et politique Tailscale.
2. `sshd` sur les Linux, normalement joignable seulement via `tailscale0`.
3. Agent Datadog et ses fichiers de configuration.
4. Dyno Heroku : variables, signaux de vie, sondes HTTP.
5. GitHub Actions, qui détient `TS_API_KEY` seulement si le secret a été créé. Les jobs de pull request n'y ont pas accès ; l'application passe par un environnement protégé.
6. Dépôt git, qui ne doit rien contenir de réutilisable.

## Scénarios

| ID | Menace | Scénario | Contrôle dans ce dépôt | Reste accepté |
| --- | --- | --- | --- | --- |
| S1 | Usurpation | Clé SSH copiée | Clé seulement, pas de mot de passe, `AllowUsers` sur la station Linux | Une clé volée suffit encore |
| S2 | Usurpation | Compte Tailscale volé | SSH `check` 12 h pour `group:admin` | Le tag `tag:admin` est en `accept` s'il est utilisé |
| S3 | Falsification | Politique élargie par erreur | Tests dans le fichier, CI locale, action `test` après fusion si `TS_API_KEY` existe, application depuis `main` seulement via l'environnement `tailnet-prod` | L'application remplace toute la politique |
| S4 | Falsification | Drop-in sshd cassé | `sshd -t` puis restauration du fichier, reload seulement si le test passe | — |
| S5 | Élévation | SSH root | `PermitRootLogin no` et `users` sans `root` | Un sudo local reste possible pour `vl-admin` |
| S6 | Déplacement latéral | un hôte Linux vers l'autre | Aucun grant `tag:linux` vers `tag:linux` | Le réseau local hors Tailscale n'est pas filtré par l'ACL |
| S7 | Déni de service | ufw enferme l'opérateur | Entrant refusé sauf `tailscale0`, contrôle de la session avant activation | Perte de Tailscale = console physique |
| S8 | Déni de service | fail2ban banit le tailnet | `ignoreip` inclut le préfixe CGNAT `100.64.0.0/10` | Un pair déjà dans le tailnet n'est pas banni |
| S9 | Divulgation | Secret commité | Scan CI, `.gitignore`, drop-in Datadog refusé dans le dépôt | Un historique git déjà poussé ne s'efface pas seul |
| S10 | Divulgation | Page de statut qui sonde le metadata Heroku | Refus des adresses non publiques et des redirections | Un opérateur qui contrôle les variables contrôle le dyno |
| S11 | Réputation | Brute force SSH | ufw, fail2ban, moniteur Datadog au-delà de 10 échecs en 5 min | Le moniteur n'existe qu'après `terraform apply` |
| S12 | Répudiation | Changement d'identité local | auditd sur passwd, shadow, sudoers, sshd, sans drapeau immuable | Les journaux locaux peuvent être effacés par root |

STRIDE est le fil des lignes : usurpation (S1, S2), falsification (S3, S4), répudiation (S12), divulgation (S9, S10), déni de service (S7, S8, S11), élévation (S5, S6).

## Contrôles explicitement absents

- Chiffrement du disque, Secure Boot, durcissement Windows, BitLocker.
- Double personne pour appliquer l'ACL. Le mot `apply` sur le workflow manuel est un garde-fou, pas une revue à quatre yeux. L'environnement GitHub `tailnet-prod` ajoute un relecteur dès qu'il est configuré dans les réglages du dépôt.
- WAF, IDS réseau, sauvegarde chiffrée hors site.
- Interdiction de Funnel au-delà de l'absence de l'attribut : quelqu'un qui édite la politique dans la console peut le rajouter. Les tests ne couvrent pas les attributs de nœud. La revue du diff reste nécessaire.
- Rotation automatique des clés. Le runbook décrit la rotation manuelle. Les clés d'API Tailscale expirent au plus tard au bout de 90 jours.

## Décision

Le homelab accepte le risque d'un opérateur unique et d'un portable ancien. Il n'accepte pas un SSH root, un tailnet ouvert, ni des secrets dans git.

