# PITCH — Monitoring

## Auteur

Eliott

## Projet

Monitoring : le tableau de bord de nos sites et du VPS, sur admin.ebgn.fr.

## Problème

On ne voit ni le trafic des sites, ni l'état de la machine, et personne n'est prévenu quand un site tombe.

## Pour qui

Nous deux, en interne, surtout sur téléphone. Derrière un code d'accès long.

## Version minimale

- Accueil : vues et visiteurs sur 30 jours par site, et l'état de chaque projet (en ligne ou non, CPU, mémoire).
- Une page par site : pages vues, référents, appareils.
- Une page machine : CPU, mémoire, disque, réseau.
- Une alerte ntfy si un site ne répond plus ou si le disque dépasse 90 %.

## Fini quand

On ouvre admin.ebgn.fr sur le téléphone et on voit le trafic de la veille de chaque site et l'état de la machine ;
une coupure volontaire d'un site déclenche une alerte en moins de 5 minutes.

## Hors scope

Actions sur les projets (redémarrer, revenir en arrière), comptes utilisateurs, statistiques en temps réel,
résumé hebdomadaire par e-mail.
