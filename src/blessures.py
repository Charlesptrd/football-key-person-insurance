# Regroupement des motifs de blessure (injury_reason) en catégories et zones.
#
# Principe : on normalise le libellé (minuscules, espaces), puis on teste une
# liste ORDONNÉE de règles (expressions régulières). La première règle qui
# correspond donne la catégorie. L'ordre compte : "broken leg" doit tomber dans
# Fracture avant d'être vu comme une simple zone "leg".

import re

import pandas as pd


def normaliser_libelle(serie):
    return serie.astype("string").str.strip().str.lower().str.replace(r"\s+", " ", regex=True)


# -----------------------------------------------------------------------------
# Catégorie (nature de l'indisponibilité)
# -----------------------------------------------------------------------------

CAT_INCONNUE = "Inconnue"
CAT_ZONE_SEULE = "Zone connue, nature non précisée"
CAT_AUTRE = "Autre"

REGLES_CATEGORIE = [
    ("Inconnue", r"^unknown injury$"),
    ("Non médical", r"^(rest|fitness|quarantine)$"),
    ("Pathologie grave",
     r"cancer|tumou?r|heart|stroke|\bcoma\b|cerebral hemorrhage|traffic accident|gunshot"
     r"|blood clots|circulation|transplant|infarction|vein occlusion|meningitis"
     r"|blood poisoning|tuberculosis"),
    ("Chirurgie", r"surgery|arthroscopy|appendectomy|remove screws"),
    ("Fracture / osseuse",
     r"fracture|broken|crack|fissure|splinter|\bspur\b|gehörgangsfraktur"
     r"|(?<!pubic )\bbone\b(?! sprain)"),
    ("Choc / contusion / plaie",
     r"bruise|bruised|contusion|knock|dead leg|\bcut\b|laceration|wound|whiplash|combustion"
     r"|lung contusion|lung tear|collapsed lung|pneumothorax|testicle rupture|splenic rupture|eardrum|auditory trauma"),
    ("Ligamentaire / articulaire",
     r"ligament|syndesmo|menisc|sprain|capsul|capsule|cartilage|dislocation|contortion"
     r"|acromioclavicular|bursitis|impingement|herniated disc|spine"
     r"|(inflammation|edema|cyst) in the (knee|ankle)|joint"),
    ("Tendineuse", r"tendon|tendin|achilles|patellar|plantar fascia|pubalgia|pubic bone (irritation|inflammation)|inflammation of pubic bone"),
    ("Tête / commotion", r"concussion|head injury"),
    ("Maladie",
     r"^ill$|corona|flu\b|influenza|\bcold\b|fever|virus|infection|tonsillitis|stomach"
     r"|angina|pneumonia|appendicitis|mononucleation|bronchitis|poisoning|tooth"
     r"|kidney|malaria|allergic|abscess|shingles|chickenpox|skin|depression|pancreas"
     r"|nerval disease|balance disorder|hearing damage|insect bite|abdominal problems|cyst in the lungs"),
    ("Musculaire",
     r"muscle|muscular|hamstring|adductor|calf|groin|thigh muscle|hip flexor|strain|tear"
     r"|contracture|stiffness|overstretching|lumbago|blockage in the back|sciatica"
     r"|pinched nerve|compartment syndrome|hernia"),
    (CAT_ZONE_SEULE, r"^injury to the |^[a-z ]+ (injury|problems)$"),
]

REGLES_CATEGORIE_COMPILEES = [(cat, re.compile(motif)) for cat, motif in REGLES_CATEGORIE]


def categoriser_libelle(libelle):
    if pd.isna(libelle):
        return CAT_INCONNUE
    for categorie, motif in REGLES_CATEGORIE_COMPILEES:
        if motif.search(libelle):
            return categorie
    return CAT_AUTRE


# -----------------------------------------------------------------------------
# Zone du corps (remplie seulement pour les atteintes physiques)
# -----------------------------------------------------------------------------

REGLES_ZONE = [
    ("Genou", r"knee|menisc|cruciate|patell"),
    ("Cheville / Achille", r"ankle|syndesmo|achilles"),
    ("Pied", r"foot|toe\b|metatars|heel|\barch|plantar|tarsus|\bcorn\b"),
    ("Cuisse", r"thigh|hamstring|dead leg|femoral|femur"),
    ("Aine / hanche / bassin", r"groin|adductor|\bhip\b|pelvic|pubic|pubalgia|inguinal|coccyx"),
    ("Jambe (mollet / tibia)", r"calf|shin|tibia|fibula|lower leg|\bleg\b"),
    ("Dos / colonne", r"back|lumbar|lumbago|vertebra|spine|disc|sciatica|nerve roots"),
    ("Épaule / bras", r"shoulder|collarbone|acromioclavicular|\barm\b|elbow|forearm|humeral|biceps"),
    ("Main / poignet", r"hand|wrist|finger|thumb|metacarpal|scaphoid"),
    ("Tête / cou",
     r"head|concussion|skull|nose|cheekbone|jaw|eye|facial|eyebow|\bear|tooth|dental"
     r"|frontal|petrous|gehörgangs|neck|whiplash|cervical"),
    ("Tronc / abdomen", r"\bribs?\b|chest|abdominal|lung|pneumothorax|spleen|splenic|testic|hernia|umbilical"),
]

REGLES_ZONE_COMPILEES = [(zone, re.compile(motif)) for zone, motif in REGLES_ZONE]

CATEGORIES_SANS_ZONE = {"Inconnue", "Non médical", "Maladie", "Pathologie grave"}


def zone_libelle(libelle, categorie):
    if pd.isna(libelle) or categorie in CATEGORIES_SANS_ZONE:
        return pd.NA
    for zone, motif in REGLES_ZONE_COMPILEES:
        if motif.search(libelle):
            return zone
    return pd.NA


# -----------------------------------------------------------------------------
# Application à la table
# -----------------------------------------------------------------------------

def ajouter_categories_blessures(injuries, col="injury_reason"):
    """Ajoute injury_reason_clean, injury_category et injury_zone.

    La correspondance est calculée une seule fois par libellé distinct
    (~350), puis propagée aux lignes.
    """
    df = injuries.drop(columns=["injury_category", "injury_zone"], errors="ignore").copy()
    df["injury_reason_clean"] = normaliser_libelle(df[col])

    libelles = pd.Series(df["injury_reason_clean"].dropna().unique())
    table = pd.DataFrame({"injury_reason_clean": libelles})
    table["injury_category"] = table["injury_reason_clean"].map(categoriser_libelle)
    table["injury_zone"] = [
        zone_libelle(l, c) for l, c in zip(table["injury_reason_clean"], table["injury_category"])
    ]

    df = df.merge(table, on="injury_reason_clean", how="left")
    df["injury_category"] = df["injury_category"].fillna(CAT_INCONNUE)
    df.index = injuries.index
    return df


# -----------------------------------------------------------------------------
# Correction des saisons (season_name incohérente avec from_date)
# -----------------------------------------------------------------------------

AGE_MIN_BLESSURE = 15   # en dessous, la date de blessure est jugée impossible


def _annee_debut_saison(season_name):
    """'21/22' -> 2021 ; '99/00' -> 1999."""
    yy = pd.to_numeric(season_name.astype("string").str[:2], errors="coerce")
    return yy.where(yy < 50, yy + 1900).where(yy >= 50, yy + 2000)


def _saison_depuis_date(dates):
    """Saison juillet -> juin au format 'YY/YY' (convention de demi_saisons.py)."""
    annee = dates.dt.year - (dates.dt.month < 7).astype(int)
    res = pd.Series(pd.NA, index=dates.index, dtype="string")
    ok = dates.notna()
    res[ok] = [f"{a % 100:02d}/{(a + 1) % 100:02d}" for a in annee[ok].astype(int)]
    return res


def corriger_saisons(injuries, profiles=None, age_min=AGE_MIN_BLESSURE):
    """Remet season_name en cohérence avec from_date.

    1. Dates impossibles (joueur de moins de `age_min` ans à la date de blessure, d'après
       `profiles.date_of_birth`) : c'est l'année de from_date qui est fausse, pas la saison.
       from_date et end_date sont décalées du nombre d'années qui les ramène dans season_name
       (ex. David Strelec, né en 2001 : 2010-06-08 codé 18/19 -> 2019-06-08).
    2. Saison recalculée depuis from_date (juillet -> juin) pour toutes les autres lignes :
       - écart d'une saison : surtout juin-juillet (blessure de fin de saison / pré-saison) ;
       - écart de 2 saisons ou plus : saisie rétrospective sur Transfermarkt (season_name
         laissée sur la saison de saisie, ex. Shevchenko 1996 codé 21/22).
    Les lignes sans from_date gardent leur season_name.

    Colonnes ajoutées : season_name_origine, type_correction_saison
    ('date corrigée', 'écart 1 saison', 'écart ≥ 2 saisons' ou manquant).
    """
    if "season_name_origine" in injuries.columns and "type_correction_saison" in injuries.columns:
        return injuries.copy()

    df = injuries.copy()
    df["season_name_origine"] = df["season_name"]
    df["type_correction_saison"] = pd.Series(pd.NA, index=df.index, dtype="string")

    debut = pd.to_datetime(df["from_date"], errors="coerce")
    fin = pd.to_datetime(df["end_date"], errors="coerce")

    # 1. Dates impossibles : on décale l'année pour retomber dans season_name
    if profiles is not None:
        naissance = df["player_id"].map(profiles.drop_duplicates("player_id").set_index("player_id")["date_of_birth"])
        trop_jeune = ((debut - pd.to_datetime(naissance)).dt.days / 365.25) < age_min
        decalage = (_annee_debut_saison(df["season_name"]) - _annee_debut_saison(_saison_depuis_date(debut)))
        a_decaler = trop_jeune & decalage.notna() & decalage.ne(0)
        for i in df.index[a_decaler]:
            duree = fin[i] - debut[i]                       # durée conservée à l'identique
            debut[i] = debut[i] + pd.DateOffset(years=int(decalage[i]))
            if pd.notna(fin[i]):
                fin[i] = debut[i] + duree
        df.loc[a_decaler, "from_date"] = debut[a_decaler].dt.strftime("%Y-%m-%d")
        df.loc[a_decaler & fin.notna(), "end_date"] = fin[a_decaler & fin.notna()].dt.strftime("%Y-%m-%d")
        df.loc[a_decaler, "type_correction_saison"] = "date corrigée"

    # 2. Saison recalculée depuis from_date
    saison_date = _saison_depuis_date(debut)
    ecart = (_annee_debut_saison(df["season_name"]) - _annee_debut_saison(saison_date)).abs()
    a_corriger = saison_date.notna() & ecart.gt(0) & df["type_correction_saison"].isna()
    df.loc[a_corriger & ecart.eq(1), "type_correction_saison"] = "écart 1 saison"
    df.loc[a_corriger & ecart.ge(2), "type_correction_saison"] = "écart ≥ 2 saisons"
    df.loc[saison_date.notna(), "season_name"] = saison_date[saison_date.notna()]
    return df


# -----------------------------------------------------------------------------
# Durées d'indisponibilité et dates de fin manquantes
# -----------------------------------------------------------------------------

SEUIL_EN_COURS_LONGUE = 365   # jours


def ajouter_durees(injuries, seuil_longue=SEUIL_EN_COURS_LONGUE):
    """Recalcule les durées à partir des dates et traite les dates de fin manquantes.

    Colonnes ajoutées :
    - debut_blessure / fin_blessure : dates au format datetime ; fin_blessure est
      complétée quand end_date manque (voir ci-dessous) ;
    - duree_calculee : fin - début + 1 (jours inclusifs, convention de days_missed),
      calculée sur les dates d'origine uniquement ;
    - ecart_duree : days_missed - duree_calculee ;
    - blessure_en_cours : end_date manquante. Ces blessures n'étaient pas terminées à
      l'extraction : days_missed est arrêté à la date d'extraction (12-13/09/2025),
      la durée réelle est donc AU MOINS days_missed (censure à droite) ;
    - fin_blessure complétée par from_date + days_missed - 1 (= date d'extraction) ;
    - blessure_en_cours_longue : en cours depuis plus de `seuil_longue` jours
      (joueurs probablement jamais revenus : fin de carrière, ligue non suivie...).
    """
    df = injuries.copy()
    df["debut_blessure"] = pd.to_datetime(df["from_date"], errors="coerce")
    fin_origine = pd.to_datetime(df["end_date"], errors="coerce")

    df["duree_calculee"] = ((fin_origine - df["debut_blessure"]).dt.days + 1).astype("Int64")
    df["ecart_duree"] = (df["days_missed"] - df["duree_calculee"]).astype("Float64")

    df["blessure_en_cours"] = fin_origine.isna() & df["debut_blessure"].notna()
    fin_completee = df["debut_blessure"] + pd.to_timedelta(df["days_missed"] - 1, unit="D")
    df["fin_blessure"] = fin_origine.where(~df["blessure_en_cours"], fin_completee)

    df["blessure_en_cours_longue"] = df["blessure_en_cours"] & df["days_missed"].gt(seuil_longue)
    return df


# -----------------------------------------------------------------------------
# Historique : blessures accumulées AVANT chaque demi-saison
# -----------------------------------------------------------------------------

DATE_DEBUT_HISTORIQUE = "2008-01-01"   # avant 2008, les blessures sont très mal renseignées
CATEGORIES_HORS_CUMUL = ("Maladie", "Non médical")

NOMS_COURTS_CATEGORIES = {
    "Musculaire": "musculaire",
    "Ligamentaire / articulaire": "ligamentaire",
    "Tendineuse": "tendineuse",
    "Fracture / osseuse": "fracture",
    "Choc / contusion / plaie": "choc",
    "Tête / commotion": "tete",
    "Chirurgie": "chirurgie",
    "Pathologie grave": "pathologie_grave",
    "Maladie": "maladie",
    "Non médical": "non_medical",
    "Zone connue, nature non précisée": "zone_seule",
    "Inconnue": "inconnue",
    "Autre": "autre",
}


def _fusionner_intervalles(blessures, groupe="player_id"):
    """Fusionne les périodes d'absence qui se chevauchent (ou se suivent) par `groupe`.

    Permet de ne compter chaque jour calendaire d'absence qu'une seule fois
    (sans modifier les compteurs du nombre de blessures).
    """
    t = (
        blessures[[groupe, "debut_blessure", "fin_blessure"]]
        .dropna()
        .sort_values([groupe, "debut_blessure", "fin_blessure"])
        .reset_index(drop=True)
    )
    if t.empty:
        return pd.DataFrame(columns=[groupe, "debut_bloc", "fin_bloc"])
    t["fin_cummax"] = t.groupby(groupe, sort=False)["fin_blessure"].cummax()
    fin_prec = t.groupby(groupe, sort=False)["fin_cummax"].shift()
    nouveau_bloc = fin_prec.isna() | (t["debut_blessure"] > fin_prec + pd.Timedelta(days=1))
    t["bloc"] = nouveau_bloc.cumsum()
    return (
        t.groupby([groupe, "bloc"], sort=False, as_index=False)
        .agg(debut_bloc=("debut_blessure", "min"), fin_bloc=("fin_blessure", "max"))
        .drop(columns="bloc")
    )


def construire_historique_blessures(demi_saisons, blessures,
                                    date_debut=DATE_DEBUT_HISTORIQUE,
                                    categories_exclues=CATEGORIES_HORS_CUMUL):
    """Ajoute à chaque ligne joueur x demi-saison l'historique de blessures du joueur.

    Date de référence = début de la demi-saison (colonne `debut`). Seules les blessures
    commencées STRICTEMENT avant cette date sont utilisées (pas de fuite d'information).

    Périmètre :
    - demi-saisons commençant à partir de `date_debut` ;
    - blessures commencées à partir de `date_debut` (même fenêtre d'observation pour tous) ;
    - maladies et absences non médicales exclues ; blessures sans date de début exclues ;
    - lignes enchaînées NON fusionnées pour le décompte (`nb_blessures_cumul`), mais les
      jours calendaires qui se chevauchent ne sont comptés qu'une fois dans
      `jours_absence_cumul`.

    Variables ajoutées :
    - nb_blessures_cumul      : nombre de blessures passées ;
    - jours_absence_cumul     : jours calendaires distincts d'absence passés, coupés à la
                                veille de la date de référence (sans double comptage) ;
    - nb_blessures_12m        : blessures commencées dans les 12 mois précédents ;
    - jours_depuis_derniere   : jours entre la fin de la dernière blessure et la date de
                                référence (0 si blessé à cette date, manquant si aucune blessure) ;
    - blesse_au_debut         : blessure en cours à la date de référence ;
    - nb_<categorie>_cumul    : nombre de blessures passées par catégorie.
    """
    debut_hist = pd.Timestamp(date_debut)
    cols_hist = (
        ["nb_blessures_cumul", "jours_absence_cumul", "nb_blessures_12m",
         "jours_depuis_derniere", "blesse_au_debut"]
        + [f"nb_{nom}_cumul" for nom in NOMS_COURTS_CATEGORIES.values()]
    )
    base = (demi_saisons.loc[demi_saisons["debut"] >= debut_hist]
            .drop(columns=cols_hist, errors="ignore").copy())

    b = blessures.loc[
        blessures["debut_blessure"].notna()
        & (blessures["debut_blessure"] >= debut_hist)
        & ~blessures["injury_category"].isin(categories_exclues),
        ["player_id", "debut_blessure", "fin_blessure", "injury_category"],
    ]

    # Une ligne par (demi-saison, blessure passée du même joueur)
    paires = base[["player_id", "debut"]].reset_index().merge(b, on="player_id", how="inner")
    paires = paires.loc[paires["debut_blessure"] < paires["debut"]]

    veille = paires["debut"] - pd.Timedelta(days=1)
    un_an_avant = {d: d - pd.DateOffset(years=1) for d in base["debut"].unique()}
    fin_tronquee = paires["fin_blessure"].where(paires["fin_blessure"] <= veille, veille)
    paires = paires.assign(
        recente=paires["debut_blessure"] >= paires["debut"].map(un_an_avant),
        en_cours=paires["fin_blessure"] >= paires["debut"],
        fin_tronquee=fin_tronquee,
    )

    # Jours calendaires distincts (intervalles fusionnés pour éviter le double comptage)
    blocs = _fusionner_intervalles(b)
    paires_jours = base[["player_id", "debut"]].reset_index().merge(blocs, on="player_id", how="inner")
    paires_jours = paires_jours.loc[paires_jours["debut_bloc"] < paires_jours["debut"]]
    veille_j = paires_jours["debut"] - pd.Timedelta(days=1)
    fin_j = paires_jours["fin_bloc"].where(paires_jours["fin_bloc"] <= veille_j, veille_j)
    jours_uniques = ((fin_j - paires_jours["debut_bloc"]).dt.days + 1).groupby(paires_jours["index"]).sum()

    g = paires.groupby("index")
    agreg = pd.DataFrame({
        "nb_blessures_cumul": g.size(),
        "jours_absence_cumul": jours_uniques,
        "nb_blessures_12m": g["recente"].sum(),
        "blesse_au_debut": g["en_cours"].any(),
        "derniere_fin": g["fin_tronquee"].max(),
    })
    cats_attendues = [c for c in NOMS_COURTS_CATEGORIES if c not in categories_exclues]
    par_cat = (pd.crosstab(paires["index"], paires["injury_category"])
               .reindex(columns=cats_attendues, fill_value=0)
               .rename(columns=lambda c: f"nb_{NOMS_COURTS_CATEGORIES[c]}_cumul"))
    agreg = agreg.join(par_cat)

    base = base.join(agreg)
    base["blesse_au_debut"] = base["blesse_au_debut"].fillna(False).astype(bool)
    ecart_fin = (base["debut"] - base.pop("derniere_fin")).dt.days
    base["jours_depuis_derniere"] = ecart_fin.where(~base["blesse_au_debut"], 0).astype("Int64")

    compteurs = ["nb_blessures_cumul", "jours_absence_cumul", "nb_blessures_12m"] + list(par_cat.columns)
    base[compteurs] = base[compteurs].fillna(0).astype(int)
    return base.reset_index(drop=True)


# -----------------------------------------------------------------------------
# Rattachement des blessures à leur demi-saison d'entrée (étape 2)
# -----------------------------------------------------------------------------

COLONNES_RATTACHEMENT_INJURIES = [
    "debut_demi_saison",
    "season_name_base",
    "moitie_demi_saison",
    "dans_base",
]

COLONNES_BLESSURES_DEMI_SAISON = [
    "nb_blessures_demi_saison",
    "a_eu_blessure_demi_saison",
    "jours_blessures_demi_saison",
    "duree_max_blessure_demi_saison",
    "matchs_manques_demi_saison",
    "a_eu_blessure_en_cours_demi_saison",
    "categorie_blessure_principale_demi_saison",
]


def rattacher_demi_saisons(injuries, base):
    """Rattache chaque blessure à la demi-saison de `base` contenant sa date d'entrée.

    Règle (validée) : une blessure à cheval sur plusieurs demi-saisons est rattachée
    uniquement à la demi-saison dans laquelle le joueur entre en blessure
    (`debut <= debut_blessure <= fin`).

    Ce rattachement par dates résout automatiquement le cas MLS (`season_name_base`
    au format année civile) tout en conservant les blessures hors `base`
    (`dans_base = False`, utiles pour l'historique).
    """
    res = injuries.drop(columns=COLONNES_RATTACHEMENT_INJURIES, errors="ignore").copy()
    res["_idx"] = res.index

    fenetres = base[["player_id", "debut", "fin", "season_name", "moitie"]].copy()
    paires = res.loc[res["debut_blessure"].notna(), ["_idx", "player_id", "debut_blessure"]].merge(
        fenetres, on="player_id", how="inner"
    )
    match = paires.loc[
        (paires["debut_blessure"] >= paires["debut"])
        & (paires["debut_blessure"] <= paires["fin"])
    ]
    assert not match.duplicated("_idx").any(), "une blessure correspond à plusieurs demi-saisons"

    corresp = match.set_index("_idx")[["debut", "season_name", "moitie"]].rename(
        columns={
            "debut": "debut_demi_saison",
            "season_name": "season_name_base",
            "moitie": "moitie_demi_saison",
        }
    )
    res = res.join(corresp, on="_idx").drop(columns="_idx")
    res["moitie_demi_saison"] = res["moitie_demi_saison"].astype("Int64")
    res["dans_base"] = res["debut_demi_saison"].notna()

    assert len(res) == len(injuries)
    return res


def ajouter_blessures_demi_saison(base, blessures, categories_exclues=CATEGORIES_HORS_CUMUL):
    """Agrège dans `base` les blessures physiques entrées pendant chaque demi-saison.

    Règle (validée) : une blessure est rattachée à la demi-saison contenant sa date
    d'entrée (`debut <= debut_blessure <= fin`). Strictement disjoint de l'historique
    passé (`debut_blessure < debut`).

    Variables ajoutées à `base` :
    - nb_blessures_demi_saison                  : nombre de blessures physiques entrées ;
    - a_eu_blessure_demi_saison                 : au moins une blessure entrée (bool) ;
    - jours_blessures_demi_saison               : jours calendaires distincts de ces blessures
                                                  (durée totale, sans double comptage si chevauchement) ;
    - duree_max_blessure_demi_saison            : durée max (pour définir la blessure grave) ;
    - matchs_manques_demi_saison                : somme des games_missed de ces blessures ;
    - a_eu_blessure_en_cours_demi_saison        : au moins une blessure en cours à l'extraction ;
    - categorie_blessure_principale_demi_saison : catégorie de la blessure la plus longue.
    """
    res = base.drop(columns=COLONNES_BLESSURES_DEMI_SAISON, errors="ignore").copy()
    res["_idx"] = res.index

    b = blessures.loc[
        blessures["debut_blessure"].notna()
        & ~blessures["injury_category"].isin(categories_exclues),
        ["player_id", "debut_blessure", "fin_blessure", "days_missed", "games_missed",
         "blessure_en_cours", "injury_category"],
    ]

    paires = res[["_idx", "player_id", "debut", "fin"]].merge(b, on="player_id", how="inner")
    dans_ds = paires.loc[
        (paires["debut_blessure"] >= paires["debut"])
        & (paires["debut_blessure"] <= paires["fin"])
    ]

    # Jours calendaires distincts (intervalles fusionnés par demi-saison si chevauchement)
    blocs_ds = _fusionner_intervalles(dans_ds, groupe="_idx")
    jours_uniques_ds = (
        ((blocs_ds["fin_bloc"] - blocs_ds["debut_bloc"]).dt.days + 1)
        .groupby(blocs_ds["_idx"])
        .sum()
    )

    g = dans_ds.groupby("_idx")
    principale = (
        dans_ds.sort_values(["_idx", "days_missed", "debut_blessure"], ascending=[True, False, True])
        .drop_duplicates("_idx")
        .set_index("_idx")["injury_category"]
    )
    agreg = pd.DataFrame({
        "nb_blessures_demi_saison": g.size(),
        "jours_blessures_demi_saison": jours_uniques_ds,
        "duree_max_blessure_demi_saison": g["days_missed"].max(),
        "matchs_manques_demi_saison": g["games_missed"].sum(),
        "a_eu_blessure_en_cours_demi_saison": g["blessure_en_cours"].any(),
        "categorie_blessure_principale_demi_saison": principale,
    })

    res = res.join(agreg, on="_idx").drop(columns="_idx")
    for col in (
        "nb_blessures_demi_saison",
        "jours_blessures_demi_saison",
        "duree_max_blessure_demi_saison",
        "matchs_manques_demi_saison",
    ):
        res[col] = res[col].fillna(0).astype(int)
    res["a_eu_blessure_demi_saison"] = res["nb_blessures_demi_saison"].gt(0)
    res["a_eu_blessure_en_cours_demi_saison"] = res["a_eu_blessure_en_cours_demi_saison"].fillna(False).astype(bool)
    res["categorie_blessure_principale_demi_saison"] = res["categorie_blessure_principale_demi_saison"].astype("category")

    # Réordonner pour regrouper les colonnes ajoutées à la fin
    autres = [c for c in res.columns if c not in COLONNES_BLESSURES_DEMI_SAISON]
    res = res[autres + COLONNES_BLESSURES_DEMI_SAISON]

    assert len(res) == len(base)
    assert res["nb_blessures_demi_saison"].ge(0).all()
    assert res["duree_max_blessure_demi_saison"].le(res["jours_blessures_demi_saison"]).all()
    assert (res["categorie_blessure_principale_demi_saison"].notna() == res["a_eu_blessure_demi_saison"]).all()
    return res.reset_index(drop=True)
