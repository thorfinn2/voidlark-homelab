# Durcissement Linux

Playbook : `ansible/playbooks/harden.yml`. Rôle : `ansible/roles/hardening`. Cibles : le groupe `linux_harden` (station Linux, compte `vl-admin`, et portable).

Le dépôt ne crée ni ne renomme le compte Unix. `vl-admin` (et le compte du portable, une fois renseigné) doit déjà exister sur l'hôte, avec une clé dans `authorized_keys`, avant d'appliquer le playbook ou la politique SSH Tailscale. Sinon le drop-in `AllowUsers` et les règles SSH Tailscale coupent l'accès au compte actuel.

Le rôle est idempotent : un second passage ne réécrit pas la sauvegarde d'origine et repose les mêmes fichiers. Il est réversible : `ansible/playbooks/rollback.yml` retire ces fichiers. Les paquets installés restent.

## Ce qui est posé

| Couche | Réglage |
| --- | --- |
| Paquets | `ufw`, `fail2ban`, `auditd`, `unattended-upgrades`, `rsyslog` |
| SSH | drop-in `/etc/ssh/sshd_config.d/00-voidlark-hardening.conf` : clé seulement, pas de root, pas de forwarding |
| Station Linux | `AllowUsers vl-admin` |
| fail2ban | jail `sshd`, backend systemd, le préfixe CGNAT n'est pas banni |
| auditd | watches sur passwd, shadow, sudoers, sshd, fail2ban, `auth.log`. Pas de `-e 2` |
| Mises à jour | origines de sécurité, pas de reboot automatique |
| ufw | entrant refusé, sortant autorisé, entrant autorisé sur `tailscale0`, puis activation |

PAM reste actif. Couper `UsePAM` casserait les sessions Mint même avec une clé. Le mot de passe SSH est coupé par `PasswordAuthentication no` et `AuthenticationMethods publickey`.

Le drop-in est en `00-` parce que l'include est en tête de `sshd_config` et qu'OpenSSH garde la première valeur lue. Le pré-vol vérifie cette première directive.

## Pré-vol

Le playbook s'arrête avant de modifier l'hôte si :

- on n'est pas en simulation et `hardening_apply` n'est pas vrai ;
- la famille n'est pas Debian ;
- la connexion est locale ;
- l'hôte ou le compte est encore une valeur fictive, ou le compte est root ;
- `tailscale0` est absent ;
- hors simulation, `authorized_keys` ne contient pas une clé publique ;
- hors simulation, la session SSH en cours n'arrive pas sur l'adresse Tailscale.

L'adresse Tailscale n'est pas écrite dans la sortie Ansible (`no_log`). En cas de refus, le message ne la répète pas.

`hardening_skip_session_check=true` existe pour une session console déjà ouverte. C'est un contournement, pas le chemin normal : ufw peut alors fermer l'unique session distante.

Les hôtes sont traités un par un (`serial: 1`).

## Simulation

Depuis la racine du dépôt, avec Doppler :

```bash
doppler run -- ./scripts/harden.sh --check --diff
```

`--check` ne passe pas `hardening_apply`. Ansible montre les changements sans les écrire, dans la mesure où les modules le supportent. La validation `sshd -t` et le chargement auditd ne tournent qu'hors simulation, parce qu'ils dépendent de fichiers pas encore écrits.

La simulation exige quand même les variables réelles. Elle tente une connexion SSH. Elle ne remplace pas une lecture du diff.

Variables :

| Variable | Rôle |
| --- | --- |
| `HOMELAB_STATION_HOST` | Nom ou adresse de la station Linux, hors git |
| `HOMELAB_LAPTOP_HOST` | Nom ou adresse du portable, hors git |
| `HOMELAB_LAPTOP_USER` | Compte Unix du portable, minuscules, pas root |

L'inventaire commité lit ces variables. Les défauts `*.example.ts.net` et `remplacer_utilisateur_unix` font échouer le script.

## Appliquer

```bash
doppler run -- ./scripts/harden.sh
```

Le script rappelle les commandes de console, puis lance le playbook avec `-e hardening_apply=true`.

Ordre des tâches : pré-vol, sauvegarde unique, paquets, SSH (écriture, `sshd -t`, restauration si échec, reload), fail2ban, auditd, unattended-upgrades, ufw en dernier.

La sauvegarde d'origine est `/var/backups/voidlark-homelab/original`, mode `0700`. Elle n'est pas réécrite aux passages suivants. `/etc/ufw` n'est copié que s'il existe déjà avant nos changements.

`sshd` est rechargé, pas redémarré. La session en cours reste. Le reload n'a lieu que si `sshd -t` passe. Sinon le drop-in précédent est remis, ou le fichier neuf est retiré.

## Retour arrière

```bash
doppler run -- ./scripts/rollback.sh --check
doppler run -- ./scripts/rollback.sh
```

Le playbook de retour arrière :

1. retire le drop-in SSH, la jail, les règles auditd et les deux fichiers APT du rôle ;
2. restaure `/etc/ufw` si la sauvegarde existe, puis recharge ufw si `ENABLED=yes` dans cette sauvegarde, sinon désactive ufw ;
3. recharge ssh seulement si `sshd -t` passe encore ;
4. recharge fail2ban et `augenrules --load` si les services sont là.

Il ne désinstalle pas les paquets. Un `ufw` qui n'existait pas avant le rôle est désactivé, pas purgé.

### Devant la machine, si SSH est déjà perdu

```bash
sudo ufw disable
sudo rm -f /etc/ssh/sshd_config.d/00-voidlark-hardening.conf
sudo sshd -t && sudo systemctl reload ssh
sudo rm -f /etc/fail2ban/jail.d/voidlark-sshd.local
sudo systemctl reload fail2ban || true
sudo rm -f /etc/audit/rules.d/voidlark-homelab.rules
sudo augenrules --load || true
sudo rm -f /etc/apt/apt.conf.d/20auto-upgrades \
           /etc/apt/apt.conf.d/52voidlark-unattended-upgrades
```

Sur Mint l'unité s'appelle en général `ssh`, pas `sshd`. Si `systemctl reload ssh` échoue, essayer `sshd`.

## Mises à jour

`unattended-upgrades` ne prend que les poches de sécurité. Sur Mint, la poche Ubuntu `noble-security` est écrite explicitement, plus `${distro_id}:${distro_codename}-security`. Les mises à jour fonctionnelles Mint hors poche sécurité restent manuelles. Aucun redémarrage automatique : sur un portable ancien, un reboot seul peut demander quelqu'un devant l'écran. Les anciens noyaux ne sont pas retirés par le rôle.

Vérification manuelle, quand on est prêt à laisser apt contacter les miroirs :

```bash
sudo unattended-upgrade --dry-run --debug
```

## fail2ban et le tailnet

`ignoreip` contient `127.0.0.1/8`, `::1` et `100.64.0.0/10`. Ce dernier est le préfixe CGNAT documenté par Tailscale, pas l'adresse d'une machine. Le choix évite de bannir sa propre session. Il signifie aussi qu'un appareil déjà admis sur le tailnet n'est pas arrêté par fail2ban. La politique Tailscale est le contrôle qui empêche les autres nœuds d'ouvrir le port 22.

## Collection

```bash
ansible-galaxy collection install -r ansible/requirements.yml
```

Le module ufw vient de `community.general`. La CI l'installe avant `ansible-lint`.

## Hôtes en attente (`lex` et `nexus`) : avant de les durcir

`lex` et `nexus` figurent dans le groupe `linux_pending` de l'inventaire, sans adresse. Ils ne sont **pas** dans `linux_harden` : tant que leurs variables sont fictives, le préflight arrêterait tout le playbook (`any_errors_fatal`). Le rôle a été écrit et testé pour une distribution dérivée d'Ubuntu (Linux Mint). Avant de les déplacer dans `linux_harden` :

- **Famille Debian** : un hôte Debian (non Ubuntu) passe le préflight (`ansible_os_family == "Debian"`). `hardening_ubuntu_codename` ne sert que pour Linux Mint.
- **Mises à jour automatiques** : hors Mint, `52unattended.j2` n'autorise que `${distro_id}:${distro_codename}-security`. Vérifier avec `sudo unattended-upgrade --dry-run -d` que l'origine de sécurité attendue est bien sélectionnée (un dépôt spécifique du constructeur n'est pas couvert).
- **Stockage flash** : `auditd` et les journaux écrivent beaucoup ; prévoir un journal volatil ou un tampon en RAM pour limiter l'usure.
- **Compte SSH** : un compte dédié, jamais l'ancien compte par défaut. Renseigner `hardening_ssh_allow_users` et `HOMELAB_LEX_USER` / `HOMELAB_NEXUS_USER` ; le préflight refuse root et les valeurs fictives.
- **`scripts/lib.sh`** : `require_homelab_env` ne vérifie que la station et le portable. Ajouter `HOMELAB_LEX_*` et `HOMELAB_NEXUS_*` au même moment que le déplacement dans `linux_harden`.
- **Tailscale** : étiqueter `lex` en `tag:linux` et `nexus` en `tag:server` dans la console (pas de commande dans git).
- **Docker sur `nexus`** : lire [services-tailnet.md](services-tailnet.md) avant tout service.

