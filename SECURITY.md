# Politique de sécurité

Projet : laboratoire personnel d'administration système (pseudonyme Void Lark) : politique Tailscale, durcissement Ansible, page de statut. **Ce n'est pas une architecture de production à copier telle quelle.**

## Signaler une vulnérabilité

1. Avis de sécurité privé GitHub : onglet « Security » → « Report a vulnerability » (à activer dans les réglages du dépôt par le propriétaire ; GitHub ne propose ce formulaire que pour un dépôt public).
2. À défaut, ou tant que le dépôt est privé : <https://voidlark.me/.well-known/security.txt> (contact par le profil GitHub, sans donnée sensible).

Aucune adresse électronique n'est publiée. N'envoyez pas de donnée personnelle, de nom d'hôte réel ni de clé, et ne publiez pas de preuve de concept fonctionnelle dans une issue publique.

Les réponses se font au mieux, sans délai garanti.

## Périmètre

- Dans le périmètre : la politique Tailscale (`policy/`), les scripts (`scripts/`), le rôle Ansible (`ansible/`), la page de statut (`status-page/`), les workflows GitHub Actions.
- Hors périmètre : Tailscale, GitHub, Doppler, Datadog, Heroku, Sentry et les systèmes d'exploitation (signaler aux éditeurs), les tests intrusifs, l'ingénierie sociale, le déni de service.

## Ce que le dépôt ne contient jamais

Clés d'API, adresses `100.x`, noms MagicDNS réels, identifiant réel du tailnet. `scripts/scan_secrets.py` le vérifie à chaque intégration. Si vous en trouvez un, c'est un signalement valide.

## Versions prises en charge

La branche `main`.

---
English summary: report vulnerabilities through GitHub private advisories or security.txt. No email is published. This is a personal lab, not a production reference architecture. Please do not include real hostnames or keys in reports.
