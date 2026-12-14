"""
Intégration des valeurs marchandes (player_market_value) dans la table joueur × demi-saison.

Pour chaque demi-saison [debut, fin] :
- valeur_debut / date_valeur_debut / jours_depuis_valeur_debut : dernière valeur connue
  à la date `debut` (<= debut, sans fuite d'information) ;
- valeur_max_passee : plus haute valeur atteinte par le joueur jusqu'à `debut` ;
- valeur_fin / date_valeur_fin : dernière valeur connue à la date `fin` (<= fin) ;
- nb_maj_valeur : nombre de relevés strictement dans (debut, fin] ;
- variation_valeur / variation_valeur_pct : évolution entre debut et fin.
"""

import pandas as pd


COLONNES_VALEURS = [
    "valeur_debut",
    "date_valeur_debut",
    "jours_depuis_valeur_debut",
    "valeur_max_passee",
    "valeur_fin",
    "date_valeur_fin",
    "nb_maj_valeur",
    "variation_valeur",
    "variation_valeur_pct",
]


def _dernier_releve_avant(base_idx, mv_trie, col_ref, mapping_cols):
    """Joint par merge_asof le dernier relevé <= col_ref pour chaque joueur."""
    gauche = base_idx[["_idx", "player_id", col_ref]].sort_values(col_ref)
    droite = mv_trie.sort_values("date_valeur")
    joint = pd.merge_asof(
        gauche,
        droite,
        left_on=col_ref,
        right_on="date_valeur",
        by="player_id",
        direction="backward",
    )
    return joint.set_index("_idx")[list(mapping_cols)].rename(columns=mapping_cols)


def ajouter_valeurs_marchandes(base, market_values):
    """Ajoute les indicateurs de valeur marchande à la table `base`."""
    res = base.drop(columns=COLONNES_VALEURS, errors="ignore").copy()
    res["_idx"] = res.index

    mv = market_values[["player_id", "date_valeur", "value"]].dropna(subset=["player_id", "date_valeur"]).copy()
    mv["date_valeur"] = mv["date_valeur"].astype(res["debut"].dtype)
    mv = mv.sort_values(["player_id", "date_valeur"]).reset_index(drop=True)
    mv["valeur_max_passee"] = mv.groupby("player_id")["value"].cummax()

    au_debut = _dernier_releve_avant(
        res,
        mv[["player_id", "date_valeur", "value", "valeur_max_passee"]],
        "debut",
        {
            "value": "valeur_debut",
            "date_valeur": "date_valeur_debut",
            "valeur_max_passee": "valeur_max_passee",
        },
    )
    a_la_fin = _dernier_releve_avant(
        res,
        mv[["player_id", "date_valeur", "value"]],
        "fin",
        {"value": "valeur_fin", "date_valeur": "date_valeur_fin"},
    )

    res = res.join(au_debut, on="_idx").join(a_la_fin, on="_idx")

    # Nombre de relevés strictement pendant la demi-saison (debut, fin]
    paires = res[["_idx", "player_id", "debut", "fin"]].merge(
        mv[["player_id", "date_valeur"]], on="player_id", how="inner"
    )
    dans_fenetre = paires.loc[(paires["date_valeur"] > paires["debut"]) & (paires["date_valeur"] <= paires["fin"])]
    nb_maj = dans_fenetre.groupby("_idx").size()
    res["nb_maj_valeur"] = res["_idx"].map(nb_maj).fillna(0).astype(int)
    res = res.drop(columns="_idx")

    for col in ("valeur_debut", "valeur_max_passee", "valeur_fin"):
        res[col] = res[col].astype("Float64")

    res["jours_depuis_valeur_debut"] = (res["debut"] - res["date_valeur_debut"]).dt.days.astype("Int64")
    res["variation_valeur"] = (res["valeur_fin"] - res["valeur_debut"]).astype("Float64")
    res["variation_valeur_pct"] = (
        res["variation_valeur"] / res["valeur_debut"].where(res["valeur_debut"] > 0)
    ).astype("Float64")

    assert len(res) == len(base)
    assert res["date_valeur_debut"].dropna().le(res.loc[res["date_valeur_debut"].notna(), "debut"]).all()
    assert res["date_valeur_fin"].dropna().le(res.loc[res["date_valeur_fin"].notna(), "fin"]).all()
    assert res["jours_depuis_valeur_debut"].dropna().ge(0).all()
    assert res["nb_maj_valeur"].ge(0).all()
    return res.reset_index(drop=True)


def _resoudre_player_id(joueur, profiles):
    """Résout un identifiant entier ou un nom de joueur via `player_profiles`."""
    if hasattr(joueur, "__index__") and not isinstance(joueur, bool):
        return int(joueur)
    if not isinstance(joueur, str):
        raise TypeError("`joueur` doit être un player_id (int) ou un nom (str).")
    if profiles is None:
        raise ValueError("Passez `profiles` (ou le dict `etude`/`tables`) pour rechercher un joueur par nom.")

    masque = profiles["player_name"].str.contains(joueur, case=False, na=False, regex=False)
    correspondances = profiles.loc[masque, ["player_id", "player_name"]].drop_duplicates()
    if correspondances.empty:
        raise ValueError(f"Aucun joueur trouvé pour {joueur!r}.")
    if len(correspondances) > 1:
        exact = correspondances[correspondances["player_name"].str.casefold() == joueur.strip().casefold()]
        if len(exact) == 1:
            return int(exact.iloc[0]["player_id"])
        exemples = ", ".join(f"{r.player_name} ({r.player_id})" for r in correspondances.head(10).itertuples())
        raise ValueError(f"Plusieurs joueurs correspondent à {joueur!r} : {exemples}")
    return int(correspondances.iloc[0]["player_id"])


def valeurs_joueur(market_values, joueur, profiles=None):
    """Regroupe chronologiquement toutes les valeurs marchandes d'un seul joueur.

    Paramètres :
    - market_values : DataFrame `player_market_value` (brut ou nettoyé) ou dictionnaire de tables
      (`etude`, `propres`, `tables`) contenant `player_market_value` (et optionnellement `player_profiles`) ;
    - joueur : `player_id` (int) ou nom du joueur (str, si `profiles` est disponible) ;
    - profiles : DataFrame `player_profiles` optionnel (utile pour rechercher par nom ou ajouter `player_name`).
    """
    if isinstance(market_values, dict):
        if profiles is None and "player_profiles" in market_values:
            profiles = market_values["player_profiles"]
        market_values = market_values["player_market_value"]

    pid = _resoudre_player_id(joueur, profiles)
    col_date = "date_valeur" if "date_valeur" in market_values.columns else "date_unix"

    df = market_values.loc[market_values["player_id"] == pid, ["player_id", col_date, "value"]].copy()
    if col_date != "date_valeur":
        df["date_valeur"] = pd.to_datetime(df.pop(col_date), format="%Y-%m-%d", errors="coerce")

    df = df.sort_values("date_valeur").reset_index(drop=True)
    df["ecart_jours"] = df["date_valeur"].diff().dt.days.astype("Int64")
    val_prec = df["value"].shift(1)
    df["variation_valeur"] = (df["value"] - val_prec).astype("Float64")
    df["variation_valeur_pct"] = (df["variation_valeur"] / val_prec.where(val_prec > 0)).astype("Float64")

    if profiles is not None and "player_name" in profiles.columns:
        nom = profiles.loc[profiles["player_id"] == pid, "player_name"]
        df.insert(1, "player_name", nom.iloc[0] if not nom.empty else pd.NA)

    return df

