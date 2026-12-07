# Déclaration d'usage de l'IA

| Élément | Outil | Usage | Vérification humaine |
|---|---|---|---|
| Planification (phases, backlog Agile, guide Jira/GitHub) | Claude (Anthropic) | Rédaction et structuration | Relecture et adaptation par l'équipe |
| Code Membre A (import, validation, règle R2, alertes, rapports PDF, interface Streamlit) | Claude (Anthropic) | Génération initiale du code et des tests | Revue, exécution des tests, essais manuels sur MongoDB réel (à compléter par l'équipe) |
| Authentification FRAUD-28 (comptes, bcrypt, verrouillage, session, audit, script `create_admin`) | Claude Code (Anthropic) | Plan validé par l'équipe, puis génération du code, des tests et de la documentation | Relecture de la PR, `python -m pytest -q`, essai manuel de connexion sur MongoDB réel (à faire par l'équipe) |
| CRUD administrateur FRAUD-31 (utilisateurs, transactions, journal d'audit) | Claude Code (Anthropic) | Plan validé par l'équipe, puis génération du code, des tests et de la documentation | Relecture de la PR, `python -m pytest -q`, essai manuel sur MongoDB réel (à faire par l'équipe) |
| Données fictives | Script `data/generate_data.py` | Génération reproductible (graine 42) | Contrôle par `ground_truth.json` |

Limites connues : le code a été testé avec MongoDB simulé en mémoire (mongomock) ; la validation sur un MongoDB et un Neo4j réels reste à faire par l'équipe.
L'équipe reste responsable du contenu rendu et doit pouvoir expliquer chaque règle et chaque requête.
