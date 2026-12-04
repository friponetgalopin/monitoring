# COLLABORATION

Journal de tout ce qui est fait sur le projet, en particulier les décisions techniques. Il sert à ne jamais se
poser deux fois la même question : le lire avant de commencer une session, ajouter une entrée à la fin.
La plus récente en haut. Une décision qui s'écarte d'un défaut de STACK.md (§5) est obligatoirement notée ici.

Format d'une entrée :

```
## AAAA-MM-JJ — sujet (qui)

- Fait : ce qui a changé, du point de vue de l'utilisateur puis des données (tables, routes, tâches).
- Décision : ce qui a été choisi — pourquoi — ce qui a été écarté.
- Question ouverte : ce qui reste à trancher, et par qui.
- À suivre : → TODO.md
```

<!-- entrées -->

## 2026-12-04 — Mise en ligne et incident Caddy (Eliott, avec Claude)

- Fait : en ligne sur https://admin.ebgn.fr (ports 8030/8031, timers `mesure` et `trafic`).
- Incident : tous les sites coupés environ 2 minutes (16:12 → 16:14). `caddy validate`, lancé en root par
  stack-deploy, avait créé le journal de monitoring au nom de root ; le workflow vps a ensuite redémarré Caddy,
  qui n'a pas pu ouvrir ce fichier et s'est arrêté. Corrigé dans le boilerplate v1.4.3 : les journaux sont rendus
  à caddy juste après la validation, et stack-deploy relance un Caddy arrêté (reload-or-restart).

## 2026-12-04 — Première version (Eliott, avec Claude)

- Fait : trois écrans derrière un code d'accès — accueil (vues, visiteurs et état de chaque site sur 30 jours,
  CPU/mémoire/disque de la machine), une page par site (pages, référents, appareils), une page machine (24 h).
  Deux tâches planifiées : `mesure` chaque minute (machine, projets, disponibilité, alertes ntfy) et `trafic`
  toutes les 5 minutes (journaux Caddy). Tables : `attempt`, `view`, `log_position`, `machine_sample`,
  `project_sample`.
- Flux du trafic : `/var/log/caddy/<site>.access.log` → `trafic.lire_journaux` (filtre : GET, 200, HTML, pas
  de robot ni de fragment) → table `view` (jour, site, chemin, référent, appareil, empreinte du jour) → écrans.
- Flux des mesures : psutil + `/sys/fs/cgroup/…/system-<p>.slice/<p>@<port>.service` + GET `https://<domaine>/healthz`
  → `machine_sample` / `project_sample` → alertes (2ᵉ échec d'affilée, retour, disque ≥ 90 %) → ntfy.
- Décision : code d'accès de 12 caractères (au lieu de 6) — il montre toute la machine — un code de 6 était
  le défaut. Saisie insensible à la casse, aux espaces et aux tirets.
- Décision : lecture seule — redémarrer un projet demanderait des droits root à une app web — boutons d'action écartés.
- Décision : un visiteur = empreinte sha256(sel du jour + IP + navigateur), le sel change chaque jour — aucune IP
  gardée, pas de suivi d'un jour à l'autre — compter des visiteurs sur 30 jours écarté (impossible sans IP).
- Décision : droits sur le VPS donnés par stack-deploy (groupe caddy, sujet ntfy recopié) — rien à faire à la
  main en SSH — setfacl écarté (les journaux de Caddy sont créés en 600, l'ACL n'aurait pas suffi).
- Décision : psutil ajouté (prévu par STACK.md §14).
- Décision : projet nommé `monitoring`, servi sur admin.ebgn.fr (`domain` dans stack.toml) — le nom `admin`
  est un groupe système d'Ubuntu qui donne sudo, stack-deploy a refusé de créer l'utilisateur — `vigie` écarté.
- À suivre : → TODO.md

## 2026-12-04 — Création

- Projet `monitoring` initialisé depuis friponetgalopin/boilerplate v1.3.2, domaine `admin.ebgn.fr`.

