import os
os.environ["PYTHONIOENCODING"] = "utf-8"

import logging

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app.log')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.FileHandler(LOG_PATH, encoding='utf-8')],
    force=True
)
logging.getLogger("google_genai").setLevel(logging.WARNING)
logging.getLogger("google.genai").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

print(f"Les logs seront écrits dans : {LOG_PATH}")

from flask import Flask, jsonify, request
from flask_cors import CORS
from flasgger import Swagger
import joblib
import pandas as pd
import mysql.connector
from functools import wraps
import hmac
from dotenv import load_dotenv
from datetime import datetime
from assistant import generer_sql, valider_sql, formuler_reponse

load_dotenv()

app = Flask(__name__)
CORS(app)

swagger_template = {
    "swagger": "2.0",
    "info": {
        "title": "Smart Telecom Analytics API",
        "description": "API de prédiction churn, segmentation et assistant conversationnel",
        "version": "1.0"
    },
    "securityDefinitions": {
        "ApiKeyAuth": {
            "type": "apiKey",
            "name": "X-API-Key",
            "in": "header"
        }
    },
    "security": [{"ApiKeyAuth": []}]
}

app.config['SWAGGER'] = {
    'title': 'Smart Telecom Analytics API',
    'uiversion': 3,
    'specs_route': '/docs/'
}
swagger = Swagger(app, template=swagger_template)

logger = logging.getLogger(__name__)

# La clé API ne doit PAS être écrite dans le code : elle vient de ml-api/.env
API_KEY = os.environ.get("API_KEY")
if not API_KEY:
    raise RuntimeError("Variable d'environnement API_KEY manquante (voir ml-api/.env.example).")

DB_CONFIG = {
    'host': os.environ.get('DB_HOST', '127.0.0.1'),
    'user': os.environ.get('DB_USER', 'root'),
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': os.environ.get('DB_NAME', 'smart_telecom'),
}

# Compte MySQL en lecture seule, utilisé UNIQUEMENT pour l'assistant (voir db_ml_tables.sql).
# S'il n'est pas défini, on retombe sur DB_CONFIG.
DB_CONFIG_RO = dict(DB_CONFIG)
if os.environ.get('DB_RO_USER'):
    DB_CONFIG_RO['user'] = os.environ['DB_RO_USER']
    DB_CONFIG_RO['password'] = os.environ.get('DB_RO_PASSWORD', '')

try:
    churn_model = joblib.load('../ml/churn_model.pkl')
    churn_columns = joblib.load('../ml/churn_model_columns.pkl')
    kmeans_model = joblib.load('../ml/kmeans_model.pkl')
    kmeans_scaler = joblib.load('../ml/kmeans_scaler.pkl')
    kmeans_noms = joblib.load('../ml/kmeans_noms_clusters.pkl')
    logger.info("Modèles ML chargés avec succès.")
except Exception as e:
    logger.error(f"Erreur au chargement des modèles : {e}")
    churn_model = None


def require_api_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        key = request.headers.get('X-API-Key') or ''
        if not hmac.compare_digest(key.encode('utf-8'), API_KEY.encode('utf-8')):
            return jsonify({'error': 'Clé API invalide ou manquante'}), 401
        return f(*args, **kwargs)
    return decorated


def get_db_connection(readonly=False):
    return mysql.connector.connect(**(DB_CONFIG_RO if readonly else DB_CONFIG))


def calculer_features_client(client_id, conn):
    client_id = int(client_id)  # sécurité : jamais autre chose qu'un entier
    df_conso = pd.read_sql(
        "SELECT * FROM consommation WHERE client_id = %s ORDER BY mois ASC", conn, params=(client_id,)
    )
    df_client = pd.read_sql("SELECT * FROM client WHERE id = %s", conn, params=(client_id,))

    if df_conso.empty or df_client.empty or len(df_conso) < 3:
        return None

    conso_data_moyenne = df_conso['data_mo'].mean()
    conso_appel_moyenne = df_conso['minutes_appel'].mean()
    conso_sms_moyenne = df_conso['sms_count'].mean()
    facture_moyenne = df_conso['montant_facture'].mean()
    nb_factures_impayees = (df_conso['facture_payee'] == 0).sum()

    data_debut = df_conso['data_mo'].iloc[:3].mean()
    data_fin = df_conso['data_mo'].iloc[-3:].mean()
    appel_debut = df_conso['minutes_appel'].iloc[:3].mean()
    appel_fin = df_conso['minutes_appel'].iloc[-3:].mean()
    impayes_recents = (df_conso['facture_payee'].iloc[-3:] == 0).sum()

    declin_data_pct = ((data_debut - data_fin) / data_debut * 100) if data_debut > 0 else 0
    declin_appel_pct = ((appel_debut - appel_fin) / appel_debut * 100) if appel_debut > 0 else 0

    date_inscription = pd.to_datetime(df_client['date_inscription'].iloc[0])
    anciennete_mois = ((pd.Timestamp.now() - date_inscription).days / 30)

    gouvernorat = df_client['gouvernorat'].iloc[0]
    type_abonnement = df_client['type_abonnement'].iloc[0]

    row = {
        'conso_data_moyenne': conso_data_moyenne,
        'conso_appel_moyenne': conso_appel_moyenne,
        'conso_sms_moyenne': conso_sms_moyenne,
        'facture_moyenne': facture_moyenne,
        'nb_factures_impayees': nb_factures_impayees,
        'impayes_recents': impayes_recents,
        'declin_data_pct': declin_data_pct,
        'declin_appel_pct': declin_appel_pct,
        'anciennete_mois': anciennete_mois,
    }

    for col in churn_columns:
        if col.startswith('gouvernorat_'):
            row[col] = 1 if col == f'gouvernorat_{gouvernorat}' else 0
        elif col.startswith('type_abonnement_'):
            row[col] = 1 if col == f'type_abonnement_{type_abonnement}' else 0

    df_row = pd.DataFrame([row]).reindex(columns=churn_columns, fill_value=0)
    return df_row, facture_moyenne, anciennete_mois


def niveau_depuis_proba(proba):
    if proba >= 0.6:
        return 'eleve'
    elif proba >= 0.3:
        return 'moyen'
    return 'faible'


@app.route('/health', methods=['GET'])
def health():
    """
    Vérifie que l'API et les modèles sont opérationnels.
    ---
    responses:
      200:
        description: Statut de l'API
    """
    return jsonify({
        'status': 'ok',
        'models_loaded': churn_model is not None,
        'timestamp': datetime.now().isoformat()
    })


@app.route('/predict-churn/<int:client_id>', methods=['GET'])
@require_api_key
def predict_churn(client_id):
    """
    Prédit le risque de churn pour un client donné.
    ---
    parameters:
      - name: client_id
        in: path
        type: integer
        required: true
      - name: X-API-Key
        in: header
        type: string
        required: true
    responses:
      200:
        description: Résultat de la prédiction
      404:
        description: Client introuvable ou historique insuffisant
    """
    conn = get_db_connection()
    try:
        result = calculer_features_client(client_id, conn)
        if result is None:
            return jsonify({'error': 'Client introuvable ou historique insuffisant (< 3 mois)'}), 404

        df_row, facture_moyenne, anciennete_mois = result
        proba = churn_model.predict_proba(df_row)[0][1]
        niveau = niveau_depuis_proba(proba)

        return jsonify({
            'client_id': client_id,
            'probabilite_churn': round(float(proba), 3),
            'niveau_risque': niveau,
            'calcule_le': datetime.now().isoformat()
        })
    except Exception as e:
        logger.exception(f"Erreur predict_churn pour client {client_id}")
        return jsonify({'error': 'Erreur interne lors du calcul'}), 500
    finally:
        conn.close()


@app.route('/predict-churn/batch', methods=['POST'])
@require_api_key
def predict_churn_batch():
    """
    Prédit le risque de churn pour plusieurs clients en une seule requête.
    ---
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            client_ids:
              type: array
              items:
                type: integer
    responses:
      200:
        description: Liste des prédictions
    """
    data = request.get_json()
    if not data or 'client_ids' not in data:
        return jsonify({'error': 'Le champ "client_ids" (liste) est requis'}), 400

    client_ids = data['client_ids']
    if not isinstance(client_ids, list) or len(client_ids) == 0:
        return jsonify({'error': 'client_ids doit être une liste non vide'}), 400
    # bool est une sous-classe de int en Python : on l'exclut explicitement
    if not all(isinstance(c, int) and not isinstance(c, bool) for c in client_ids):
        return jsonify({'error': 'client_ids doit contenir uniquement des entiers'}), 400
    if len(client_ids) > 100:
        return jsonify({'error': 'Maximum 100 clients par requête'}), 400

    conn = get_db_connection()
    resultats = []
    try:
        for cid in client_ids:
            result = calculer_features_client(cid, conn)
            if result is None:
                resultats.append({'client_id': cid, 'error': 'introuvable ou historique insuffisant'})
                continue
            df_row, _, _ = result
            proba = churn_model.predict_proba(df_row)[0][1]
            resultats.append({
                'client_id': cid,
                'probabilite_churn': round(float(proba), 3),
                'niveau_risque': niveau_depuis_proba(proba)
            })
        return jsonify({'resultats': resultats, 'total': len(resultats)})
    finally:
        conn.close()


@app.route('/segment/<int:client_id>', methods=['GET'])
@require_api_key
def predict_segment(client_id):
    """
    Prédit le segment K-Means d'un client.
    ---
    parameters:
      - name: client_id
        in: path
        type: integer
        required: true
      - name: X-API-Key
        in: header
        type: string
        required: true
    responses:
      200:
        description: Segment prédit
      404:
        description: Client introuvable
    """
    conn = get_db_connection()
    try:
        df_conso = pd.read_sql(
            "SELECT * FROM consommation WHERE client_id = %s", conn, params=(client_id,)
        )
        if df_conso.empty:
            return jsonify({'error': 'Client introuvable ou sans historique'}), 404

        features = df_conso[['data_mo', 'minutes_appel', 'sms_count', 'montant_facture']].mean().to_frame().T
        features.columns = ['conso_data_moyenne', 'conso_appel_moyenne', 'conso_sms_moyenne', 'facture_moyenne']

        features_scaled = kmeans_scaler.transform(features)
        cluster = kmeans_model.predict(features_scaled)[0]
        segment_nom = kmeans_noms.get(cluster, 'Inconnu')

        return jsonify({
            'client_id': client_id,
            'segment': segment_nom,
            'cluster_id': int(cluster)
        })
    except Exception as e:
        logger.exception(f"Erreur predict_segment pour client {client_id}")
        return jsonify({'error': 'Erreur interne lors du calcul'}), 500
    finally:
        conn.close()


@app.route('/stats/global', methods=['GET'])
@require_api_key
def stats_global():
    """
    Retourne des statistiques globales sur la base clients.
    ---
    responses:
      200:
        description: Statistiques agrégées
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) as total FROM client")
        total_clients = cursor.fetchone()['total']

        cursor.execute("SELECT niveau_risque, COUNT(*) as nb FROM resultats_ml GROUP BY niveau_risque")
        repartition_risque = {row['niveau_risque']: row['nb'] for row in cursor.fetchall()}

        cursor.execute("SELECT segment, COUNT(*) as nb FROM segments_ml GROUP BY segment")
        repartition_segments = {row['segment']: row['nb'] for row in cursor.fetchall()}

        cursor.execute("SELECT AVG(probabilite_churn) as moy FROM resultats_ml")
        proba_moyenne = cursor.fetchone()['moy']

        return jsonify({
            'total_clients': total_clients,
            'repartition_risque_churn': repartition_risque,
            'repartition_segments': repartition_segments,
            'probabilite_churn_moyenne': round(float(proba_moyenne), 3) if proba_moyenne else 0,
            'genere_le': datetime.now().isoformat()
        })
    finally:
        conn.close()


@app.route('/clients/top-risque', methods=['GET'])
@require_api_key
def top_clients_risque():
    """
    Retourne les clients à plus haut risque, pondérés par leur valeur (facture moyenne).
    ---
    parameters:
      - name: limit
        in: query
        type: integer
        required: false
        default: 10
    responses:
      200:
        description: Liste des clients prioritaires
    """
    limit = request.args.get('limit', default=10, type=int)
    limit = min(limit, 100)

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT c.id, c.nom, c.prenom, c.gouvernorat,
                   r.probabilite_churn, r.niveau_risque,
                   AVG(co.montant_facture) as valeur_client
            FROM resultats_ml r
            INNER JOIN client c ON c.id = r.client_id
            INNER JOIN consommation co ON co.client_id = c.id
            WHERE r.niveau_risque = 'eleve'
            GROUP BY c.id, c.nom, c.prenom, c.gouvernorat, r.probabilite_churn, r.niveau_risque
            ORDER BY (r.probabilite_churn * AVG(co.montant_facture)) DESC
            LIMIT %s
        """, (limit,))

        resultats = cursor.fetchall()
        for r in resultats:
            r['valeur_client'] = round(float(r['valeur_client']), 2)
            r['probabilite_churn'] = float(r['probabilite_churn'])
            r['score_priorite'] = round(r['probabilite_churn'] * r['valeur_client'], 2)

        return jsonify({'clients_prioritaires': resultats, 'total': len(resultats)})
    finally:
        conn.close()


@app.route('/assistant/ask', methods=['POST'])
@require_api_key
def assistant_ask():
    """
    Assistant conversationnel : pose une question en langage naturel sur les données clients.
    ---
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            question:
              type: string
              example: "Quels sont les 5 clients les plus à risque à Sfax ?"
    responses:
      200:
        description: Réponse en langage naturel + données
      400:
        description: Question invalide ou requête générée non sécurisée
    """
    data = request.get_json(silent=True)
    question = ''
    if isinstance(data, dict):
        question = str(data.get('question', '')).strip()
    if not question:
        return jsonify({'error': 'Le champ "question" est requis'}), 400
    if len(question) > 500:
        return jsonify({'error': 'Question trop longue (500 caractères maximum)'}), 400

    conn = None
    try:
        sql_genere = generer_sql(question)
        est_valide, sql_ou_erreur = valider_sql(sql_genere)
        if not est_valide:
            logger.warning(f"Requête rejetée : {sql_genere} — Raison : {sql_ou_erreur}")
            return jsonify({
                'error': 'La question n\'a pas pu être traitée en toute sécurité.',
                'detail': sql_ou_erreur
            }), 400

        # Connexion en lecture seule + durée d'exécution limitée à 5 s
        conn = get_db_connection(readonly=True)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SET SESSION MAX_EXECUTION_TIME=5000")
        cursor.execute(sql_ou_erreur)
        resultats = cursor.fetchall()

        reponse_naturelle = formuler_reponse(question, resultats)
        return jsonify({
            'question': question,
            'reponse': reponse_naturelle,
            'donnees': resultats,
            'requete_utilisee': sql_ou_erreur,
            'nb_resultats': len(resultats)
        })
    except Exception:
        logger.exception("Erreur assistant_ask")
        return jsonify({'error': 'Erreur lors du traitement de la question'}), 500
    finally:
        if conn is not None:
            conn.close()


@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Endpoint non trouvé'}), 404


@app.errorhandler(500)
def internal_error(e):
    return jsonify({'error': 'Erreur interne du serveur'}), 500


if __name__ == '__main__':
    # Le mode debug (débogueur Werkzeug) ne doit JAMAIS être actif en démo/production.
    # Pour le développement : set FLASK_DEBUG=1
    app.run(port=5000, debug=os.environ.get('FLASK_DEBUG') == '1')