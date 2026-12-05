"""
Assistant conversationnel Smart Telecom.

Convertit une question en langage naturel en requête SQL (lecture seule),
la valide strictement avant exécution, puis reformule les résultats
en langage naturel.

NOTE : on utilise ici le endpoint compatible OpenAI exposé par Gemini
(https://generativelanguage.googleapis.com/v1beta/openai/), qui envoie la
clé API dans le header "Authorization: Bearer ..." — ceci contourne un bug
connu (mi-2026) du SDK natif google-genai avec les nouvelles clés "Auth key"
(préfixe AQ.), qui renvoie une erreur 401 ACCESS_TOKEN_TYPE_UNSUPPORTED.
Le modèle utilisé reste Gemini, l'usage reste gratuit (même quota).
"""
import os
import re
import logging
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_raw_key = os.environ.get("GEMINI_API_KEY", "")
GEMINI_KEY = re.sub(r'[^\x00-\x7F]+', '', _raw_key).strip()

# Ne jamais écrire (même partiellement) la clé dans les logs.
logger.info(f"Clé Gemini chargée : {'oui' if GEMINI_KEY else 'NON (GEMINI_API_KEY manquante)'}")

client = OpenAI(
    api_key=GEMINI_KEY,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

MODEL = "gemini-3.5-flash-lite"

# --- Schéma exposé au modèle (rien de plus, pour limiter les hallucinations) ---
SCHEMA_DESCRIPTION = """
Tables disponibles (MySQL) :

client(id, nom, prenom, telephone, gouvernorat, type_abonnement, date_inscription, user_id)
consommation(id, client_id, mois, data_mo, minutes_appel, sms_count, montant_facture, facture_payee)
resultats_ml(client_id, probabilite_churn, niveau_risque, date_calcul)
  -- niveau_risque parmi : 'eleve', 'moyen', 'faible'
segments_ml(client_id, segment, date_calcul)
  -- segment est un nom métier : 'Premium', 'Standard', 'Faible activité', 'Gros consommateur Internet'

Règles :
- gouvernorat parmi : Tunis, Sfax, Sousse, Kasserine, Kairouan, Bizerte, Gabès, Autre
- type_abonnement parmi : Prepaye, Postpaye
- facture_payee est un booléen (1 = payée, 0 = impayée)
"""

TABLES_AUTORISEES = {'client', 'consommation', 'resultats_ml', 'segments_ml'}

# Tables sensibles : interdites n'importe où dans la requête (y compris jointure par virgule,
# sous-requête, alias...). Le contrôle FROM/JOIN seul ne suffit pas.
TABLES_INTERDITES_REGEX = re.compile(
    r'\b(user|reset_password_request|messenger_messages|doctrine_migration_versions)\b'
)

MOTS_INTERDITS = [
    'insert', 'update', 'delete', 'drop', 'alter', 'truncate', 'create',
    'replace', 'grant', 'revoke', 'exec', 'execute', 'call',
    'into outfile', 'into dumpfile', 'load_file', 'load data',
    'information_schema', 'mysql.', 'performance_schema',
    'benchmark', 'sleep(', '--', '/*', '*/', 'xp_',
]


def generer_sql(question: str) -> str:
    """Demande au modèle de traduire la question en une unique requête SELECT."""
    system_prompt = f"""Tu es un générateur de requêtes SQL MySQL en lecture seule pour Smart Telecom.

{SCHEMA_DESCRIPTION}

Règles STRICTES :
- Génère UNE SEULE requête SQL, et RIEN d'autre (pas de markdown, pas d'explication, pas de ```sql```).
- Uniquement des requêtes SELECT.
- N'utilise QUE les tables listées ci-dessus.
- Toujours ajouter une clause LIMIT (100 maximum) sauf si la question demande un simple COUNT/AVG/SUM global.
- Si la question est ambiguë ou hors sujet (rien à voir avec les clients/consommations/churn/segments), réponds exactement : SELECT NULL WHERE 1=0
"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ],
    )

    sql = (response.choices[0].message.content or "").strip()

    # Nettoyage au cas où le modèle ajoute quand même des balises markdown
    sql = re.sub(r"^```sql\s*|\s*```$", "", sql, flags=re.IGNORECASE).strip()
    sql = sql.rstrip(';').strip()

    return sql


def valider_sql(sql: str):
    """
    Valide qu'une requête est un SELECT en lecture seule, limité aux tables
    autorisées, sans mots-clés dangereux. Retourne (True, sql_nettoye) ou
    (False, raison_du_rejet).
    """
    if not sql:
        return False, "Requête vide générée."

    sql_lower = sql.lower().strip()

    if ';' in sql:
        return False, "Plusieurs instructions détectées (point-virgule interdit)."

    if not sql_lower.startswith('select'):
        return False, "Seules les requêtes SELECT sont autorisées."

    for mot in MOTS_INTERDITS:
        if mot in sql_lower:
            return False, f"Mot-clé non autorisé détecté : '{mot}'."

    if TABLES_INTERDITES_REGEX.search(sql_lower):
        return False, "Accès à une table sensible interdit."

    tables_utilisees = re.findall(r'\b(?:from|join)\s+`?(\w+)`?', sql_lower)
    if not tables_utilisees:
        return False, "Impossible d'identifier les tables utilisées."

    for table in tables_utilisees:
        if table not in TABLES_AUTORISEES:
            return False, f"Table non autorisée : '{table}'."

    if 'limit' not in sql_lower:
        sql = f"{sql} LIMIT 100"

    return True, sql


def formuler_reponse(question: str, resultats: list) -> str:
    """Reformule les résultats SQL bruts en une réponse en langage naturel."""
    if not resultats:
        return "Je n'ai trouvé aucun résultat correspondant à cette question."

    extrait = resultats[:20]

    system_prompt = (
        "Tu es un assistant qui résume des résultats de requête SQL pour un "
        "gestionnaire télécom, en français, en 2-3 phrases maximum. "
        "Sois factuel, ne mentionne pas la requête SQL elle-même, "
        "et si les données sont incomplètes (limitées à un extrait), ne le cache pas."
    )
    user_prompt = f"Question posée : {question}\n\nRésultats (JSON, {len(resultats)} ligne(s) au total) :\n{extrait}"

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return (response.choices[0].message.content or "").strip()
    except Exception as e:
        logger.error(f"Erreur formuler_reponse: {e}")
        return f"{len(resultats)} résultat(s) trouvé(s) (résumé automatique indisponible)."