# Passation Membre A → Membre B (contrats à respecter)

1. **Règles R1 / R3** : fichiers `src/rules/r1_shared_device.py` (classe `SharedDeviceRule`) et `src/rules/r3_transfer_chain.py` (classe `TransferChainRule`), héritant de `src/rules/base.py::BaseRule`. Le moteur les charge dynamiquement ; absentes, elles sont ignorées avec un avertissement dans l'analyse.
2. **Retour d'une règle** : liste de dict `{rule_code, rule_name, entity_key, entities{accounts,devices,beneficiaries}, transaction_ids, explanation, evidence}`. `evidence` : `observed_value`, `threshold`, `window` (ISO 8601, ex. `PT24H`), `window_start`, `window_end`. Aucune mise en forme dans les règles. Modèle : `r2_common_beneficiary.py`.
3. **Contexte reçu** : `ctx = {"db", "neo4j", "thresholds", "period"}` ; seuils dans `config/settings.py::THRESHOLDS`.
4. **Synchronisation** : `src/sync/mongo_to_neo4j.py` avec `sync_pending(db, driver)` (met `synced=True` dans MongoDB) et `get_sync_status(db, driver)` → `{last_synced_at, mongo_count, neo4j_count, consistent}`.
5. **Image du graphe PDF** : `src/reports/graph_image.py::render_subgraph(driver, accounts, max_edges) -> bytes (PNG)` ; toute exception est gérée côté PDF (avertissement).
6. **Vue graphe Streamlit** : `app/ui/graph_view.py::render_subgraph(driver, accounts)` (affichée automatiquement dans le détail d'alerte).
7. **Neo4j** : compléter `src/db/neo4j_client.py::get_driver()` (retourne `None` si non configuré). Jeux d'essai R1/R3 : `data/sample/ground_truth.json` (scénarios S-R1-* et S-R3-*, à relire).
