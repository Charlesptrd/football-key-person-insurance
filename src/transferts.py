"""
Intégration de l'historique des transferts (transfer_history) dans la table joueur × demi-saison.

Pour chaque demi-saison [debut, fin], les variables pré-début reposent uniquement
sur les transferts datés au plus tard à `debut` (<= debut) :
- nb_transferts_cumul, frais_transferts_cumul : historique cumulé jusqu'à `debut` ;
- date_dernier_transfert, jours_depuis_dernier_transfert : ancienneté du dernier mouvement ;
- dernier_type_transfert, en_pret_debut, dernier_frais_transfert : statut au début de la demi-saison ;
- nb_transferts_demi_saison : nombre de mouvements strictement dans (debut, fin].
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
    au_debut = pd.merge_asof(
        gauche,
        droite[
            [
                "player_id",
                "transfer_date",
                "transfer_type",
                "transfer_fee",
                "nb_transferts_cumul",
                "frais_transferts_cumul",
            ]
        ],
        left_on="debut",
        right_on="transfer_date",
        by="player_id",
        direction="backward",
    ).set_index("_idx")[
        [
            "nb_transferts_cumul",
            "frais_transferts_cumul",
            "transfer_date",
            "transfer_type",
            "transfer_fee",
        ]
    ].rename(
        columns={
            "transfer_date": "date_dernier_transfert",
            "transfer_type": "dernier_type_transfert",
            "transfer_fee": "dernier_frais_transfert",
        }
    )

    res = res.join(au_debut, on="_idx")

    # Mouvements strictement pendant la demi-saison (debut, fin]
    paires = res[["_idx", "player_id", "debut", "fin"]].merge(
        t[["player_id", "transfer_date"]], on="player_id", how="inner"
    )
    dans_fenetre = paires.loc[(paires["transfer_date"] > paires["debut"]) & (paires["transfer_date"] <= paires["fin"])]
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
