# Plan de commits par story Jira (clé SCRUM-n)

Remplacer `<n>` par le numéro réel de chaque story dans votre projet. Branche : `feature/SCRUM-<n>-<slug>` ; message : `SCRUM-<n> #comment <texte>` ; fusion par Pull Request.

| Story | Branche | Fichiers | Message de commit |
|---|---|---|---|
| Structure du dépôt et configuration | `feature/SCRUM-<n>-setup` | `requirements.txt`, `.env.example`, `.gitignore`, `config/`, `check_env.py`, `README.md` | `SCRUM-<n> Initialiser le dépôt et la configuration` |
| Modèle MongoDB | `feature/SCRUM-<n>-mongo-model` | `scripts/init_mongo.py`, `src/db/`, `docs/decisions.md` | `SCRUM-<n> Ajouter validateurs et index MongoDB` |
| Données fictives | `feature/SCRUM-<n>-fake-data` | `data/` | `SCRUM-<n> Générer 513 transactions fictives et vérité terrain` |
| Import et validation | `feature/SCRUM-<n>-import` | `src/ingestion/`, `tests/test_validator_importer.py` | `SCRUM-<n> Importer et valider les transactions` |
| Règle R2 + moteur | `feature/SCRUM-<n>-rule-r2` | `src/rules/`, `src/alerts/priority.py`, `tests/test_rule_r2_and_alerts.py` | `SCRUM-<n> Implémenter R2 et le moteur de règles` |
| Alertes et analyses | `feature/SCRUM-<n>-alerts` | `src/alerts/repository.py`, `src/services/analysis_service.py`, `src/services/access.py` | `SCRUM-<n> Générer et consulter les alertes` |
| Rapports PDF | `feature/SCRUM-<n>-pdf-reports` | `src/reports/`, `src/services/report_service.py`, `assets/`, `tests/test_reports.py`, `docs/samples/` | `SCRUM-<n> Ajouter les rapports PDF d'alerte et d'analyse` |
| Interface Streamlit | `feature/SCRUM-<n>-streamlit` | `app/`, `tests/test_ui_smoke.py` | `SCRUM-<n> Ajouter l'interface Streamlit` |
| Documentation | `feature/SCRUM-<n>-docs` | `docs/ai_usage.md`, `docs/handoff_membre_B.md` | `SCRUM-<n> Documenter l'usage de l'IA et la passation` |

Smart commit pour clore une story : `SCRUM-<n> #done #comment <texte>` (uniquement si le workflow Jira contient la transition « Done »).
