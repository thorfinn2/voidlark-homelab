# Post-mortem

Modèle à copier. Ne pas remplir cet exemplaire dans git avec un incident réel qui contiendrait des adresses, des clés ou un nom d'état civil. L'auteur affiché reste Void Lark.

Un post-mortem ici cherche ce que le système a permis, pas qui a « fait une erreur ». Une seule personne opère le homelab : la phrase utile est « le garde-fou n'a pas tenu », pas « l'opérateur a mal cliqué ».

---

## En-tête

| Champ | Valeur |
| --- | --- |
| Identifiant | PM-AAAA-MM-JJ-mot-court |
| Date de l'incident (UTC) | |
| Date du post-mortem | |
| Auteur | Void Lark |
| Statut | brouillon / relu |
| Gravité | faible / moyenne / haute |

## Résumé

Trois ou quatre phrases. Ce qui s'est passé, qui a été touché (machines du homelab, pas des tiers), pendant combien de temps. Pas de journal brut.

## Impact

- Machines concernées, par rôle (`station`, `laptop`, poste Windows), pas par adresse.
- Ce qui n'a plus fonctionné (SSH, signaux de vie, alertes).
- Ce qui a continué de fonctionner.
- Données lues ou modifiées, s'il y en a. Dire « aucune » si c'est le cas.

## Détection

- Comment on l'a su : moniteur Datadog, échec de connexion, page de statut, hasard.
- L'alerte a-t-elle existé ? Était-elle au bon seuil ? Est-elle arrivée quelque part, ou seulement dans la console ?
- Temps entre le début et la détection. Mettre « inconnu » plutôt qu'inventer.

## Chronologie (UTC)

| Heure | Fait |
| --- | --- |
| | |
| | |

Les commandes destructrices ou les secrets ne sont pas recopiés. On nomme le geste (« rollback ufw », « révocation de la clé d'API »).

## Causes

### Ce qui a déclenché

Le changement ou l'événement immédiat.

### Ce qui a laissé faire

Le contrôle absent ou contourné : test ACL trop étroit, simulation Ansible non lancée, secret dans un fichier, session SSH hors Tailscale, seuil d'alerte, dyno Eco endormi pris pour une panne d'hôte.

### Ce qui a limité

Ce qui a empêché l'incident d'être pire : déni par défaut, `sshd -t`, sauvegarde `/var/backups/voidlark-homelab/original`, clé révocable, page qui n'affiche pas d'adresse.

## Ce qui a bien marché

À remplir même si la liste est courte. Un retour arrière utilisé une fois et qui a marché compte.

## Actions

| Action | Fichier ou système | État |
| --- | --- | --- |
| | | à faire / fait |

Une action sans propriétaire est acceptable ici : le propriétaire est Void Lark. Une action sans critère de fin ne l'est pas. « Améliorer la sécurité » n'est pas une action. « Ajouter un test qui refuse `tcp/443` vers `tag:linux` » en est une.

## Leçons

Ce qu'on change dans la façon de travailler, pas seulement dans le fichier. Par exemple : ne plus appliquer l'ACL le même jour que le durcissement sshd, pour savoir lequel des deux a fermé la porte.

## Données qui ne doivent pas figurer

- Adresses Tailscale, noms MagicDNS réels, contenu de `authorized_keys`.
- `TS_API_KEY`, `DD_API_KEY`, `DD_APP_KEY`, `HEARTBEAT_TOKEN`, `SENTRY_DSN`, jeton Doppler.
- Nom d'état civil, copie d'`auth.log`, sortie de `tailscale status`.
- Un export de politique récupéré depuis l'API : il peut contenir des adresses. Le citer par son emplacement hors git, pas par son contenu.

