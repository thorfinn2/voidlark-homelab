# Architecture

Homelab d'une seule personne, Void Lark. Cinq hôtes sur un tailnet Tailscale : le poste d'administration Windows, la station Linux, le portable Linux, plus `lex` et `nexus` (déclarés dans l'inventaire, pas encore durcis). La supervision sort vers Datadog US5. La page de statut est hors du tailnet, sur un dyno Heroku Eco, et n'est pas déployée par ce dépôt.

## Schéma

```mermaid
flowchart TB
  subgraph humain [Operateur]
    win["Poste Windows<br/>group:admin, sans tag"]
  end

  subgraph tailnet [Tailnet]
    station["Station Linux<br/>tag:linux<br/>compte vl-admin"]
    laptop["Portable Linux<br/>tag:linux"]
    lex["lex<br/>tag:linux<br/>en attente"]
    nexus["nexus<br/>tag:server<br/>en attente"]
  end

  doppler["Doppler"]
  gh["GitHub Actions<br/>test ACL"]
  dd["Datadog US5"]
  heroku["Heroku Eco<br/>page de statut"]
  sentry["Sentry"]

  win -->|"SSH check, tcp/22"| station
  win -->|"SSH check, tcp/22"| laptop
  win -.->|"SSH, tcp/22"| lex
  win -.->|"tcp/22, tcp/443"| nexus
  station -->|"journaux et metriques, sortant"| dd
  laptop -->|"journaux et metriques, sortant"| dd
  lex -.->|"journaux et metriques, sortant"| dd
  nexus -.->|"journaux et metriques, sortant"| dd
  station -.->|"signal de vie HTTPS"| heroku
  laptop -.->|"signal de vie HTTPS"| heroku
  lex -.->|"signal de vie HTTPS"| heroku
  nexus -.->|"signal de vie HTTPS"| heroku
  heroku -->|"erreurs, si DSN"| sentry
  doppler -.->|"DD_API_KEY"| station
  doppler -.->|"DD_API_KEY"| laptop
  doppler -.->|"SENTRY_DSN, HEARTBEAT_TOKEN"| heroku
  doppler -.->|"TS_API_KEY vers secret GitHub"| gh
  gh -->|"action test, si secret present"| tailnet
```

Les flèches pleines sont le chemin d'administration prévu. Les flèches pointillées sont optionnelles ou futures. Heroku ne rejoint pas le tailnet : il ne peut pas ouvrir le port 22 des machines.

## Flux

| Flux | De | Vers | Donnée | Secret |
| --- | --- | --- | --- | --- |
| Administration | Poste Windows | `tag:linux:22` | session SSH | clé SSH, hors git |
| Politique | GitHub Actions | API Tailscale | `policy.hujson` | `TS_API_KEY`, `TS_TAILNET` |
| Journaux | agent sur l'hôte | `us5.datadoghq.com` | `auth.log`, `fail2ban.log`, interfaces | `DD_API_KEY` |
| Signal de vie | hôte Linux | page de statut | nom de rôle, booléen | `HEARTBEAT_TOKEN` |
| Erreurs applicatives | dyno | Sentry | pile d'appel, sans en-tête Authorization | `SENTRY_DSN` |

Doppler n'est pas une dépendance d'exécution. Il remplit l'environnement avant le processus. Si Doppler est arrêté, les variables déjà posées sur la machine ou sur Heroku restent en place.

## Identités Tailscale

Un appareil tagué n'est plus l'utilisateur qui s'y est connecté. Conséquence directe : le poste Windows, qui doit garder le mode SSH `check`, ne reçoit pas de tag. `tag:admin` est réservé à un poste d'administration dédié, s'il existe un jour. Dans ce cas Tailscale impose l'action SSH `accept`, et le réseau accordé à ce tag reste `tcp/22`.

| Tag | Qui peut le poser | Trafic entrant |
| --- | --- | --- |
| `tag:linux` | `group:admin` | `tcp/22` et ICMP depuis `group:admin` |
| `tag:server` | `group:admin` | `tcp/22`, `tcp/443` et ICMP depuis `group:admin` |
| `tag:admin` | `group:admin` | aucun |

`tag:linux` ne parle pas à `tag:linux`. Un hôte Linux compromis n'ouvre donc pas SSH sur un autre hôte `tag:linux` par la politique. `lex` est prévu en `tag:linux`, `nexus` en `tag:server`, une fois durcis.

## Ce qui est hors du tailnet

- Le dyno Heroku. Il affiche des services déclarés, des sondes vers des URL publiques, ou des signaux de vie poussés par les hôtes.
- Datadog et Sentry. Les agents et le dyno ouvrent des connexions sortantes.
- Le poste Windows. Il initie SSH. Aucune règle ne lui donne de port entrant.

## Limites matérielles

L'une des stations Linux tourne sous une distribution dérivée d'Ubuntu LTS. L'agent Datadog y est volontairement léger : pas d'APM, pas de collecte des processus. Le playbook n'active pas le redémarrage automatique des mises à jour.
