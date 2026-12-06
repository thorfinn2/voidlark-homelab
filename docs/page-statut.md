# Page de statut

Application Flask dans `status-page/`. Elle est faite pour un dyno Heroku Eco (`app.json`, `Procfile`, `runtime.txt`). Ce dépôt ne la déploie pas et la CI ne parle pas à Heroku.

## Comportement

| Chemin | Rôle |
| --- | --- |
| `GET /` | Page HTML, actualisée toutes les 60 secondes |
| `GET /healthz` | Santé du processus, pour un contrôle externe |
| `GET /api/status` | Le même état en JSON |
| `POST /api/heartbeat` | Signal de vie, Bearer `HEARTBEAT_TOKEN` |

Sans `HOMELAB_SERVICES`, la page liste trois rôles en état « non sondé » : le poste Windows, la station Linux, le portable. Aucune adresse n'est affichée. Heroku n'est pas sur le tailnet, donc une sonde TCP vers le port 22 du tailnet échouerait même si l'adresse était connue. Le chemin prévu pour les hôtes internes est le signal de vie, poussé par la machine vers le dyno en HTTPS sortant.

Exemple de configuration, toujours via l'environnement :

```json
[
  {"name": "station", "kind": "heartbeat"},
  {"name": "laptop", "kind": "heartbeat"},
  {"name": "poste-windows", "kind": "none", "note": "client d'administration"}
]
```

`kind` vaut `none`, `heartbeat`, `tcp` ou `http`. `tcp` et `http` ne sont acceptés que vers une adresse publique. Les adresses de bouclage, le lien local, le CGNAT, les réseaux privés et les noms `localhost` / metadata sont refusés. Les redirections HTTP sont refusées. Ce n'est pas une protection contre un opérateur qui contrôle déjà les variables du dyno : c'est pour ne pas sonder le service de metadata par une configuration trop large.

Le signal de vie :

```bash
curl -fsS -X POST "${STATUS_URL}/api/heartbeat" \
  -H "Authorization: Bearer ${HEARTBEAT_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"name":"station","ok":true,"detail":"sshd"}'
```

Le jeton n'est accepté que dans l'en-tête, pas dans l'URL. `ok` doit être un booléen JSON. Le nom doit être un service de kind `heartbeat`. Le corps est limité à 2048 octets. L'état est en mémoire du processus : un redémarrage de dyno, ou un second dyno, oublie les signaux. C'est assumé pour un Eco à un processus (`--workers 1`).

Sans `HEARTBEAT_TOKEN`, la route répond 503. Un jeton faux répond 401. Le jeton n'est pas journalisé. Le `before_send` Sentry masque `Authorization`.

## Sentry

`SENTRY_DSN` vide : aucun envoi. Une valeur qui ne ressemble pas à une URL `https` avec `@` est ignorée. `send_default_pii` est faux, les variables locales ne sont pas jointes, les traces sont à zéro.

## Lancer en local

```bash
cd status-page
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python app.py
```

L'écoute locale est `127.0.0.1` et le port `PORT` ou 8000. Heroku, lui, lance Gunicorn sur `0.0.0.0:$PORT` via le `Procfile`.

Avec Doppler :

```bash
doppler run -- python app.py
```

## Heroku, quand on décidera de déployer

`app.json` demande un web dyno de taille `eco`, le stack `heroku-24` et le buildpack Python. Les variables y sont décrites sans valeur secrète. `STATUS_TITLE` a une valeur par défaut. `HEARTBEAT_TOKEN` et `SENTRY_DSN` n'en ont pas : les synchroniser depuis Doppler vers les config vars Heroku, plutôt que les coller dans un shell historisé.

Il n'y a pas de bouton « Deploy to Heroku » et pas d'addon Sentry Heroku. Créer l'application et pousser le code sont des gestes manuels, hors CI.

Gunicorn tourne avec un seul worker. Le dyno Eco s'endort : le premier chargement peut être lent, et les signaux de vie en mémoire partent avec le sommeil du dyno. La page redevient « en attente » jusqu'au prochain signal. C'est visible, et c'est préférable à un état « nominal » fantôme.

