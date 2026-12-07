# Plan de commits par story Jira (clé FRAUD-n)

Remplacer `<n>` par le numéro réel de chaque story dans votre projet. Branche : `feature/FRAUD-<n>-<slug>` ; message : `FRAUD-<n> #comment <texte>` ; fusion par Pull Request.

| Story | Branche | Fichiers | Message de commit |
|---|---|---|---|
| Structure du dépôt et configuration | `feature/FRAUD-<n>-setup` | `requirements.txt`, `.env.example`, `.gitignore`, `config/`, `check_env.py`, `README.md` | `FRAUD-<n> Initialiser le dépôt et la configuration` |
| Modèle MongoDB | `feature/FRAUD-<n>-mongo-model` | `scripts/init_mongo.py`, `src/db/`, `docs/decisions.md` | `FRAUD-<n> Ajouter validateurs et index MongoDB` |
| Données fictives | `feature/FRAUD-<n>-fake-data` | `data/` | `FRAUD-<n> Générer 513 transactions fictives et vérité terrain` |
| Import et validation | `feature/FRAUD-<n>-import` | `src/ingestion/`, `tests/test_validator_importer.py` | `FRAUD-<n> Importer et valider les transactions` |
| Règle R2 + moteur | `feature/FRAUD-<n>-rule-r2` | `src/rules/`, `src/alerts/priority.py`, `tests/test_rule_r2_and_alerts.py` | `FRAUD-<n> Implémenter R2 et le moteur de règles` |
| Alertes et analyses | `feature/FRAUD-<n>-alerts` | `src/alerts/repository.py`, `src/services/analysis_service.py`, `src/services/access.py` | `FRAUD-<n> Générer et consulter les alertes` |
| Rapports PDF | `feature/FRAUD-<n>-pdf-reports` | `src/reports/`, `src/services/report_service.py`, `assets/`, `tests/test_reports.py`, `docs/samples/` | `FRAUD-<n> Ajouter les rapports PDF d'alerte et d'analyse` |
| Interface Streamlit | `feature/FRAUD-<n>-streamlit` | `app/`, `tests/test_ui_smoke.py` | `FRAUD-<n> Ajouter l'interface Streamlit` |
| Documentation | `feature/FRAUD-<n>-docs` | `docs/ai_usage.md`, `docs/handoff_membre_B.md` | `FRAUD-<n> Documenter l'usage de l'IA et la passation` |
| Authentification (bonus) | `feature/FRAUD-28-authentification` | `src/auth/`, `src/audit/`, `src/services/auth_service.py`, `scripts/create_admin.py`, `app/ui/page_login.py`, `tests/test_auth.py` | `FRAUD-28 Ajouter l'authentification réelle et le journal d'audit` |
| CRUD administrateur (bonus) | `feature/Zaineb` (branche de travail personnelle) | `src/services/user_admin_service.py`, `src/services/transaction_admin_service.py`, `src/transactions/`, `app/ui/page_admin_*.py`, `app/ui/page_audit.py`, `tests/test_admin_*.py` | `FRAUD-31 Ajouter le CRUD administrateur (utilisateurs, transactions, audit)` |

Smart commit pour clore une story : `FRAUD-<n> #done #comment <texte>` (uniquement si le workflow Jira contient la transition « Done »).


> Depuis le 2026-12-07 : une branche de travail par membre (`feature/<prénom>`), plus de branche par story ; la clé Jira reste obligatoire dans chaque message de commit. PR vers `main` ouvertes par chaque membre.
