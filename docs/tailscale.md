# Politique Tailscale

Fichier : `policy/tailscale/policy.hujson`.

C'est le document entier du tailnet. L'appliquer remplace toutes les règles déjà présentes, y compris celles ajoutées seulement dans la console. Exporter la politique actuelle avant le premier apply, et garder cet export hors du dépôt.

## Avant d'appliquer

1. Remplacer `voidlark@example.com` par l'identifiant réel du tailnet (courriel, `utilisateur@github` ou `utilisateur@passkey`). Ne pas committer cet identifiant si le dépôt est public : le remplacer dans une copie de travail non poussée, ou accepter qu'un dépôt privé le contienne.
2. Tagger les hôtes dans la console, sans coller leurs adresses dans git.
   - Les hôtes Linux, y compris `lex` : `tag:linux`.
   - `nexus` (hôte des services) : `tag:server`.
   - Le poste Windows : ne pas le taguer.
3. Créer une clé d'API Tailscale dans la console, ou un client OAuth. La déposer dans Doppler sous `TS_API_KEY`. Le nom du tailnet (réglage général de la console) va dans `TS_TAILNET`.
4. Recopier ces deux valeurs dans les secrets GitHub du dépôt, sous les mêmes noms. Ne pas les mettre dans le workflow.

Les tests du fichier parlent de `group:admin` et des tags, pas d'une adresse. Ils restent valides après le remplacement de l'identifiant, tant que le membre reste dans `group:admin`.

## Validation

À chaque push et pull request, le job `test` de `.github/workflows/tailscale-acl.yml` vérifie le HuJSON et les invariants locaux (`scripts/validate_policy.py`). **Ce job n'a accès à aucun secret.**

Le job `remote-test` ne tourne jamais sur une pull request : un workflow modifié dans une branche du dépôt pourrait sinon lire `TS_API_KEY`, qui peut réécrire toute la politique. Il part après fusion dans `main`, ou à la demande depuis `main`, dans l'environnement GitHub `tailnet-test` :

1. si `TS_API_KEY` est absent, il s'arrête là et reste vert ;
2. si `TS_API_KEY` est présent mais `TS_TAILNET` est vide, il échoue ;
3. sinon il appelle `tailscale/gitops-acl-action` (v1.5.2, épinglée par SHA) avec `action: test`.

`test` envoie le fichier à l'API pour le compiler et jouer `tests` / `sshTests`. Il ne modifie pas le tailnet. L'action `apply` rejoue de toute façon ces tests côté Tailscale avant de remplacer la politique.

Réglages GitHub à faire par le propriétaire (non faits par la pull request) :

- Environnement `tailnet-prod` : relecteur obligatoire, branches autorisées limitées à `main`, et y déplacer `TS_API_KEY` et `TS_TAILNET` (secrets d'environnement plutôt que secrets de dépôt).
- Environnement `tailnet-test` : branches limitées à `main`. À terme, une clé distincte en lecture seule (client OAuth avec une portée de lecture de la politique, à vérifier dans la console) évite d'exposer la clé d'écriture à ce job.
- Protection de `main` (pull request obligatoire) et revue obligatoire de `.github/workflows/**` et `policy/**`.

La même validation locale tourne dans le job CI « Politique et secrets », donc une politique illisible est rouge même sans secret.

## Appliquer

Deux chemins. Les deux remplacent la politique complète.

### Console

Access controls, coller le fichier après avoir remplacé l'identifiant, lire le diff, enregistrer. La console joue les mêmes tests.

### Workflow manuel

Actions, workflow « Tailscale ACL (apply) », champ `confirm` exactement égal à `apply`.

Le workflow refuse de partir sans `TS_API_KEY` et `TS_TAILNET`. Il utilise `action: apply`. Il ne tourne pas sur les pull requests, ne s'exécute que depuis `main` (`if: github.ref == 'refs/heads/main'`) et passe par l'environnement `tailnet-prod`, où un relecteur doit approuver.

Exporter d'abord la politique courante, par la console ou :

```bash
doppler run -- bash -c 'umask 077; curl -fsS -H "Authorization: Bearer ${TS_API_KEY}" \
  "https://api.tailscale.com/api/v2/tailnet/${TS_TAILNET}/acl" \
  -o "${HOME}/acl-backup.hujson"'
```

Le fichier obtenu peut contenir des adresses. Il reste dans le répertoire personnel, mode `0600`, jamais dans git.

## Ce que la politique autorise

| Source | Destination | Réseau | SSH |
| --- | --- | --- | --- |
| `group:admin` | `tag:linux` | `tcp/22`, ICMP | `check`, utilisateur `vl-admin`, 12 h |
| `group:admin` | `tag:server` | `tcp/22`, `tcp/443`, ICMP | idem |
| `tag:admin` | `tag:linux`, `tag:server` | `tcp/22` | `accept`, utilisateur `vl-admin` |
| `group:admin` | `autogroup:self` | tout | inchangé, appareils personnels seulement |

Le compte Unix du portable n'est pas dans `users` tant qu'il n'est pas connu. Tant qu'il n'y est pas, Tailscale SSH vers ce portable en tant que cet autre compte est refusé. L'ajouter dans `users` en même temps que `HOMELAB_LAPTOP_USER`, sans ajouter `root`.

`autogroup:self` ne couvre pas les machines taguées. Le joker `ip: *` de cette seule règle ne donne pas accès aux hôtes `tag:linux`.

## Absent exprès

Funnel, exit node, approbation automatique de routes, `autogroup:internet`, RDP `3389`, SSH entre machines Linux, SSH vers `tag:admin`.

Le port UDP 41641 du WAN n'est pas ouvert par cette politique : l'ACL ne décrit que le trafic à l'intérieur du tailnet. Le pare-feu hôte, lui, refuse l'entrant hors `tailscale0`. Les liens directs qui ont besoin d'un paquet entrant non sollicité passent par DERP. C'est le compromis retenu.

## Propriétaire du tag `tag:admin`

`tag:admin` (SSH en `accept`, sans re-authentification) n'est attribuable que par `autogroup:owner`. `scripts/validate_policy.py` refuse tout autre propriétaire. **Avant d'appliquer**, vérifier dans la console que le compte utilisé est bien le propriétaire du tailnet (rôle « Owner » dans Users) ; sinon il ne pourra plus étiqueter de nœud `tag:admin`, et l'application doit attendre ou être retirée de cette modification. `tag:server` et `tag:linux` restent attribuables par `group:admin` et par les administrateurs.

