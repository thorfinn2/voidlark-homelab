# Services du tailnet : Docker, Serve et pare-feu

Cette page fixe la règle pour les services prévus (Gitea, Uptime Kuma, ntfy, AdGuard Home, Arcane, et une API interne éventuelle) : **ils ne sont joignables que depuis le tailnet**. Aucun de ces services n'est encore déployé par ce dépôt.

## Le piège : Docker contourne ufw

`ufw` refuse tout en entrée sauf `tailscale0` (`ansible/roles/hardening/tasks/ufw.yml`). Mais Docker écrit ses propres règles iptables pour les ports publiés (`ports:`). Ces règles passent avant celles d'ufw : un `ports: "3000:3000"` reste joignable depuis le réseau local, voire depuis Internet si la machine est exposée, malgré le pare-feu.

Les fichiers d'exemple officiels de ces projets publient presque tous sur `0.0.0.0`. Il faut les corriger avant de les utiliser.

## Règle

1. Aucun `ports:` sans préfixe `127.0.0.1:` (ou `[::1]:`). La CI le vérifie (`scripts/check_compose_ports.py`) sur tout fichier `compose*.yaml` du dépôt.
2. Pas de `network_mode: host`, qui contourne aussi le pare-feu.
3. Exposer au tailnet avec `tailscale serve` (jamais `tailscale funnel`). Funnel est interdit par `scripts/validate_policy.py`.
4. L'ACL ne donne accès qu'aux ports listés (`tag:server` : 22 et 443). Un service par port : voir plus bas.

## Motif recommandé

Exemple pour Uptime Kuma, à adapter pour les autres :

```yaml
services:
  uptime-kuma:
    image: louislam/uptime-kuma:1   # épingler une version précise
    restart: unless-stopped
    ports:
      - "127.0.0.1:3001:3001"
    volumes:
      - kuma-data:/app/data

volumes:
  kuma-data:
```

Puis, sur l'hôte tagué `tag:server` :

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:3001
tailscale serve status     # doit afficher "(tailnet only)", jamais "(Funnel on)"
```

Un nœud ne sert qu'un service par port HTTPS. Pour plusieurs services sur un même hôte, mettre un reverse proxy local (lié à `127.0.0.1`) qui route par chemin ou par nom, ou consulter la documentation courante de Tailscale sur les services nommés. Si un autre port que 443 est utilisé, ajouter ce port à la règle `grants` correspondante et à ses `tests`, sans jamais passer par `*`.

## Règle DOCKER-USER (défense en profondeur)

La chaîne `DOCKER-USER` est évaluée avant les règles de Docker. Elle permet de refuser les **nouvelles** connexions entrantes par l'interface physique vers les conteneurs, même si quelqu'un publie un port par erreur. Les conteneurs gardent leur accès sortant (les réponses sont `ESTABLISHED`).

```bash
# Remplacer eth0 par l'interface LAN/Wi-Fi réelle (ip -br link). Ne pas viser tailscale0 ni lo.
sudo iptables -I DOCKER-USER -i eth0 -m conntrack --ctstate NEW -j DROP
sudo iptables -S DOCKER-USER
```

À savoir avant de l'adopter :

- À tester d'abord depuis une autre machine du réseau local : `nmap -Pn -p- <adresse de l'hôte>` ne doit montrer que les ports SSH/ufw autorisés.
- La règle ne survit pas au redémarrage sans `netfilter-persistent` (ou équivalent). Elle n'est pas posée par le playbook : à relire et à décider par le propriétaire.
- Selon la distribution, `iptables` est la couche de compatibilité `nftables` ; vérifier avec `iptables --version`.
- Ne pas désactiver l'option `iptables` de Docker : les conteneurs perdraient leur réseau.
- Cela ne remplace pas la règle 1 : un port publié sur `127.0.0.1` n'est de toute façon pas joignable depuis le réseau.

## Points d'attention par service

| Service | Port interne usuel (à vérifier dans l'image) | Précautions |
| --- | --- | --- |
| Uptime Kuma | 3001 | Créer le compte administrateur **avant** toute exposition au tailnet (le premier venu devient administrateur). |
| Gitea | 3000 (HTTP), 22 (SSH intégré) | `DISABLE_REGISTRATION=true`, `HTTP_ADDR=127.0.0.1` si possible, SSH intégré désactivé ou publié sur `127.0.0.1:2222`. |
| ntfy | 80 | `auth-default-access: deny-all`, `behind-proxy: true` derrière Serve, pas de sujets anonymes. |
| AdGuard Home | 3000 (installation initiale), 80, 53 tcp/udp | Terminer l'installation initiale avant toute exposition. Le DNS (53) ne sert que le tailnet : ne pas l'ouvrir sur le LAN sauf besoin explicite, et le déclarer avec `# publie-ok: raison` dans le compose. |
| Arcane | 3552 | Accès au `docker.sock` = administration complète de l'hôte. Authentification forte, jamais d'accès depuis `tag:linux`. |
| API interne | selon l'application | Écoute sur `127.0.0.1` ou sur le port Serve. Si l'application est derrière `tailscale serve`, vérifier quel en-tête transmet l'adresse du client avant d'activer toute confiance de proxy. |

## Exceptions

Un port volontairement publié (par exemple le DNS) se déclare sur la ligne concernée avec `# publie-ok: raison`. L'exception doit être relue en pull request.

## Contrôles

- Local : `python3 scripts/check_compose_ports.py .`
- Depuis une autre machine du LAN, après chaque déploiement : `nmap -Pn -p- <adresse de l'hôte>`.
- Sur l'hôte : `tailscale serve status` et `sudo ss -tlnp` (rien en `0.0.0.0` sauf SSH si voulu).
