# Datadog

Site : `us5.datadoghq.com`. L'agent est prévu pour les deux Linux. Le moniteur de force brute SSH est décrit en JSON et relu par Terraform. Rien n'est créé tant que personne ne lance `terraform apply` ou l'appel d'API.

La clé n'est pas dans `datadog/datadog.yaml`. L'agent la lit dans `DD_API_KEY`. `DD_SITE` vaut `us5.datadoghq.com`.

## Installer l'agent

Le dépôt APT signé est le chemin retenu. Le script d'installation officiel en `curl | bash` existe ; il n'est pas le chemin décrit ici.

```bash
sudo apt-get install -y apt-transport-https curl gnupg
sudo install -d -m 0755 /usr/share/keyrings
curl -fsSL https://keys.datadoghq.com/DATADOG_APT_KEY_CURRENT.public \
  | sudo gpg --dearmor -o /usr/share/keyrings/datadog-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/datadog-archive-keyring.gpg] https://apt.datadoghq.com/ stable 7" \
  | sudo tee /etc/apt/sources.list.d/datadog.list
sudo apt-get update
sudo apt-get install -y datadog-agent
```

Copier ensuite, en root :

| Source dans le dépôt | Destination sur l'hôte |
| --- | --- |
| `datadog/datadog.yaml` | `/etc/datadog-agent/datadog.yaml` |
| `datadog/conf.d/network.d/conf.yaml` | `/etc/datadog-agent/conf.d/network.d/conf.yaml` |
| `datadog/conf.d/homelab_logs.d/conf.yaml` | `/etc/datadog-agent/conf.d/homelab_logs.d/conf.yaml` |

`datadog/conf.d/tcp_check.d/conf.yaml.example` n'est pas copié tel quel. Il interroge le port 22 des hôtes dont les noms sont dans `HOMELAB_STATION_HOST` et `HOMELAB_LAPTOP_HOST`, via la syntaxe `%%env_…%%` de l'agent. On ne le renomme en `conf.yaml` que lorsque ces variables existent dans l'environnement de l'agent. Le check `network` (compteurs d'interfaces, files de connexion) ne dépend d'aucun hôte et peut être posé tout de suite.

L'APM et la collecte des processus sont désactivés. Les hôtes n'ont pas à envoyer des lignes de commande, qui peuvent contenir des secrets.

## Clé via Doppler

```bash
doppler run -- ./scripts/render-datadog-dropin.sh
```

Le script lit `DD_API_KEY`, refuse une valeur vide, trop courte ou fictive, refuse d'écrire dans le dépôt, et pose un fichier mode `0600` sous `~/.config/voidlark/` par défaut. On le copie ensuite :

```bash
sudo install -d -m 0755 /etc/systemd/system/datadog-agent.service.d
sudo install -m 0600 \
  "${HOME}/.config/voidlark/datadog-agent.drop-in.conf" \
  /etc/systemd/system/datadog-agent.service.d/10-doppler.conf
sudo systemctl daemon-reload
sudo systemctl restart datadog-agent
sudo systemctl status datadog-agent --no-pager
```

`systemctl show` affiche la clé à root. C'est le compromis d'un drop-in. Ne pas `cat` ce fichier dans un ticket.

`DD_HOSTNAME` peut forcer un nom de rôle (`station`, `laptop`) si le nom local de la machine ne doit pas apparaître dans Datadog. Ce n'est pas un secret, mais ce n'est pas non plus à committer s'il identifie le tailnet.

Les journaux attendus :

- `/var/log/auth.log`, service `auth`, source `auth`. Le rôle installe `rsyslog` pour que ce fichier existe.
- `/var/log/fail2ban.log`, service `fail2ban`.

Vérifier, sans afficher la clé : `sudo datadog-agent status`.

## Moniteur de force brute

Source unique : `datadog/monitors/ssh-bruteforce.json`. Terraform le charge et crée `datadog_monitor.ssh_bruteforce`.

La requête compte, sur 5 minutes, les lignes `service:auth` qui contiennent `Failed password`, `Invalid user`, `authentication failure` ou `Failed publickey`. Le seuil critique est 10. Pas de notification « absence de données » : un homelab éteint ne doit pas déclencher d'alerte. La cible `@placeholder-homelab` est à remplacer par un handle réel avant l'apply, dans le JSON.

```bash
cd datadog/terraform
doppler run -- terraform init
doppler run -- terraform plan
doppler run -- terraform apply
```

Le provider pointe sur `https://api.us5.datadoghq.com/`. Il lit `DD_API_KEY` et `DD_APP_KEY`. Il n'y a pas de backend distant : l'état local `terraform.tfstate` est ignoré par git et contient l'identifiant du moniteur. Le garder hors du dépôt.

La CI fait `terraform fmt -check`, `init -backend=false` et `validate`. Elle ne fait pas `apply`.

L'équivalent HTTP, si Terraform n'est pas utilisé :

```bash
doppler run -- bash -c 'curl -fsS -X POST \
  "https://api.us5.datadoghq.com/api/v1/monitor" \
  -H "DD-API-KEY: ${DD_API_KEY}" \
  -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  -H "Content-Type: application/json" \
  --data-binary @datadog/monitors/ssh-bruteforce.json'
```

Ne pas lancer les deux : on obtiendrait deux moniteurs. Terraform est le chemin à retenir.

## Ce que l'alerte ne prouve pas

Dix échecs en cinq minutes peuvent être un script, un client qui présente la mauvaise clé, ou fail2ban déjà en train de banner. Le runbook dit quoi regarder. L'alerte ne bloque pas la connexion : ufw et la politique Tailscale le font, ou ne le font pas.

