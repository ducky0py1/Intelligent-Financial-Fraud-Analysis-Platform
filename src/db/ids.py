"""Génération d'identifiants séquentiels (ALT000001, RUN000001...) via une collection `counters`."""
from config import settings


def next_id(db, name: str, prefix: str, width: int = 6) -> str:
    doc = db[settings.COL_COUNTERS].find_one_and_update(
        {"_id": name}, {"$inc": {"seq": 1}}, upsert=True, return_document=True
    )
    return f"{prefix}{int(doc['seq']):0{width}d}"
