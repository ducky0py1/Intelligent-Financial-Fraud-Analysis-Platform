# Déclaration d'usage de l'IA

| Élément | Outil | Usage | Vérification humaine |
|---|---|---|---|
| Planification (phases, backlog Agile, guide Jira/GitHub) | Claude (Anthropic) | Rédaction et structuration | Relecture et adaptation par l'équipe |
| Code Membre A (import, validation, règle R2, alertes, rapports PDF, interface Streamlit) | Claude (Anthropic) | Génération initiale du code et des tests | Revue, exécution des tests, essais manuels sur MongoDB réel (à compléter par l'équipe) |
| Données fictives | Script `data/generate_data.py` | Génération reproductible (graine 42) | Contrôle par `ground_truth.json` |

Limites connues : le code a été testé avec MongoDB simulé en mémoire (mongomock) ; la validation sur un MongoDB et un Neo4j réels reste à faire par l'équipe.
L'équipe reste responsable du contenu rendu et doit pouvoir expliquer chaque règle et chaque requête.
