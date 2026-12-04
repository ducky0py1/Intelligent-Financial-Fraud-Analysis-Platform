# Plateforme intelligente d'analyse de fraudes financières

MongoDB (stockage des opérations) + Neo4j (analyse des liens) + moteur de règles explicables + tableau de bord Streamlit + rapports PDF.
**Données 100 % fictives** : aucune donnée réelle, personnelle ou bancaire.

```
transactions fictives → MongoDB → projection → Neo4j → moteur de règles → alertes → Streamlit / PDF
```

## 1. Installation
```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # puis renseigner les valeurs (jamais de mot de passe dans Git)
```
Prérequis : MongoDB lancé en local ; Neo4j Community (Membre B) pour les règles R1/R3 et le graphe.

## 2. Initialisation
```bash
python check_env.py                 # vérifie MongoDB, Neo4j, génération PDF
python -m scripts.init_mongo        # collections, validateurs $jsonSchema, index
python -m data.generate_data        # 513 transactions fictives + jeux de test dans data/sample/ (graine fixe 42)
```

## 3. Lancer
```bash
streamlit run app/streamlit_app.py
```
1. Rôle **Administrateur** → *Import* → déposer `data/sample/transactions.json` (ou `.csv`).
2. Rôle **Analyste financier** → *Tableau de bord* → **Lancer une analyse** → *Alertes* → détail → **Préparer le PDF**.

Jeux d'essai : `transactions.json/.csv` (nominal), `transactions_clean.json` (0 alerte), `transactions_invalid.csv` (rejet avec rapport d'erreurs, voir `invalid_expected_errors.json`), `ground_truth.json` (alertes attendues par scénario).

## 4. Tests
```bash
python -m pytest -q          # 37 tests (MongoDB simulé en mémoire : aucun serveur requis)
```
Exemples de PDF : `python -m scripts.generate_sample_reports` → `docs/samples/`.

## 5. Structure
| Dossier | Contenu |
|---|---|
| `config/` | seuils, rôles, constantes (aucun secret) |
| `scripts/` | init MongoDB, génération d'exemples de PDF |
| `data/` | générateur reproductible + jeux d'essai |
| `src/ingestion/` | validation et import (rejet complet, journal des imports) |
| `src/rules/` | moteur + règles (R2 : Membre A ; R1/R3 : Membre B) |
| `src/alerts/` | priorités, dépôt de requêtes (filtres, stats `$facet`) |
| `src/services/` | analyse, rapports, contrôle des rôles |
| `src/reports/` | PDF purs (dict → bytes), graphiques |
| `app/` | interface Streamlit |
| `docs/` | décisions, usage de l'IA, exemples de PDF |

## 6. Règles de détection
| Code | Règle | Seuil par défaut | Priorité |
|---|---|---|---|
| R1 | Appareil partagé entre comptes | ≥ 3 comptes / 30 j | moyenne |
| R2 | Bénéficiaire commun | ≥ 3 comptes distincts / 24 h | moyenne |
| R3 | Chaîne de transferts rapides | ≥ 3 transferts / 24 h | élevée |

Deux règles différentes sur la même entité → priorité élevée. La priorité indique l'ordre d'examen, **pas** une probabilité de fraude.

## 7. Dépannage
- *MongoDB injoignable* : vérifier le service et `MONGO_URI` dans `.env`.
- *PDF : caractères manquants* : les polices sont dans `assets/fonts/` (ne pas les supprimer).
- *Graphe indisponible dans le PDF* : Neo4j arrêté ; le PDF est généré sans l'image (avertissement affiché).
- *Import rejeté* : une seule ligne invalide rejette tout le fichier ; le tableau indique ligne, champ et erreur.

## 8. Sécurité et éthique
`.env` ignoré par Git · requêtes paramétrées · droits contrôlés dans les services · données fictives · usage de l'IA déclaré dans `docs/ai_usage.md`.
