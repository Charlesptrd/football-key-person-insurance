"""
Intégration de l'historique des transferts (transfer_history) dans la table joueur × demi-saison.

Pour chaque demi-saison [debut, fin] :
- Compteurs (partition exacte sans perte ni double comptage, y compris les mercatos du 01/01 et 01/07) :
  - nb_transferts_cumul, frais_transferts_cumul : mouvements STRICTEMENT avant `debut` (< debut) ;
  - nb_transferts_demi_saison : mouvements pendant [debut, fin] (debut <= transfer_date <= fin).
- Statut au début de la demi-saison (transfer_date <= debut, cohérent avec `team_id` dans demi_saisons.py) :
  - date_dernier_transfert, jours_depuis_dernier_transfert : ancienneté du dernier mouvement ;
  - dernier_type_transfert, en_pret_debut, dernier_frais_transfert : statut d'entrée dans la demi-saison.
"""

import numpy as np
import pandas as pd


COLONNES_TRANSFERTS = [
    "nb_transferts_cumul",
    "frais_transferts_cumul",
    "date_dernier_transfert",
    "jours_depuis_dernier_transfert",
    "dernier_type_transfert",
    "en_pret_debut",
    "dernier_frais_transfert",
    "nb_transferts_demi_saison",
]


def ajouter_historique_transferts(base, transfer_history):
    """Ajoute les variables de transferts à la table `base`."""
    res = base.drop(columns=COLONNES_TRANSFERTS, errors="ignore").copy()
    res["_idx"] = res.index

    t = transfer_history[["player_id", "transfer_date", "transfer_type", "transfer_fee"]].dropna(
        subset=["player_id", "transfer_date"]
    ).copy()
    t["transfer_date"] = t["transfer_date"].astype(res["debut"].dtype)
    # Même convention que demi_saisons._sejours_en_club : à date égale, la ligne la plus haute est la plus récente
    t["ordre"] = -np.arange(len(t))
    t = t.sort_values(["player_id", "transfer_date", "ordre"]).reset_index(drop=True)

    t["nb_transferts_cumul"] = t.groupby("player_id", sort=False).cumcount() + 1
    t["frais_transferts_cumul"] = t.groupby("player_id", sort=False)["transfer_fee"].cumsum()

    gauche = res[["_idx", "player_id", "debut"]].sort_values("debut")
    droite = t.sort_values(["transfer_date", "ordre"])

    # 1. Cumuls strictement antérieurs (< debut) : partition exacte avec [debut, fin]
    avant_debut = pd.merge_asof(
        gauche,
        droite[["player_id", "transfer_date", "nb_transferts_cumul", "frais_transferts_cumul"]],
        left_on="debut",
        right_on="transfer_date",
        by="player_id",
        direction="backward",
        allow_exact_matches=False,
    ).set_index("_idx")[["nb_transferts_cumul", "frais_transferts_cumul"]]

    # 2. Statut au début de la demi-saison (<= debut) : inclut les arrivées/prêts du 01/01 et 01/07
    statut_debut = pd.merge_asof(
        gauche,
        droite[["player_id", "transfer_date", "transfer_type", "transfer_fee"]],
        left_on="debut",
        right_on="transfer_date",
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    ).set_index("_idx")[["transfer_date", "transfer_type", "transfer_fee"]].rename(
        columns={
            "transfer_date": "date_dernier_transfert",
            "transfer_type": "dernier_type_transfert",
            "transfer_fee": "dernier_frais_transfert",
        }
    )

    res = res.join(avant_debut, on="_idx").join(statut_debut, on="_idx")

    # 3. Mouvements pendant la demi-saison [debut, fin] (inclut 1er janvier et 1er juillet)
    paires = res[["_idx", "player_id", "debut", "fin"]].merge(
        t[["player_id", "transfer_date"]], on="player_id", how="inner"
    )
    dans_fenetre = paires.loc[(paires["transfer_date"] >= paires["debut"]) & (paires["transfer_date"] <= paires["fin"])]
    nb_ds = dans_fenetre.groupby("_idx").size()
    res["nb_transferts_demi_saison"] = res["_idx"].map(nb_ds).fillna(0).astype(int)
    res = res.drop(columns="_idx")

    res["nb_transferts_cumul"] = res["nb_transferts_cumul"].fillna(0).astype(int)
    res["frais_transferts_cumul"] = res["frais_transferts_cumul"].fillna(0).astype("Int64")
    res["dernier_frais_transfert"] = res["dernier_frais_transfert"].astype("Int64")
    res["jours_depuis_dernier_transfert"] = (res["debut"] - res["date_dernier_transfert"]).dt.days.astype("Int64")
    res["en_pret_debut"] = res["dernier_type_transfert"].eq("Loan").fillna(False).astype(bool)
    res["dernier_type_transfert"] = res["dernier_type_transfert"].astype("category")

    colonnes_ordre = [c for c in COLONNES_TRANSFERTS if c in res.columns]
    autres = [c for c in res.columns if c not in colonnes_ordre]
    res = res[autres + colonnes_ordre]

    assert len(res) == len(base)
    assert res["date_dernier_transfert"].dropna().le(res.loc[res["date_dernier_transfert"].notna(), "debut"]).all()
    assert res["jours_depuis_dernier_transfert"].dropna().ge(0).all()
    assert res["nb_transferts_cumul"].ge(0).all()
    assert res["nb_transferts_demi_saison"].ge(0).all()
    return res.reset_index(drop=True)
