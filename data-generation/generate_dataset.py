import mysql.connector
import bcrypt
import random
import json
from datetime import datetime
from faker import Faker

fake = Faker('fr_FR')

# --- Configuration ---
NB_CLIENTS = 2000
NB_MOIS = 12
DB_CONFIG = {
    'host': '127.0.0.1',
    'user': 'root',
    'password': '',
    'database': 'smart_telecom',
}

GOUVERNORATS = ['Tunis', 'Sfax', 'Sousse', 'Kasserine', 'Kairouan', 'Bizerte', 'Gabès', 'Autre']
TYPES_ABONNEMENT = ['Prepaye', 'Postpaye']

# 4 profils de consommation différents (utile plus tard pour le clustering K-Means)
PROFILS = {
    'premium': {'poids': 0.15, 'data_moy': 25000, 'appel_moy': 400, 'sms_moy': 50, 'facture_moy': 90},
    'standard': {'poids': 0.45, 'data_moy': 8000, 'appel_moy': 150, 'sms_moy': 30, 'facture_moy': 35},
    'gros_conso_internet': {'poids': 0.20, 'data_moy': 40000, 'appel_moy': 60, 'sms_moy': 10, 'facture_moy': 60},
    'faible_activite': {'poids': 0.20, 'data_moy': 1500, 'appel_moy': 30, 'sms_moy': 5, 'facture_moy': 15},
}

def choisir_profil():
    r = random.random()
    cumul = 0
    for nom, p in PROFILS.items():
        cumul += p['poids']
        if r <= cumul:
            return nom, p
    return 'standard', PROFILS['standard']

def generer_mois(n=12):
    """Retourne une liste de n mois au format AAAA-MM, en remontant depuis le mois actuel."""
    mois_liste = []
    annee, mois = 2026, 7
    for _ in range(n):
        mois_liste.append(f"{annee}-{mois:02d}")
        mois -= 1
        if mois == 0:
            mois = 12
            annee -= 1
    return list(reversed(mois_liste))

def hash_password(plain):
    return bcrypt.hashpw(plain.encode('utf-8'), bcrypt.gensalt(rounds=13)).decode('utf-8')

def main():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    mots_de_passe_hash = hash_password('Test1234!')
    mois_liste = generer_mois(NB_MOIS)

    print(f"Génération de {NB_CLIENTS} clients avec {NB_MOIS} mois d'historique chacun...")

    for i in range(NB_CLIENTS):
        # --- Décide si ce client aura un profil "à risque de churn" ---
        # 20% des clients auront un pattern de désengagement (baisse conso + factures impayées)
        est_a_risque = random.random() < 0.20

        profil_nom, profil = choisir_profil()

        # --- Création du User ---
        email = fake.unique.email()
        roles = json.dumps(['ROLE_CLIENT'])
        cursor.execute(
            "INSERT INTO user (email, roles, password) VALUES (%s, %s, %s)",
            (email, roles, mots_de_passe_hash)
        )
        user_id = cursor.lastrowid

        # --- Création du Client ---
        nom = fake.last_name()
        prenom = fake.first_name()
        telephone = f"2{random.randint(1000000, 9999999)}"
        gouvernorat = random.choice(GOUVERNORATS)
        type_abo = random.choice(TYPES_ABONNEMENT)
        date_inscription = fake.date_time_between(start_date='-2y', end_date='-1y')

        cursor.execute(
            """INSERT INTO client (user_id, nom, prenom, telephone, gouvernorat, type_abonnement, date_inscription)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (user_id, nom, prenom, telephone, gouvernorat, type_abo, date_inscription)
        )
        client_id = cursor.lastrowid

        # --- Génération de 12 mois de consommation ---
        facteur_declin = 1.0
        for idx, mois in enumerate(mois_liste):
            if est_a_risque and idx >= NB_MOIS - 4:
                # Les 4 derniers mois : déclin progressif de la consommation
                facteur_declin *= random.uniform(0.55, 0.75)
            else:
                facteur_declin = random.uniform(0.9, 1.1)

            data_mo = max(0, int(profil['data_moy'] * facteur_declin * random.uniform(0.85, 1.15)))
            minutes_appel = max(0, int(profil['appel_moy'] * facteur_declin * random.uniform(0.8, 1.2)))
            sms_count = max(0, int(profil['sms_moy'] * facteur_declin * random.uniform(0.8, 1.2)))
            montant_facture = round(profil['facture_moy'] * random.uniform(0.9, 1.1), 2)

            # Les clients à risque ont plus de chances de ne pas payer leur facture en fin de période
            if est_a_risque and idx >= NB_MOIS - 3:
                facture_payee = random.random() > 0.5
            else:
                facture_payee = random.random() > 0.05

            cursor.execute(
                """INSERT INTO consommation (client_id, mois, data_mo, minutes_appel, sms_count, montant_facture, facture_payee)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (client_id, mois, data_mo, minutes_appel, sms_count, montant_facture, facture_payee)
            )

        if (i + 1) % 200 == 0:
            conn.commit()
            print(f"{i + 1}/{NB_CLIENTS} clients générés...")

    conn.commit()
    cursor.close()
    conn.close()
    print("Génération terminée avec succès.")

if __name__ == '__main__':
    main()