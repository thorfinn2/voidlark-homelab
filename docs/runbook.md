# Runbook

Opérateur : Void Lark, seul. Pas d'astreinte. Chaque fiche dit ce qu'on observe, ce qu'on vérifie, ce qu'on fait, et comment on revient en arrière.

Ne pas coller d'adresse Tailscale, de clé ou de jeton dans un ticket ou un commit produit pendant l'incident.

## 1. SSH ne répond plus après le durcissement

**Symptôme.** La session Ansible ou le client SSH se ferme, ou la suivante est refusée.

**Vérifier.** On est devant la machine, ou une session encore ouverte répond. `tailscale status` sur le client. Le compte utilisé est `vl-admin` sur la station Linux, pas root.

**Faire.** Si une session tient :

```bash
sudo sshd -t
sudo systemctl reload ssh
```

Si `sshd -t` échoue à cause du drop-in, le retirer (fiche console dans [durcissement.md](durcissement.md)). Si le réseau répond sur le LAN mais plus via Tailscale, désactiver ufw en local : `sudo ufw disable`. Puis seulement, `doppler run -- ./scripts/rollback.sh`.

**Retour.** Le rollback retire nos fichiers et désactive ufw s'il n'était pas actif à l'origine. Il ne remet pas un mot de passe SSH : la clé reste le seul accès, c'est voulu. Remettre un mot de passe serait une régression, pas un correctif.

**Ne pas faire.** Ouvrir `ufw allow 22` sur l'interface WAN.

## 2. fail2ban a banni une adresse

**Symptôme.** `fail2ban.log` contient un Ban. Le moniteur Datadog compte des échecs, ou un client légitime n'est plus admis.

**Vérifier.** `sudo fail2ban-client status sshd`. L'adresse bannie est-elle hors du préfixe CGNAT ? Une adresse du tailnet ne devrait pas l'être : `ignoreip` contient `100.64.0.0/10`.

**Faire.** Débannir une adresse précise, lue sur la machine, sans la committer :

```bash
sudo fail2ban-client set sshd unbanip ADRESSE
```

Si les échecs continuent depuis Internet, laisser le ban. Confirmer que ufw refuse toujours l'entrant hors `tailscale0` : `sudo ufw status verbose`.

**Retour.** Un débannissage est immédiat. La jail n'est pas désactivée pour un faux positif isolé.

## 3. Tailscale est coupé

**Symptôme.** Les machines ne se voient plus. La page de statut, si les signaux de vie passent par Internet, peut rester nominale : elle ne prouve pas le tailnet.

**Vérifier.** `tailscale status` sur chaque hôte. Heure système. Pas un `ufw` qui aurait été réinitialisé sans la règle `tailscale0`.

**Faire.** `sudo systemctl restart tailscaled`. Si ufw a perdu la règle : `sudo ufw allow in on tailscale0` puis `sudo ufw status`. Ne pas désactiver le déni entrant « pour tester » sans le noter et le remettre.

**Retour.** Pas de changement de politique Tailscale pendant la panne, sauf si la politique elle-même est la cause (fiche 4).

## 4. La politique ACL a trop ouvert, ou a tout fermé

**Symptôme.** Le test GitHub est rouge, ou après un apply plus personne ne joint le port 22, ou un test `deny` n'aurait pas dû passer.

**Vérifier.** Le diff du fichier. Les tests `tag:linux` vers `tag:linux` doivent rester en refus. `root` ne doit pas apparaître dans `ssh[].users`.

**Faire.** Si l'apply est déjà parti, restaurer l'export `acl-backup.hujson` pris avant (voir [tailscale.md](tailscale.md)), depuis la console ou :

```bash
doppler run -- bash -c 'curl -fsS -X POST \
  -H "Authorization: Bearer ${TS_API_KEY}" \
  -H "Content-Type: application/hujson" \
  --data-binary @"${HOME}/acl-backup.hujson" \
  "https://api.tailscale.com/api/v2/tailnet/${TS_TAILNET}/acl"'
```

**Retour.** L'export redevient la politique active. Corriger le fichier dans git ensuite, laisser la CI en `test`, puis seulement re-appliquer.

## 5. Alerte « Tentatives SSH en force brute »

**Symptôme.** Datadog : plus de 10 échecs `service:auth` en 5 minutes.

**Vérifier.** Sur l'hôte : `sudo tail -n 50 /var/log/auth.log` et `sudo fail2ban-client status sshd`. Distinguer une mauvaise clé à soi (quelques lignes, une source) d'un balayage (beaucoup d'utilisateurs, `Invalid user`).

**Faire.** Balayage : confirmer ufw et la politique, laisser fail2ban. Mauvaise clé à soi : retirer le client fautif, ne pas élargir `ignoreip` à Internet. Si l'alerte est un seuil trop bas pour un essai Ansible raté, ajuster le seuil dans le JSON et ré-appliquer Terraform. Ne pas désactiver le moniteur dans la console sans committer le changement.

**Retour.** `terraform apply` du JSON précédent. L'historique Datadog reste.

## 6. La page de statut est fausse ou vide

**Symptôme.** Tout est « en attente » ou « non sondé », ou un service public est « incident ».

**Vérifier.** Le dyno Eco a pu s'endormir : les signaux en mémoire sont perdus. `GET /healthz` répond `ok` si le processus vit. `HOMELAB_SERVICES` est du JSON. Le signal de vie utilise le nom exact et `ok` booléen.

**Faire.** Renvoyer un signal de vie depuis l'hôte. Si `/healthz` ne répond pas, regarder les logs Heroku et Sentry, sans recopier le DSN. Une sonde `http` rouge se diagnostique sur l'URL publique, pas sur le tailnet.

**Retour.** Retirer la variable `HOMELAB_SERVICES` remet la page sur les trois rôles non sondés. Ce n'est pas un état de santé des machines.

## 7. Rotation des secrets

| Secret | Où il vit | Geste |
| --- | --- | --- |
| `TS_API_KEY` | Doppler, secret GitHub | Nouvelle clé dans la console, Doppler, secret GitHub, révoquer l'ancienne. Les clés API expirent en 90 jours |
| `TS_TAILNET` | Doppler, secret GitHub | Ce n'est pas un secret fort, mais on ne le commit pas |
| `DD_API_KEY`, `DD_APP_KEY` | Doppler, drop-in systemd | Régénérer, relancer `render-datadog-dropin.sh`, redémarrer l'agent, révoquer |
| `HEARTBEAT_TOKEN` | Doppler, config Heroku | Nouveau jeton, mettre à jour l'hôte qui pousse le signal |
| `SENTRY_DSN` | Doppler, config Heroku | Tourner le projet Sentry ou la clé, redémarrer le dyno |
| Clé SSH | `authorized_keys` | Ajouter la nouvelle, tester une seconde session, retirer l'ancienne |

Aucun de ces gestes ne passe par un commit. Après une fuite dans git, considérer le secret comme public : le révoquer, puis nettoyer l'historique est une décision à part, le scan CI ne réécrit pas le passé.

## 8. auditd ne charge pas les règles

**Symptôme.** Le playbook échoue sur `augenrules --load`, ou `auditctl -s` montre `enabled 0`.

**Vérifier.** Le noyau a peut-être `audit=0`. `sudo auditctl -s`.

**Faire.** Ne pas ajouter `-e 2`. Documenter `audit=1` pour le prochain démarrage si le noyau a l'audit éteint. Le rôle a déjà écrit le fichier de règles : au prochain boot avec l'audit actif, `augenrules` les prendra si le service démarre.

**Retour.** `sudo rm -f /etc/audit/rules.d/voidlark-homelab.rules && sudo augenrules --load`.

