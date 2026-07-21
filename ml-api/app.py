from flask import Flask, jsonify
import joblib
import pandas as pd
import mysql.connector
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# Chargement du modèle et des colonnes attendues (une seule fois au démarrage)
model = joblib.load('../ml/churn_model.pkl')
model_columns = joblib.load('../ml/churn_model_columns.pkl')

DB_CONFIG = {
    'host': '127.0.0.1',
    'user': 'root',
    'password': '',
    'database': 'smart_telecom',
}

def calculer_features_client(client_id):
    """Reproduit exactement la logique du notebook pour un seul client."""
    conn = mysql.connector.connect(**DB_CONFIG)

    df_conso = pd.read_sql(
        f"SELECT * FROM consommation WHERE client_id = {client_id} ORDER BY mois ASC", conn
    )
    df_client = pd.read_sql(
        f"SELECT * FROM client WHERE id = {client_id}", conn
    )
    conn.close()

    if df_conso.empty or df_client.empty:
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

    # Construction du dict de base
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

    # One-hot encoding manuel pour correspondre aux colonnes d'entraînement
    for col in model_columns:
        if col.startswith('gouvernorat_'):
            row[col] = 1 if col == f'gouvernorat_{gouvernorat}' else 0
        elif col.startswith('type_abonnement_'):
            row[col] = 1 if col == f'type_abonnement_{type_abonnement}' else 0

    df_row = pd.DataFrame([row])
    df_row = df_row.reindex(columns=model_columns, fill_value=0)

    return df_row


@app.route('/predict-churn/<int:client_id>', methods=['GET'])
def predict_churn(client_id):
    df_row = calculer_features_client(client_id)

    if df_row is None:
        return jsonify({'error': 'Client introuvable ou sans historique'}), 404

    proba = model.predict_proba(df_row)[0][1]  # probabilité de churn (classe 1)

    if proba >= 0.6:
        niveau = 'eleve'
    elif proba >= 0.3:
        niveau = 'moyen'
    else:
        niveau = 'faible'

    return jsonify({
        'client_id': client_id,
        'probabilite_churn': round(float(proba), 3),
        'niveau_risque': niveau
    })


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    app.run(port=5000, debug=True)