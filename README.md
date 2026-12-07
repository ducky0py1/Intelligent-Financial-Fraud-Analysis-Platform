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
python -m scripts.create_admin      # premier compte Administrateur (mot de passe demandé au clavier)
```
Aucun compte ni mot de passe n'est fourni dans le dépôt : chaque poste crée son propre administrateur.

## 3. Lancer
```bash
streamlit run app/streamlit_app.py
```
1. Se connecter avec le compte **Administrateur** → *Import* → déposer `data/sample/transactions.json` (ou `.csv`).
2. Se connecter avec un compte **Analyste financier** → *Tableau de bord* → **Lancer une analyse** → *Alertes* → détail → **Préparer le PDF**.

### Authentification (décision n°9)
- Comptes stockés dans la collection `users` ; mots de passe hachés avec **bcrypt** (jamais en clair).
- Mot de passe : au moins 8 caractères, une lettre et un chiffre.
- 5 échecs consécutifs → compte verrouillé 15 minutes ; le message d'erreur est le même quel que soit le motif.
- Session fermée après 30 minutes d'inactivité ; bouton **Se déconnecter** dans la barre latérale.
- Le rôle vient du compte (relu en base à chaque action) et les droits sont vérifiés dans les services.
- Connexions, déconnexions et créations de comptes sont tracées dans `audit_logs`.
- Paramètres modifiables dans `config/settings.py` (section « Rôles et authentification »).

### Administration (décision n°15)
Menu **Administrateur** : *Import*, *Transactions*, *Utilisateurs*, *Journal d'audit*, *Règles*.
- **Utilisateurs** : créer, changer le rôle, désactiver / réactiver, réinitialiser le mot de passe (déverrouille le compte). Pas de suppression ; impossible de se désactiver soi-même ou de retirer le dernier administrateur.
- **Transactions** : rechercher (identifiant, compte, appareil, bénéficiaire, type, statut, période), créer, modifier, supprimer. Mêmes contrôles que l'import ; `transaction_id` non modifiable ; modification et suppression à confirmer ; les alertes concernées sont signalées (jamais modifiées).
- Après une modification, la transaction repasse « non synchronisée » : relancer la synchronisation Neo4j puis une analyse. Une suppression n'est pas encore propagée à Neo4j.
- **Journal d'audit** : connexions, comptes et transactions (lecture seule, filtres par action et auteur).

Jeux d'essai : `transactions.json/.csv` (nominal), `transactions_clean.json` (0 alerte), `transactions_invalid.csv` (rejet avec rapport d'erreurs, voir `invalid_expected_errors.json`), `ground_truth.json` (alertes attendues par scénario).

## 4. Tests
```bash
python -m pytest -q          # 82 tests (MongoDB simulé en mémoire : aucun serveur requis)
```
Exemples de PDF : `python -m scripts.generate_sample_reports` → `docs/samples/`.

## 5. Structure
| Dossier | Contenu |
|---|---|
| `config/` | seuils, rôles, constantes (aucun secret) |
| `scripts/` | init MongoDB, création d'un administrateur, génération d'exemples de PDF |
| `data/` | générateur reproductible + jeux d'essai |
| `src/auth/`, `src/audit/` | mots de passe (bcrypt), dépôt des utilisateurs, journal d'audit |
| `src/transactions/` | requêtes de recherche et d'écriture unitaire sur les transactions (CRUD) |
| `src/ingestion/` | validation et import (rejet complet, journal des imports) |
| `src/rules/` | moteur + règles (R2 : Membre A ; R1/R3 : Membre B) |
| `src/alerts/` | priorités, dépôt de requêtes (filtres, stats `$facet`) |
| `src/services/` | authentification, administration (utilisateurs, transactions, audit), analyse, rapports, contrôle des rôles |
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
- *Connexion refusée alors que le mot de passe est bon* : compte verrouillé (attendre 15 min) ou désactivé ; la cause exacte est dans `audit_logs`.
- *Aucun compte* : lancer `python -m scripts.create_admin`.
- *Import rejeté* : une seule ligne invalide rejette tout le fichier ; le tableau indique ligne, champ et erreur.

## 8. Sécurité et éthique
`.env` ignoré par Git · aucun mot de passe dans le dépôt (bcrypt, saisie au clavier) · requêtes paramétrées · droits contrôlés dans les services · données fictives · usage de l'IA déclaré dans `docs/ai_usage.md`.
