"""Configuration centrale : connexions (lues dans .env), seuils des règles, paramètres PDF.

Aucun secret n'est écrit ici : les valeurs sensibles viennent des variables d'environnement.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv facultatif
    pass

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Connexions -------------------------------------------------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "fraud_platform")
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")  # jamais de valeur par défaut

# --- Collections ------------------------------------------------------------
COL_TRANSACTIONS = "transactions"
COL_ALERTS = "alerts"
COL_RUNS = "analysis_runs"
COL_IMPORTS = "import_logs"
COL_COUNTERS = "counters"

# --- Rôles (simulation, décision n°9) ---------------------------------------
ROLE_ADMIN = "Administrateur"
ROLE_ANALYST = "Analyste financier"

# --- Valeurs autorisées pour la validation des transactions -----------------
ALLOWED_CURRENCIES = {"MAD", "EUR", "USD"}
ALLOWED_TYPES = {"transfer", "payment", "withdrawal"}
ALLOWED_STATUSES = {"completed", "pending", "failed"}

# --- Seuils des règles (décision n°2 et n°8 : fixes, dans ce fichier) --------
THRESHOLDS = {
    "R1": {"min_accounts": 3, "window_days": 30},
    "R2": {"min_accounts": 3, "window_hours": 24},
    "R3": {"min_transfers": 3, "window_hours": 24, "max_hops": 6},
}

# --- Priorités (décision n°6) ------------------------------------------------
PRIORITY_HIGH = "élevée"
PRIORITY_MEDIUM = "moyenne"
PRIORITY_LOW = "faible"
PRIORITY_RANK = {PRIORITY_HIGH: 3, PRIORITY_MEDIUM: 2, PRIORITY_LOW: 1}
PRIORITY_BY_RULE = {"R1": PRIORITY_MEDIUM, "R2": PRIORITY_MEDIUM, "R3": PRIORITY_HIGH}

RULE_NAMES = {
    "R1": "Appareil partagé",
    "R2": "Bénéficiaire commun",
    "R3": "Chaîne de transferts",
}

# --- Paramètres PDF (décisions n°10 à n°14) ----------------------------------
APP_NAME = "Plateforme d'analyse de fraudes financières"
APP_VERSION = "1.0"
FONTS_DIR = BASE_DIR / "assets" / "fonts"
PDF_MAX_TRANSACTIONS = 200   # lignes de transactions par rapport d'alerte
PDF_MAX_ALERTS = 100         # alertes listées par rapport d'analyse
PDF_MAX_GRAPH_EDGES = 60     # arêtes du sous-graphe dessiné
DISCLAIMER_FAKE_DATA = "Données fictives - document généré à des fins pédagogiques"
DISCLAIMER_ALERT = (
    "Cette alerte signale un comportement potentiellement suspect ; elle ne prouve pas une fraude. "
    "Un appareil partagé ou un bénéficiaire commun peut avoir une explication légitime."
)
