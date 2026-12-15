"""
Plan de la base de données (tables nettoyées + table finale) en page HTML autonome.

Les chiffres sont calculés par le code (aucun chiffre écrit à la main) : lignes, colonnes,
valeurs manquantes, doublons, unicité des clés, couverture des liens entre tables,
statistiques et documentation complète de la table `base`.

Utilisation dans 02_merge.ipynb, après la construction de `base` :

    from src.plan_base import generer_plan_base
    generer_plan_base(etude, base, "../docs/plan_base.html")

Le fichier HTML est autonome (aucune dépendance externe) : à ouvrir dans un navigateur.
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

# Clé primaire attendue de chaque table (None : pas de clé naturelle, on ne contrôle que les doublons stricts)
CLES = {
    "player_profiles": ["player_id"],
    "team_details": ["club_id"],
    "player_performances": ["player_id", "season_name", "competition_id", "team_id"],
    "player_market_value": ["player_id", "date_valeur"],
    "player_teammates_played_with": ["player_id", "teammate_player_id"],
    "perimetre": ["player_id", "season_name", "team_id", "competition_id"],
    "base": ["player_id", "debut"],
}

# Ce que représente une ligne (uniquement quand c'est certain)
GRAIN = {
    "player_profiles": "un joueur",
    "team_details": "un club",
    "player_performances": "un joueur × saison × compétition × club",
    "player_market_value": "un joueur × date de relevé",
    "player_teammates_played_with": "un joueur × coéquipier",
    "transfer_history": "un transfert",
    "player_injuries": "une blessure",
    "perimetre": "un joueur × saison × club × compétition (15 championnats)",
    "base": "un joueur × demi-saison",
}

GROUPES = {
    "player_profiles": "joueur", "player_performances": "joueur", "player_injuries": "joueur",
    "player_market_value": "joueur", "transfer_history": "joueur",
    "player_national_performances": "joueur", "player_teammates_played_with": "joueur",
    "team_details": "club", "team_competitions_seasons": "club",
    "perimetre": "derivee", "base": "derivee",
}

# (table enfant, colonnes enfant, table parent, colonnes parent)
LIENS = [
    ("player_performances", ["player_id"], "player_profiles", ["player_id"]),
    ("player_injuries", ["player_id"], "player_profiles", ["player_id"]),
    ("player_market_value", ["player_id"], "player_profiles", ["player_id"]),
    ("transfer_history", ["player_id"], "player_profiles", ["player_id"]),
    ("player_national_performances", ["player_id"], "player_profiles", ["player_id"]),
    ("player_teammates_played_with", ["player_id"], "player_profiles", ["player_id"]),
    ("player_teammates_played_with", ["teammate_player_id"], "player_profiles", ["player_id"]),
    ("perimetre", ["player_id"], "player_profiles", ["player_id"]),
    ("perimetre", ["player_id", "season_name", "team_id", "competition_id"], "player_performances", ["player_id", "season_name", "team_id", "competition_id"]),
    ("player_performances", ["player_id", "season_name"], "perimetre", ["player_id", "season_name"]),
    ("player_market_value", ["player_id"], "perimetre", ["player_id"]),
    ("transfer_history", ["player_id"], "perimetre", ["player_id"]),
    ("player_performances", ["team_id"], "team_details", ["club_id"]),
    ("transfer_history", ["from_team_id"], "team_details", ["club_id"]),
    ("transfer_history", ["to_team_id"], "team_details", ["club_id"]),
    # player_national_performances.team_id retiré : 0 % de correspondance avec team_details, car ce
    # sont vraisemblablement des identifiants de sélections nationales et non de clubs.
    ("team_competitions_seasons", ["club_id"], "team_details", ["club_id"]),
    ("perimetre", ["team_id"], "team_details", ["club_id"]),
    ("base", ["player_id"], "player_profiles", ["player_id"]),
    ("base", ["team_id"], "team_details", ["club_id"]),
    ("base", ["player_id", "season_name"], "player_performances", ["player_id", "season_name"]),
    ("base", ["player_id", "date_valeur_debut"], "player_market_value", ["player_id", "date_valeur"]),
    ("base", ["player_id", "date_dernier_transfert"], "transfer_history", ["player_id", "transfer_date"]),
    ("player_injuries", ["player_id", "debut_demi_saison"], "base", ["player_id", "debut"]),
]


# =============================================================================
# Documentation structurée de la table `base` (pour l'onglet dédié)
# =============================================================================

BLOCS_BASE = [
    {
        "id": "demi_saisons",
        "titre": "Identification, club & exposition",
        "module": "src/demi_saisons.py",
        "tables_source": "perimetre, transfer_history, player_profiles, team_details",
        "rattachement": "Squelette joueur × demi-saison (1er janv.–30 juin et 1er juil.–31 déc.) généré depuis perimetre, filtré à partir du 01/01/2008.",
        "horizon": "Clé / contexte",
        "note": "Clé primaire unique (player_id, debut). Club principal = club où le joueur a passé le plus de jours pendant la demi-saison. Poste unique sur la carrière (dernier poste connu).",
    },
    {
        "id": "performances",
        "titre": "Performances de la saison",
        "module": "src/performances.py",
        "tables_source": "player_performances",
        "rattachement": "Jointure gauche many_to_one sur (player_id, season_name), toutes compétitions confondues (championnat + coupes).",
        "horizon": "Saison entière",
        "note": "Attention à l'horizon temporel : ces statistiques couvrent toute la saison (pas découpées par demi-saison). À décaler d'une saison (lag) si utilisées comme explicatives en modélisation.",
    },
    {
        "id": "blessures_hist",
        "titre": "Historique de blessures passé",
        "module": "src/blessures.py",
        "tables_source": "player_injuries",
        "rattachement": "Par joueur : blessures physiques commencées strictement avant `debut` (debut_blessure < debut, depuis le 01/01/2008).",
        "horizon": "Pré-début",
        "note": "Zéro fuite d'information : maladies et motifs non médicaux exclus ; jours des blessures en cours coupés à la veille de `debut` et dédupliqués en cas de chevauchement. Limite source : plafond Transfermarkt à 15 blessures/joueur.",
    },
    {
        "id": "blessures_ds",
        "titre": "Blessures de la demi-saison",
        "module": "src/blessures.py",
        "tables_source": "player_injuries",
        "rattachement": "Par joueur : blessures physiques entrées pendant la demi-saison (debut <= debut_blessure <= fin, règle par date d'entrée).",
        "horizon": "Pendant",
        "note": "Strictement disjoint de l'historique passé. Une blessure à cheval sur plusieurs demi-saisons est rattachée en entier à sa demi-saison d'entrée (validé). Sert de base à la cible de Phase 2.",
    },
    {
        "id": "valeurs",
        "titre": "Valeurs marchandes",
        "module": "src/valeurs.py",
        "tables_source": "player_market_value",
        "rattachement": "merge_asof backward par player_id : dernier relevé <= debut (début) et <= fin (fin) ; relevés dans (debut, fin] pour nb_maj_valeur.",
        "horizon": "Pré-début / Fin",
        "note": "valeur_debut et valeur_max_passee sont sans fuite (<= debut). valeur_fin et variation_valeur servent à mesurer la perte de valeur marchande en Phase 3.",
    },
    {
        "id": "transferts",
        "titre": "Historique des transferts",
        "module": "src/transferts.py",
        "tables_source": "transfer_history",
        "rattachement": "Cumuls strictement avant debut (< debut) ; mouvements sur [debut, fin] (inclut 01/01 et 01/07) ; statut au début sur transfer_date <= debut.",
        "horizon": "Pré-début / Pendant",
        "note": "À date égale, la ligne la plus haute de transfer_history est retenue comme la plus récente (même convention que demi_saisons.py).",
    },
]


def _doc_colonnes_base():
    """Retourne le dictionnaire {nom_colonne: (bloc, horizon, source_table, rattachement, construction)}."""
    doc = {
        # --- 1. Identification, club & exposition (demi_saisons.py) ---
        "player_id": ("demi_saisons", "Clé / contexte", "perimetre / player_profiles",
                      "Clé primaire (avec debut) ; lien vers player_profiles.player_id.",
                      "Identifiant unique Transfermarkt du joueur."),
        "season_name": ("demi_saisons", "Clé / contexte", "perimetre",
                        "Déduit de `debut` et du calendrier du club principal.",
                        "Nom de la saison : '23/24' en Europe/Arabie saoudite, '2024' en MLS."),
        "moitie": ("demi_saisons", "Clé / contexte", "demi_saisons",
                   "Calculé depuis le mois de `debut` selon le calendrier (à cheval ou civil).",
                   "1 = première moitié de saison (juil.–déc. en Europe, janv.–juin en MLS), 2 = seconde moitié."),
        "debut": ("demi_saisons", "Clé / contexte", "demi_saisons",
                  "Clé primaire (avec player_id) ; borne inférieure de la demi-saison.",
                  "Date de début de la demi-saison (1er janvier ou 1er juillet, >= 2008-01-01)."),
        "fin": ("demi_saisons", "Clé / contexte", "demi_saisons",
                "debut + 6 mois - 1 jour.",
                "Date de fin de la demi-saison (30 juin ou 31 décembre)."),
        "team_id": ("demi_saisons", "Clé / contexte", "transfer_history / perimetre",
                    "Club où le joueur passe le plus de jours sur [debut, fin] ; lien vers team_details.club_id.",
                    "Identifiant du club principal du joueur sur la demi-saison."),
        "club_name": ("demi_saisons", "Clé / contexte", "team_details / performances / transferts",
                      "Mapping de team_id (priorité : team_details, puis performances, puis transferts).",
                      "Nom nettoyé du club principal."),
        "jours_club_principal": ("demi_saisons", "Pendant", "transfer_history",
                                 "Intersection des séjours en club avec [debut, fin].",
                                 "Nombre de jours passés dans le club principal pendant la demi-saison."),
        "nb_clubs": ("demi_saisons", "Pendant", "transfer_history",
                     "Nombre de séjours distincts chevauchant [debut, fin] (1 par défaut sans transfert).",
                     "Nombre de clubs différents occupés pendant la demi-saison."),
        "competition_id": ("demi_saisons", "Clé / contexte", "perimetre",
                           "Championnat du couple (team_id, season_name) dans perimetre (mode des joueurs du club).",
                           "Code Transfermarkt du championnat (GB1, FR1, MLS1…), vide si hors des 15 ligues."),
        "championnat": ("demi_saisons", "Clé / contexte", "features.CHAMPIONNATS_AVEC_D2",
                        "Mapping de competition_id.",
                        "Libellé lisible du championnat étudié (vide si hors périmètre)."),
        "dans_perimetre": ("demi_saisons", "Clé / contexte", "perimetre",
                           "competition_id.notna().",
                           "True si le club principal évolue dans l'un des 15 championnats étudiés sur cette demi-saison."),
        "age_debut": ("demi_saisons", "Pré-début", "player_profiles",
                      "Jointure sur player_id avec player_profiles.date_of_birth.",
                      "Âge du joueur en années révolues exactement à la date `debut`."),
        "main_position": ("demi_saisons", "Clé / contexte", "player_profiles",
                          "Jointure sur player_id.",
                          "Poste général (Attack, Midfield, Defender, Goalkeeper) — dernier poste connu."),
        "sub_position": ("demi_saisons", "Clé / contexte", "player_profiles",
                         "Jointure sur player_id.",
                         "Poste détaillé (Centre-Back, Right Winger, etc.) — dernier poste connu."),
        "part_observee": ("demi_saisons", "Clé / contexte", "demi_saisons",
                          "Part de [debut, fin] antérieure à DATE_EXTRACTION (2025-09-12).",
                          "Fraction observée de la demi-saison (1 = complète, ~0,40 fin 2025, 0 en 2026)."),

        # --- 2. Performances de la saison (performances.py) ---
        "nb_in_group": ("performances", "Saison entière", "player_performances",
                        "Somme par (player_id, season_name) toutes compétitions.",
                        "Nombre de matchs où le joueur figure sur la feuille de match durant la saison."),
        "nb_on_pitch": ("performances", "Saison entière", "player_performances",
                        "Somme par (player_id, season_name) toutes compétitions.",
                        "Nombre de matchs joués (entrées sur le terrain) durant la saison."),
        "goals": ("performances", "Saison entière", "player_performances",
                  "Somme par (player_id, season_name) toutes compétitions.",
                  "Total de buts marqués sur la saison (manquant chez la plupart des gardiens)."),
        "assists": ("performances", "Saison entière", "player_performances",
                    "Somme par (player_id, season_name) toutes compétitions.",
                    "Total de passes décisives sur la saison."),
        "own_goals": ("performances", "Saison entière", "player_performances",
                      "Somme par (player_id, season_name) toutes compétitions.",
                      "Total de buts contre son camp sur la saison."),
        "subed_in": ("performances", "Saison entière", "player_performances",
                     "Somme par (player_id, season_name) toutes compétitions.",
                     "Nombre d'entrées en jeu en cours de match sur la saison."),
        "subed_out": ("performances", "Saison entière", "player_performances",
                      "Somme par (player_id, season_name) toutes compétitions.",
                      "Nombre de sorties en cours de match sur la saison."),
        "yellow_cards": ("performances", "Saison entière", "player_performances",
                         "Somme par (player_id, season_name) toutes compétitions.",
                         "Total de cartons jaunes sur la saison."),
        "second_yellow_cards": ("performances", "Saison entière", "player_performances",
                                "Somme par (player_id, season_name) toutes compétitions.",
                                "Total d'expulsions après second carton jaune sur la saison."),
        "direct_red_cards": ("performances", "Saison entière", "player_performances",
                             "Somme par (player_id, season_name) toutes compétitions.",
                             "Total de cartons rouges directs sur la saison."),
        "penalty_goals": ("performances", "Saison entière", "player_performances",
                          "Somme par (player_id, season_name) toutes compétitions.",
                          "Total de buts inscrits sur penalty sur la saison."),
        "goals_conceded": ("performances", "Saison entière", "player_performances",
                           "Somme par (player_id, season_name) toutes compétitions.",
                           "Buts encaissés sur la saison (renseigné surtout pour les gardiens ; -1 nettoyé en NaN)."),
        "clean_sheets": ("performances", "Saison entière", "player_performances",
                         "Somme par (player_id, season_name) toutes compétitions.",
                         "Matchs sans encaisser de but sur la saison (renseigné pour les gardiens)."),
        "nb_competitions": ("performances", "Saison entière", "player_performances",
                            "nunique(competition_id) par (player_id, season_name).",
                            "Nombre de compétitions distinctes disputées sur la saison (ligue, coupes, Europe)."),
        "nb_clubs_saison": ("performances", "Saison entière", "player_performances",
                            "nunique(team_id) par (player_id, season_name) (renommé depuis nb_clubs).",
                            "Nombre de clubs distincts avec lesquels le joueur apparaît dans les stats de la saison."),
        "nb_titularisations": ("performances", "Saison entière", "player_performances",
                               "Calculé sur les agrégats de la saison.",
                               "max(0, nb_on_pitch - subed_in) : nombre estimé de matchs démarrés titulaire."),
        "nb_matchs_complets": ("performances", "Saison entière", "player_performances",
                               "Calculé sur les agrégats de la saison.",
                               "nb_titularisations - min(subed_out, nb_titularisations) : matchs joués en entier."),
        "part_titulaire": ("performances", "Saison entière", "player_performances",
                           "Calculé sur les agrégats de la saison.",
                           "nb_titularisations / nb_on_pitch (vide si nb_on_pitch = 0)."),
        "minutes_estimees": ("performances", "Saison entière", "player_performances",
                             "Reconstitué (la colonne minutes_played brute contenant min/but pour les joueurs de champ).",
                             "90 × matchs complets + 65 × titulaires remplacés + 25 × entrées en jeu."),

        # --- 3. Historique de blessures passé (blessures.py) ---
        "nb_blessures_cumul": ("blessures_hist", "Pré-début", "player_injuries",
                               "Blessures physiques du joueur avec 2008-01-01 <= debut_blessure < debut.",
                               "Nombre cumulé de blessures physiques passées (hors Maladie / Non médical, 1 ligne = 1 blessure)."),
        "jours_absence_cumul": ("blessures_hist", "Pré-début", "player_injuries",
                                "Intervalles fusionnés par joueur, tronqués à debut - 1 jour.",
                                "Jours calendaires distincts d'absence cumulés avant `debut` (sans double comptage sur chevauchements)."),
        "nb_blessures_12m": ("blessures_hist", "Pré-début", "player_injuries",
                             "Blessures physiques avec debut - 1 an <= debut_blessure < debut.",
                             "Nombre de blessures physiques commencées dans les 12 mois précédant `debut`."),
        "blesse_au_debut": ("blessures_hist", "Pré-début", "player_injuries",
                            "Existe une blessure physique avec debut_blessure < debut <= fin_blessure.",
                            "True si le joueur est encore indisponible à la date `debut`."),
        "jours_depuis_derniere": ("blessures_hist", "Pré-début", "player_injuries",
                                  "debut - max(fin_blessure) sur les blessures passées (0 si blesse_au_debut).",
                                  "Jours écoulés depuis la fin de la dernière blessure (<NA> si aucune blessure passée)."),

        # --- 4. Blessures de la demi-saison (blessures.py) ---
        "nb_blessures_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                     "Blessures physiques avec debut <= debut_blessure <= fin (date d'entrée).",
                                     "Nombre de blessures physiques commencées pendant la demi-saison (0 si aucune)."),
        "a_eu_blessure_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                      "nb_blessures_demi_saison > 0.",
                                      "Indicateur binaire : True si le joueur subit au moins une blessure physique sur la demi-saison."),
        "jours_blessures_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                        "Intervalles fusionnés par demi-saison sur les blessures entrées dans [debut, fin] (durée totale conservée).",
                                        "Jours calendaires distincts d'indisponibilité associés aux blessures commencées sur la demi-saison (sans double comptage si chevauchement)."),
        "duree_max_blessure_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                           "max(days_missed) des blessures entrées dans [debut, fin] (0 si aucune).",
                                           "Durée de la plus longue blessure commencée sur la demi-saison (base des seuils de gravité)."),
        "matchs_manques_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                       "Somme de games_missed des blessures entrées dans [debut, fin].",
                                       "Total de matchs manqués associés aux blessures commencées sur la demi-saison."),
        "a_eu_blessure_en_cours_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                               "any(blessure_en_cours) sur les blessures entrées dans [debut, fin].",
                                               "True si au moins une blessure de la demi-saison est encore en cours à l'extraction (censure à droite)."),
        "categorie_blessure_principale_demi_saison": ("blessures_ds", "Pendant", "player_injuries",
                                                      "injury_category de la blessure de durée max entrée dans [debut, fin].",
                                                      "Catégorie de la blessure la plus longue de la demi-saison (<NA> si aucune)."),

        # --- 5. Valeurs marchandes (valeurs.py) ---
        "valeur_debut": ("valeurs", "Pré-début", "player_market_value",
                         "merge_asof backward par player_id : dernier relevé avec date_valeur <= debut.",
                         "Dernière valeur marchande connue (en €) au début de la demi-saison."),
        "date_valeur_debut": ("valeurs", "Pré-début", "player_market_value",
                              "Date du relevé retenu pour valeur_debut ; lien vers player_market_value.",
                              "Date de la dernière évaluation connue au plus tard à `debut`."),
        "jours_depuis_valeur_debut": ("valeurs", "Pré-début", "player_market_value",
                                      "debut - date_valeur_debut.",
                                      "Ancienneté en jours de l'évaluation `valeur_debut` (mesure la fraîcheur de la cote)."),
        "valeur_max_passee": ("valeurs", "Pré-début", "player_market_value",
                              "cummax(value) par player_id joint par merge_asof sur date_valeur <= debut.",
                              "Plus haute valeur marchande atteinte par le joueur jusqu'à `debut`."),
        "valeur_fin": ("valeurs", "Pendant", "player_market_value",
                       "merge_asof backward par player_id : dernier relevé avec date_valeur <= fin.",
                       "Dernière valeur marchande connue (en €) à la fin de la demi-saison."),
        "date_valeur_fin": ("valeurs", "Pendant", "player_market_value",
                            "Date du relevé retenu pour valeur_fin.",
                            "Date de la dernière évaluation connue au plus tard à `fin`."),
        "nb_maj_valeur": ("valeurs", "Pendant", "player_market_value",
                          "Nombre de relevés du joueur dans l'intervalle (debut, fin].",
                          "Nombre de mises à jour de valeur marchande survenues pendant la demi-saison."),
        "variation_valeur": ("valeurs", "Pendant", "player_market_value",
                             "valeur_fin - valeur_debut.",
                             "Variation absolue (en €) de la valeur marchande sur la demi-saison."),
        "variation_valeur_pct": ("valeurs", "Pendant", "player_market_value",
                                 "(valeur_fin - valeur_debut) / valeur_debut (si valeur_debut > 0).",
                                 "Variation relative de la valeur marchande sur la demi-saison (cible potentielle Phase 3)."),

        # --- 6. Historique des transferts (transferts.py) ---
        "nb_transferts_cumul": ("transferts", "Pré-début", "transfer_history",
                                "cumcount() par player_id joint par merge_asof sur transfer_date < debut.",
                                "Nombre cumulé de transferts/mouvements effectués strictement avant `debut` (partition exacte avec nb_transferts_demi_saison)."),
        "frais_transferts_cumul": ("transferts", "Pré-début", "transfer_history",
                                   "cumsum(transfer_fee) par player_id joint sur transfer_date < debut.",
                                   "Montant cumulé des indemnités de transfert (en €) payées strictement avant `debut`."),
        "date_dernier_transfert": ("transferts", "Pré-début", "transfer_history",
                                   "Dernière transfer_date <= debut ; lien vers transfer_history.",
                                   "Date du dernier mouvement du joueur avant ou à `debut` (inclut les arrivées du 01/01 et 01/07)."),
        "jours_depuis_dernier_transfert": ("transferts", "Pré-début", "transfer_history",
                                           "debut - date_dernier_transfert.",
                                           "Ancienneté en jours dans le club/statut actuel au début de la demi-saison (0 si arrivé le jour de `debut`)."),
        "dernier_type_transfert": ("transferts", "Pré-début", "transfer_history",
                                   "transfer_type du dernier mouvement <= debut.",
                                   "Nature du dernier transfert (Transfer, Loan, Return from loan, Draft)."),
        "en_pret_debut": ("transferts", "Pré-début", "transfer_history",
                          "dernier_type_transfert == 'Loan' (sur transfer_date <= debut).",
                          "True si le joueur démarre la demi-saison sous statut de prêt (inclut les prêts du 01/01 et 01/07)."),
        "dernier_frais_transfert": ("transferts", "Pré-début", "transfer_history",
                                    "transfer_fee du dernier mouvement <= debut.",
                                    "Indemnité du dernier transfert connu (en €)."),
        "nb_transferts_demi_saison": ("transferts", "Pendant", "transfer_history",
                                      "Nombre de mouvements du joueur dans [debut, fin] (inclut 01/01 et 01/07).",
                                      "Nombre de transferts ou prêts survenus pendant la demi-saison (partition exacte avec nb_transferts_cumul)."),
    }

    from .blessures import NOMS_COURTS_CATEGORIES
    for cat_lib, nom_court in NOMS_COURTS_CATEGORIES.items():
        doc[f"nb_{nom_court}_cumul"] = (
            "blessures_hist",
            "Pré-début",
            "player_injuries",
            "Sous-compteur de nb_blessures_cumul (2008-01-01 <= debut_blessure < debut).",
            f"Nombre cumulé de blessures passées de catégorie « {cat_lib} » avant `debut`.",
        )
    return doc


def _format_num(v):
    """Formate un nombre de façon compacte pour l'aperçu statistique."""
    if pd.isna(v):
        return "–"
    av = abs(float(v))
    if av >= 1e9:
        return f"{v / 1e9:.2f} Md"
    if av >= 1e6:
        return f"{v / 1e6:.1f} M"
    if av >= 1e4:
        return f"{v / 1e3:.1f} k"
    if float(v).is_integer():
        return f"{int(v):,}".replace(",", " ")
    return f"{v:.2f}"


def _apercu_colonne(s):
    """Résumé chiffré calculé automatiquement selon le type de la colonne."""
    non_null = s.dropna()
    if non_null.empty:
        return "toutes manquantes"
    if pd.api.types.is_bool_dtype(s):
        return f"True : {non_null.mean() * 100:.1f} %"
    if pd.api.types.is_datetime64_any_dtype(s):
        return f"{non_null.min().strftime('%Y-%m-%d')} → {non_null.max().strftime('%Y-%m-%d')}"
    if pd.api.types.is_numeric_dtype(s):
        return f"min {_format_num(non_null.min())} · méd {_format_num(non_null.median())} · max {_format_num(non_null.max())}"
    top = non_null.astype(str).value_counts().head(3)
    tot = len(non_null)
    return ", ".join(f"{k} ({v / tot * 100:.0f}%)" for k, v in top.items())


def _stats_table(nom, df, cle, sources_colonnes=None):
    n = len(df)
    sources_colonnes = sources_colonnes or {}
    colonnes = []
    for c in df.columns:
        s = df[c]
        manq = int(s.isna().sum())
        colonnes.append({
            "nom": str(c), "type": str(s.dtype),
            "manquants": manq, "manquants_pct": round(manq / n * 100, 2) if n else 0.0,
            "uniques": int(s.nunique(dropna=True)),
            "source": sources_colonnes.get(c),
        })
    cle_ok = [c for c in (cle or []) if c in df.columns]
    return {
        "nom": nom, "lignes": n, "nb_colonnes": df.shape[1],
        "groupe": GROUPES.get(nom, "joueur"),
        "grain": GRAIN.get(nom),
        "cle": cle_ok if cle and len(cle_ok) == len(cle) else None,
        "doublons_stricts": int(df.duplicated().sum()),
        "doublons_cle": int(df.duplicated(cle_ok).sum()) if cle and len(cle_ok) == len(cle) else None,
        "colonnes": colonnes,
    }


def _couverture(enfant, cols_e, parent, cols_p):
    """% de lignes de l'enfant dont la valeur existe chez le parent, et % de clés parent utilisées."""
    e = enfant[cols_e].dropna().astype(object)
    p = parent[cols_p].dropna().astype(object)
    if len(cols_e) == 1:
        ke, kp = pd.Index(e.iloc[:, 0]), pd.Index(p.iloc[:, 0])
    else:
        ke, kp = pd.MultiIndex.from_frame(e), pd.MultiIndex.from_frame(p)
    ok = ke.isin(kp)
    ke_u, kp_u = ke.unique(), kp.unique()
    return {
        "lignes_avec_parent_pct": round(float(ok.mean()) * 100, 2) if len(ok) else None,
        "lignes_orphelines": int((~ok).sum()),
        "parents_utilises_pct": round(float(kp_u.isin(ke_u).mean()) * 100, 2) if len(kp_u) else None,
        "lignes_enfant_non_nulles": len(ke),
    }


def _sources_colonnes_base(etude, colonnes_perf=None):
    sources = {}
    if colonnes_perf is None:
        from .performances import agreger_performances
        colonnes_perf = set(agreger_performances(etude["player_performances"]).columns) - {"player_id", "season_name"}
        colonnes_perf |= {"nb_clubs_saison"}
    for c in colonnes_perf:
        sources[c] = "performances"

    from .valeurs import COLONNES_VALEURS
    for c in COLONNES_VALEURS:
        sources[c] = "valeurs"

    from .transferts import COLONNES_TRANSFERTS
    for c in COLONNES_TRANSFERTS:
        sources[c] = "transferts"

    from .blessures import NOMS_COURTS_CATEGORIES, COLONNES_BLESSURES_DEMI_SAISON
    cols_blessures = (
        ["nb_blessures_cumul", "jours_absence_cumul", "nb_blessures_12m",
         "jours_depuis_derniere", "blesse_au_debut"]
        + [f"nb_{nom}_cumul" for nom in NOMS_COURTS_CATEGORIES.values()]
    )
    for c in cols_blessures:
        sources[c] = "blessures (passé)"
    for c in COLONNES_BLESSURES_DEMI_SAISON:
        sources[c] = "blessures (demi-saison)"
    return sources


def _details_base(base):
    """Construit la fiche détaillée de la table `base` (blocs, variables, stats automatiques)."""
    n = len(base)
    doc = _doc_colonnes_base()
    variables = []
    for c in base.columns:
        s = base[c]
        manq = int(s.isna().sum())
        bloc, horizon, src_table, rattachement, construction = doc.get(
            c, ("autre", "Non classé", "–", "–", "Colonne non encore documentée dans plan_base.py.")
        )
        variables.append({
            "nom": str(c),
            "bloc": bloc,
            "horizon": horizon,
            "source_table": src_table,
            "rattachement": rattachement,
            "construction": construction,
            "type": str(s.dtype),
            "manquants": manq,
            "manquants_pct": round(manq / n * 100, 2) if n else 0.0,
            "uniques": int(s.nunique(dropna=True)),
            "apercu": _apercu_colonne(s),
        })

    # Statistiques agrégées par bloc
    blocs = []
    for b in BLOCS_BASE:
        vars_b = [v for v in variables if v["bloc"] == b["id"]]
        if not vars_b:
            continue
        manq_moy = round(sum(v["manquants_pct"] for v in vars_b) / len(vars_b), 1)
        blocs.append({**b, "nb_colonnes": len(vars_b), "manquants_moy_pct": manq_moy})

    autres = [v for v in variables if v["bloc"] == "autre"]
    if autres:
        blocs.append({
            "id": "autre", "titre": "Autres colonnes", "module": "–",
            "tables_source": "–", "rattachement": "–", "horizon": "Non classé",
            "note": "Colonnes présentes dans `base` mais pas encore documentées dans plan_base.py.",
            "nb_colonnes": len(autres),
            "manquants_moy_pct": round(sum(v["manquants_pct"] for v in autres) / len(autres), 1),
        })

    cle_ok = [c for c in CLES["base"] if c in base.columns]
    resume = {
        "lignes": n,
        "nb_colonnes": base.shape[1],
        "nb_joueurs": int(base["player_id"].nunique()) if "player_id" in base.columns else None,
        "date_min": base["debut"].min().strftime("%Y-%m-%d") if "debut" in base.columns and n else None,
        "date_max": base["debut"].max().strftime("%Y-%m-%d") if "debut" in base.columns and n else None,
        "cle": cle_ok,
        "doublons_cle": int(base.duplicated(cle_ok).sum()) if len(cle_ok) == len(CLES["base"]) else None,
        "doublons_stricts": int(base.duplicated().sum()),
        "pct_dans_perimetre": round(float(base["dans_perimetre"].mean()) * 100, 1) if "dans_perimetre" in base.columns and n else None,
        "pct_part_observee_1": round(float(base["part_observee"].eq(1).mean()) * 100, 1) if "part_observee" in base.columns and n else None,
    }
    return {"resume": resume, "blocs": blocs, "variables": variables}


def calculer_plan(etude, base, colonnes_perf=()):
    tables = {nom: df for nom, df in etude.items() if isinstance(df, pd.DataFrame)}
    tables["base"] = base
    nb_championnats = (int(tables["perimetre"]["competition_id"].nunique())
                       if "perimetre" in tables and "competition_id" in tables["perimetre"].columns else None)
    sources_base = colonnes_perf if isinstance(colonnes_perf, dict) else {c: "performances" for c in colonnes_perf}
    stats = [_stats_table(nom, df, CLES.get(nom), sources_base if nom == "base" else None)
             for nom, df in tables.items()]
    if nb_championnats is not None:
        for s in stats:
            if s["nom"] == "perimetre":
                s["grain"] = f"un joueur × saison × club × compétition ({nb_championnats} championnats)"
    liens, ignores = [], []
    for enf, ce, par, cp in LIENS:
        if enf in tables and par in tables and set(ce) <= set(tables[enf].columns) \
                and set(cp) <= set(tables[par].columns):
            liens.append({"enfant": enf, "cols_enfant": ce, "parent": par, "cols_parent": cp,
                          **_couverture(tables[enf], ce, tables[par], cp)})
        else:
            ignores.append(f"{enf}.{ce} -> {par}.{cp}")
    return {"genere_le": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "nb_championnats": nb_championnats,
            "tables": stats, "liens": liens, "liens_ignores": ignores,
            "detail_base": _details_base(base)}


def generer_plan_base(etude, base, chemin="plan_base.html", colonnes_perf=None):
    """Calcule les statistiques et écrit la page HTML. Renvoie le dictionnaire des statistiques."""
    sources_base = _sources_colonnes_base(etude, colonnes_perf)
    plan = calculer_plan(etude, base, sources_base)
    donnees = json.dumps(plan, ensure_ascii=False, default=str).replace("</", "<\\/")
    html = (Path(__file__).parent / "plan_base_template.html").read_text(encoding="utf-8")
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(html.replace("__DONNEES__", donnees), encoding="utf-8")
    if plan["liens_ignores"]:
        print("Liens ignorés (colonnes absentes) :", plan["liens_ignores"])
    print("Plan écrit :", chemin.resolve())
    return plan
