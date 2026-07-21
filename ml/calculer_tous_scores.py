import joblib
import pandas as pd
import mysql.connector
from datetime import datetime

model = joblib.load('churn_model.pkl')
model_columns = joblib.load('churn_model_columns.pkl')

DB_CONFIG = {
    'host': '127.0.0.1',
    'user': 'root',
    'password': '',
    'database': 'smart_telecom',
}

def calculer_features_pour_tous(conn):
    df_conso = pd.read_sql("SELECT * FROM consommation ORDER BY client_id, mois ASC", conn)
    df_clients = pd.read_sql("SELECT id, gouvernorat, type_abonnement, date_inscription FROM client", conn)

    resultats = []

    for client_id, groupe in df_conso.groupby('client_id'):
        if len(groupe) < 3:
            continue  # pas assez d'historique pour calculer les features

        client_info = df_clients[df_clients['id'] == client_id]
        if client_info.empty:
            continue
        client_info = client_info.iloc[0]

        conso_data_moyenne = groupe['data_mo'].mean()
        conso_appel_moyenne = groupe['minutes_appel'].mean()
        conso_sms_moyenne = groupe['sms_count'].mean()
        facture_moyenne = groupe['montant_facture'].mean()
        nb_factures_impayees = (groupe['facture_payee'] == 0).sum()

        data_debut = groupe['data_mo'].iloc[:3].mean()
        data_fin = groupe['data_mo'].iloc[-3:].mean()
        appel_debut = groupe['minutes_appel'].iloc[:3].mean()
        appel_fin = groupe['minutes_appel'].iloc[-3:].mean()
        impayes_recents = (groupe['facture_payee'].iloc[-3:] == 0).sum()

        declin_data_pct = ((data_debut - data_fin) / data_debut * 100) if data_debut > 0 else 0
        declin_appel_pct = ((appel_debut - appel_fin) / appel_debut * 100) if appel_debut > 0 else 0

        date_inscription = pd.to_datetime(client_info['date_inscription'])
        anciennete_mois = ((pd.Timestamp.now() - date_inscription).days / 30)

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

        for col in model_columns:
            if col.startswith('gouvernorat_'):
                row[col] = 1 if col == f"gouvernorat_{client_info['gouvernorat']}" else 0
            elif col.startswith('type_abonnement_'):
                row[col] = 1 if col == f"type_abonnement_{client_info['type_abonnement']}" else 0

        resultats.append((client_id, row))

    return resultats


def main():
    conn = mysql.connector.connect(**DB_CONFIG)
    resultats = calculer_features_pour_tous(conn)

    print(f"Calcul des scores pour {len(resultats)} clients...")

    cursor = conn.cursor()
    maintenant = datetime.now()

    for client_id, row in resultats:
        df_row = pd.DataFrame([row]).reindex(columns=model_columns, fill_value=0)
        proba = model.predict_proba(df_row)[0][1]

        if proba >= 0.6:
            niveau = 'eleve'
        elif proba >= 0.3:
            niveau = 'moyen'
        else:
            niveau = 'faible'

        cursor.execute(
            """INSERT INTO resultats_ml (client_id, probabilite_churn, niveau_risque, date_calcul)
               VALUES (%s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
                   probabilite_churn = VALUES(probabilite_churn),
                   niveau_risque = VALUES(niveau_risque),
                   date_calcul = VALUES(date_calcul)""",
            (client_id, float(proba), niveau, maintenant)
        )

    conn.commit()
    cursor.close()
    conn.close()
    print("Terminé. Scores enregistrés dans la table resultats_ml.")


if __name__ == '__main__':
    main()