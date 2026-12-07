# Décisions de cadrage

> Date : 2026-12-03 · À valider par les deux membres du binôme (cocher dans Jira, story « Environnement, Git et Jira »).
> Les valeurs sont celles recommandées dans `Phases_realisation_projet.md`. Toute modification doit être datée ici.

| # | Question | Décision | Justification |
|---|---|---|---|
| 1 | Moment de la synchronisation MongoDB → Neo4j | Automatique après chaque import valide + bouton « Resynchroniser » | MongoDB reste la source de vérité ; la synchro est idempotente (`MERGE`), donc relançable sans doublon |
| 2 | Seuils des règles | R1 : 3 comptes / 30 jours · R2 : 3 comptes / 24 h · R3 : 3 transferts / 24 h | Seuils indicatifs du récapitulatif ; à ajuster après examen des données (`ground_truth.json`) |
| 3 | Seuil de montant | Aucun au départ | Ajout seulement si les données le justifient |
| 4 | Fichier partiellement invalide | **Rejet complet** + rapport d'erreurs ligne par ligne | Plus simple et plus sûr : jamais de base à moitié alimentée |
| 5 | Doublons de transactions | `transaction_id` unique (index unique MongoDB, `MERGE` Neo4j) | Un réimport ne crée aucun doublon |
| 6 | Priorités | R1 = moyenne, R2 = moyenne, R3 = élevée ; ≥ 2 règles sur la même entité = élevée | Priorité = niveau d'attention, **jamais une probabilité de fraude** |
| 7 | Alertes répétées | Chaque exécution est historisée ; chaque alerte porte un `fingerprint` (règle + entité clé) | Permet d'afficher « détectée dans N analyses précédentes » |
| 8 | Seuils fixes ou configurables | Fixes, dans `config/settings.py` | Pas d'interface d'administration des seuils (hors périmètre) |
| 9 | Authentification | **Mise à jour 2026-12-05 (FRAUD-28)** : authentification réelle. Comptes locaux dans `users` (mot de passe haché **bcrypt**, jamais en clair) ; premier administrateur créé par `python -m scripts.create_admin` (mot de passe saisi au clavier) ; verrouillage 15 min après 5 échecs ; message d'échec identique quel que soit le motif ; session expirée après 30 min d'inactivité ; mot de passe ≥ 8 caractères avec une lettre et un chiffre ; journal `audit_logs`. Le rôle est relu en base à chaque rechargement et le contrôle reste **côté service** (`require_role`). *Avant : simulation des rôles par un sélecteur.* | Le sélecteur simulé laissait chacun choisir son rôle. `st.login` (OIDC) écarté : il exige un fournisseur d'identité externe, absent d'un projet pédagogique hors ligne |
| 10 | Bibliothèque PDF | **ReportLab (Platypus)** | Pur Python, installation identique sur les deux PC. `fpdf2` écarté (tableaux limités), `WeasyPrint` écarté (dépendances système lourdes sous Windows) |
| 11 | Types de rapports PDF | (a) alerte, (b) analyse ; bonus : (c) liste filtrée, (d) import | Ordre de priorité : (a) → (b) → bonus |
| 12 | Qui génère quel PDF | Analyste : (a)(b)(c) · Administrateur : (d) uniquement | Respect de la séparation des acteurs |
| 13 | Stockage des PDF | Génération à la volée en mémoire ; aucun PDF en base ni dans Git (sauf `docs/samples/`) | Pas de duplication de données ; rapport toujours cohérent avec la base |
| 14 | Contenu et langue des PDF | Français ; mention « Données fictives » ; avertissement « une alerte ne prouve pas une fraude » | Éviter toute interprétation abusive |
| 15 | Administration (ajout 2026-12-07, FRAUD-31) | Utilisateurs : création, rôle, désactivation, réinitialisation du mot de passe ; **pas de suppression physique** ; un administrateur ne peut ni se désactiver ni changer son propre rôle ; le dernier administrateur actif est protégé. Transactions : CRUD avec les règles de l'import (`validate_records`) + validateur MongoDB ; `transaction_id` non modifiable ; modification → `synced=false` ; modification et suppression **confirmées** ; alertes jamais modifiées (seulement signalées) ; tout est tracé dans `audit_logs` | Une suppression n'est **pas propagée à Neo4j** (`sync_pending` ne traite que les `MERGE`) : avertissement affiché, à traiter par le Membre B. Seuils toujours fixes (décision n°8) |

## Conventions techniques
- Dates stockées en `datetime` dans MongoDB (fichiers d'import en ISO 8601, ex. `2026-11-18T10:30:00`).
- Priorités : `élevée` / `moyenne` / `faible` (+ `priority_rank` 3/2/1 pour le tri).
- Identifiants : `TRX…`, `ACC…`, `DEV…`, `BEN…` (données) ; `ALT000001` (alertes), `RUN000001` (analyses), `IMP000001` (imports).
- Convention du jeu de données : le bénéficiaire `BENxxx` correspond au compte `ACCxxx` (même suffixe).
- Contrat de sortie des règles : `{rule_code, rule_name, entity_key, entities{accounts,devices,beneficiaries}, transaction_ids, explanation, evidence}` ; aucune mise en forme dans les règles.
- Branches : `feature/FRAUD-<n>-description` ; commits : `FRAUD-<n> message` (clé du projet Jira : FRAUD).
