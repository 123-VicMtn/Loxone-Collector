"""
Quel compteur alimente quelle colonne du décompte : zones (réseau,
solaire, compteur du lot), compteurs du bâtiment, production, et la
plage des relevés disponibles.
"""

from __future__ import annotations

import re

from loxone_collector.services.classification import est_hors_decompte

# Séries à écarter quand on cherche le compteur de contrôle d'une zone : le
# chauffage et l'eau chaude sont des compteurs distincts (périmètres
# séparés), et "Grid"/"Solaire"/"Sol" sont les compteurs EFM de facturation.
#
# "chaleur", "cenergie" et "nrmachine" viennent de MS-PPE-Sequoia, dont les
# compteurs thermiques sont nommés "compteur chaleur kWh" (et non
# "chauffage") et rangés par classification.py en "energie_consommee", faute
# de type "chaleur". Sans ces exclusions, le compteur de contrôle d'un lot
# était le compteur de CHALEUR -- "APP 35 compteur chaleur kWh [50]" passe
# avant "Appartement 35" dans l'ordre alphabétique de _pick (majuscules
# avant minuscules) -- soit des kWh thermiques affichés dans une colonne
# électrique. "CEnergieApp35"/"CNrMachineApp35" sont, eux, la part de
# buanderie commune du lot (catégorie Loxone "Lessive"), déjà comprise dans
# le compteur des communs : les additionner double-compterait.
#
# "c[ch]aleur" et non "chaleur" : un point de l'App 34 est réellement nommé
# "APP 34 compteur Ccaleur volume [53]" dans Loxone Config (coquille côté
# installateur). Sans la tolérance, ce compteur de volume de chauffage
# devenait le compteur de contrôle électrique de l'App 34.
CONTROLE_EXCLUDE_RE = re.compile(
    r"(?i)(chauffage|c[ch]aleur|\bgrid\b|\bsol\b|solaire|eau[ _-]?chaude|cenergie|nrmachine)"
)


# Repli pour identifier un compteur solaire mal classé automatiquement :
# "Communs Sol" est rangé en "énergie consommée" par classification.py, faute
# de mot-clé reconnu ("Sol" abrégé). On ne corrige pas la règle globale
# (risque de capturer "chauffage au sol"), on fait le repli ici, localement.
SOLAR_LABEL_RE = re.compile(r"(?i)(\bsol\b|solaire|solar|\bpv\b)")


# « Compteur PV (total) » et « Compteur Intro » : convention de La Calbasse
# (CLAUDE.md, 2026-10-26). Le libellé exact pour le PV : Horizon a des
# « Compteur PV PPE / garages / Production » qui ne sont pas la production.
BATIMENT_PRODUCTION_RE = re.compile(r"(?i)^(production\b|compteur pv \(total\)$)")


BATIMENT_RESEAU_RE = re.compile(r"(?i)^(r[ée]seau|compteur intro)\b")


# PAC de La Calbasse : compteur de bâtiment (sans zone), hors lots et hors
# Communs, avec ses parts réseau / solaire. Elle devient une ligne du
# décompte, comme les Communs, sinon ses kWh ne sont facturés nulle part et
# le bilan ne boucle pas. « PAC déjà mesuré » de Sequoia, compris dans les
# Communs, a sa propre règle (PAC_DANS_COMMUNS_RE).
PAC_BATIMENT_RE = re.compile(r"(?i)^pac( r[ée]seau| solaire)? \(total\)$")


# Sequoia (étape 6 de la page Paramètres, décision B de l'utilisateur du
# 2026-11-24) : « PAC déjà mesuré » est un sous-compteur de « Communs ».
# Il devient la ligne PAC (son coût est celui de la chaleur) et il est
# déduit des Communs : Communs = « Communs » − « PAC déjà mesuré ».
# « Communs sans PAC » (Loxone, depuis le 16.10.2026) donne exactement le
# même chiffre (écart 0,00 kWh vérifié) mais ne couvre pas les mois
# d'avant : il n'est pas lu.
PAC_DANS_COMMUNS_RE = re.compile(r"(?i)^pac d[ée]j[àa] mesur[ée] \(total\)$")


COMMUNS_SANS_PAC_RE = re.compile(r"(?i)\bcommuns? sans pac\b")


# La Calbasse (décision de l'utilisateur, 2026-12-22) : « Communs » est le
# compteur physique, parent de la PAC. Communs = « Communs » − « PAC »,
# comme à Sequoia ; la PAC garde sa ligne. Vérifié sur les Statistics du
# Miniserver : historique complet depuis le 14.10.2026 14:45, Communs − PAC
# = 192,0 kWh du 01.11 au 11.11 10:30, contre 194,7 sur l'ancien « Commun »
# (sous-compteur des Communs hors PAC, retiré de Loxone le 11.11 à 10:30,
# plus lu). « Communs sans PAC » (virtuel, depuis le 20.11.2026 15:54) n'est
# pas lu : +1 à +1,5 kWh par jour sur Communs − PAC et +468 kWh le 07.12.
# Site -> (libellé du compteur parent, libellé de la PAC).
COMMUNS_PARENT_DE_PAC = {
    "La Calbasse": ("communs (total)", "pac (total)"),
}


ZONE_COMMUN = "COMMUN"


ZONE_PAC = "PAC"


# À Sequoia, « Production Solaire » s'arrête le 2026-09-09. Le compteur
# qui avance ensuite s'appelle exactement « Solaire (total) » (depuis le
# 2026-09-24, index différent : ce n'est pas la suite du précédent).
# Sur une fenêtre passée, production_couvrante choisit celui qui a des
# heures dans la fenêtre — sinon le bilan n'a aucune production et le
# décompte reste sur les séries Grid/Solaire.
SOLAIRE_BATIMENT_RE = re.compile(r"(?i)^solaire \(total\)$")


# Arlopy : « Solaire & Batterie » n'est pas un compteur mais un calcul de
# Loxone (somme des lots − import + export, à 0,01 kWh près chaque heure ;
# 38 kWh la nuit du 10 au 20.09.2026, sans soleil ni batterie). Il ne
# doit pas prendre la place de « Compteur PV », la sortie de l'onduleur
# (batterie comprise) depuis le recâblage du 21.09.2026 à 2 h.
# Horizon : production = somme des deux champs. Son « Compteur PV » ne
# servira que plus tard (utilisateur, 2026-11-02) : écarté tant que ces deux
# compteurs existent. Le décompte n'a pas de production pour Horizon (pas
# de compteur unique), seul l'historique des graphiques les additionne.
PV_CHAMPS_RE = re.compile(r"(?i)^compteur pv (ppe|garages) \(total\)$")


def series_du_decompte(series: list[dict]) -> list[dict]:
    """Séries qui peuvent entrer dans un décompte : toutes, sauf les
    compteurs de la catégorie Loxone « hors-décompte », ou dont le nom
    porte ce flag (valeurs calculées, sous-compteurs déjà comptés ailleurs). À appliquer avant toute
    résolution de zones, de bâtiment ou de postes."""
    return [s for s in series if not est_hors_decompte(s.get("category"), s.get("label"))]


def series_total(series: list[dict]) -> list[dict]:
    """Séries de l'état `total` (index cumulatif d'un compteur)."""
    return [s for s in series if s.get("state_name") == "total"]


def _pick(candidates: list[dict]) -> dict | None:
    """Choix déterministe quand plusieurs séries pourraient convenir : la
    première par ordre alphabétique de libellé. Les candidats écartés sont
    remontés à part (voir resolve_zones) pour que la page puisse signaler
    l'ambiguïté au lieu de la masquer."""
    if not candidates:
        return None
    return sorted(candidates, key=lambda s: s.get("label", ""))[0]


def source_ref(s: dict | None) -> dict | None:
    """Ce que le décompte garde d'une série : identifiant, libellé, unité."""
    if not s:
        return None
    return {"series_id": s["series_id"], "label": s.get("label", ""), "unit": s.get("unit", "")}


def resolve_zones(series: list[dict]) -> list[dict]:
    """Associe à chaque zone (champ `apartment` de series_meta) les séries
    qui l'intéressent : les deux compteurs EFM de facturation (réseau,
    solaire) et le compteur de contrôle (périmètre différent, informatif).

    Retourne aussi, pour chaque colonne, les candidats écartés (`ambigus`) :
    la page les affiche pour que la correspondance série -> colonne soit
    vérifiable à l'œil, et corrigeable via /admin, plutôt que devinée dans
    le dos de l'utilisateur.
    """
    zones: dict[str, list[dict]] = {}
    pac_dans_communs = None
    for s in series_total(series):
        apt = (s.get("apartment") or "").strip()
        label = s.get("label", "")
        if not apt and PAC_DANS_COMMUNS_RE.match(label):
            pac_dans_communs = s
            apt = ZONE_PAC
        elif not apt and PAC_BATIMENT_RE.match(label):
            apt = ZONE_PAC
        if not apt or COMMUNS_SANS_PAC_RE.search(label):
            continue
        zones.setdefault(apt, []).append(s)

    out = []
    for apt in sorted(zones, key=zone_sort_key):
        items = zones[apt]
        reseau_c = [s for s in items if s.get("resource_type") == "energie_reseau"]
        solaire_c = [s for s in items if s.get("resource_type") == "energie_solaire"]
        if not solaire_c:
            solaire_c = [
                s for s in items
                if s.get("resource_type") != "energie_reseau"
                and SOLAR_LABEL_RE.search(s.get("label", ""))
            ]
        solaire_ids = {s["series_id"] for s in solaire_c}
        controle_c = [
            s for s in items
            if s.get("resource_type") == "energie_consommee"
            and s["series_id"] not in solaire_ids
            and not CONTROLE_EXCLUDE_RE.search(s.get("label", ""))
        ]

        reseau, solaire, controle = _pick(reseau_c), _pick(solaire_c), _pick(controle_c)
        out.append({
            "zone": apt,
            "label": zone_label(apt),
            "sources": {
                "reseau": source_ref(reseau),
                "solaire": source_ref(solaire),
                "controle": source_ref(controle),
            },
            "ambigus": {
                "reseau": [s["label"] for s in reseau_c if reseau and s["series_id"] != reseau["series_id"]],
                "solaire": [s["label"] for s in solaire_c if solaire and s["series_id"] != solaire["series_id"]],
                "controle": [s["label"] for s in controle_c if controle and s["series_id"] != controle["series_id"]],
            },
        })
    _communs_parent_de_pac(series, out)
    if pac_dans_communs is not None:
        for z in out:
            if z["zone"].upper() == ZONE_COMMUN and z["sources"]["controle"]:
                z["sources"]["controle"]["moins"] = source_ref(pac_dans_communs)
    return out


def _communs_parent_de_pac(series: list[dict], zones: list[dict]) -> None:
    """Sites de COMMUNS_PARENT_DE_PAC : la ligne Communs lit le compteur
    parent, moins la PAC. Sans l'un des deux, rien ne change."""
    sites = {s.get("miniserver") for s in series}
    if len(sites) != 1:
        return
    regle = COMMUNS_PARENT_DE_PAC.get(sites.pop())
    if regle is None:
        return
    par_label = {(s.get("label") or "").lower(): s for s in series_total(series)}
    parent, pac = par_label.get(regle[0]), par_label.get(regle[1])
    if parent is None or pac is None:
        return
    for z in zones:
        if z["zone"].upper() == ZONE_COMMUN:
            z["sources"]["controle"] = {**source_ref(parent), "moins": source_ref(pac)}
            z["ambigus"]["controle"] = []


def candidats_production(series: list[dict]) -> list[dict]:
    """Compteurs `total` du bâtiment qui peuvent être sa production :
    « Solaire » et les libellés de BATIMENT_PRODUCTION_RE, sans « Compteur
    PV » quand le site a ses champs séparés (Horizon)."""
    totals = series_total([s for s in series if not (s.get("apartment") or "").strip()])
    par_champs = any(PV_CHAMPS_RE.search(s.get("label", "")) for s in totals)
    return [
        s for s in totals
        if SOLAIRE_BATIMENT_RE.search(s.get("label", ""))
        or (BATIMENT_PRODUCTION_RE.search(s.get("label", "")) and not par_champs)
    ]


def resolve_batiment(series: list[dict]) -> dict:
    """Compteurs d'immeuble. `production` est la production photovoltaïque
    totale. `reseau_import`/`reseau_export` sont conservés à titre indicatif
    mais NE servent pas au décompte : ce compteur (même UUID de contrôle que
    `Production` et `Batterie`) est posé au point de raccordement de
    l'onduleur, pas sur l'alimentation des zones — mesuré sur la fenêtre de
    données brutes, il enregistre 3,35 kWh d'import quand la somme des
    compteurs Grid des zones en enregistre 85,8. Les deux ne sont donc pas
    comparables, et l'injection réelle se déduit de
    `production - autoconsommation`."""
    globals_ = [s for s in series if not (s.get("apartment") or "").strip()]
    candidats = candidats_production(series)
    prod = _pick([s for s in candidats if SOLAIRE_BATIMENT_RE.search(s.get("label", ""))])
    if not prod:
        prod = _pick(candidats)
    imp = _pick([s for s in series_total(globals_) if BATIMENT_RESEAU_RE.search(s.get("label", ""))])
    exp = _pick([
        s for s in globals_
        if s.get("state_name") == "totalNeg" and BATIMENT_RESEAU_RE.search(s.get("label", ""))
    ])
    return {"production": source_ref(prod), "reseau_import": source_ref(imp), "reseau_export": source_ref(exp)}


def production_couvrante(conn, series: list[dict], start_ts: int, end_ts: int,
                         statistics: bool = False) -> dict | None:
    """Compteur de production qui a des relevés horaires sur [start, end).

    resolve_batiment préfère « Solaire (total) », le compteur vivant. Sur
    Sequoia ce compteur n'a pas d'historique avant le 2026-09-24 : un
    décompte d'août n'y trouve aucune heure, le bilan se déclare
    incalculable, et les parts restent les séries fausses du Miniserver.
    Ici on garde le candidat qui couvre la fenêtre. À égalité d'heures,
    « Solaire (total) » l'emporte.
    """
    candidats = candidats_production(series)
    if not candidats:
        return None
    scored = []
    for s in candidats:
        if statistics:
            row = conn.execute(
                "SELECT COUNT(DISTINCT ts / 3600) FROM statistic_samples "
                "WHERE series_id = ? AND ts >= ? AND ts < ?",
                (s["series_id"], start_ts, end_ts),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*) FROM readings_hourly WHERE series_id = ? AND ts >= ? AND ts < ?",
                (s["series_id"], start_ts, end_ts),
            ).fetchone()
        n = row[0] if row else 0
        live = 1 if SOLAIRE_BATIMENT_RE.search(s.get("label", "")) else 0
        scored.append((n, live, s))
    n, _, best = max(scored)
    if n == 0:
        return None
    return source_ref(best)


def productions_sur_fenetre(conn, series: list[dict], start_ts: int, end_ts: int,
                            statistics: bool = False) -> list[dict]:
    """Compteurs de production qui ont des relevés sur [start, end), du plus
    ancien au plus récent.

    À Sequoia, « Production Solaire » s'arrête le 9 septembre 2026 et
    « Solaire (total) » commence le 10 : aucun des deux ne couvre septembre
    seul. Les deux restent, dans l'ordre, pour que les heures se relaient
    au lieu d'abandonner le début du mois.
    """
    candidats = candidats_production(series)
    scored = []
    for s in candidats:
        if statistics:
            row = conn.execute(
                "SELECT COUNT(*), MIN(ts) FROM statistic_samples "
                "WHERE series_id = ? AND ts >= ? AND ts < ?",
                (s["series_id"], start_ts, end_ts),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*), MIN(ts) FROM readings_hourly "
                "WHERE series_id = ? AND ts >= ? AND ts < ?",
                (s["series_id"], start_ts, end_ts),
            ).fetchone()
        n = row[0] if row else 0
        if n:
            scored.append((row[1], s))
    scored.sort(key=lambda item: item[0])
    return [source_ref(s) for _, s in scored]


def zone_sort_key(apt: str):
    """Tri naturel des zones : APP2 avant APP10, puis les zones sans numéro."""
    m = re.search(r"\d+", apt)
    return (0, int(m.group()), apt) if m else (1, 0, apt)


# Les identifiants de zone sont normalisés en majuscules sans espace par
# classification.extract_apartment ("Rez Jardin" -> "REZJARDIN") : on refait
# ici le chemin inverse pour l'affichage, qui est lu par un propriétaire.
ZONE_LABEL_OVERRIDES = {"REZJARDIN": "Rez Jardin", "COMMUN": "Communs",
                        "SALLESCOMMUNES": "Salles Communes",
                        "WALLBOX": "Wallbox", ZONE_PAC: "PAC"}


def zone_label(apt: str) -> str:
    """Libellé d'une zone : ZONE_LABEL_OVERRIDES d'abord (« COMMUN » →
    « Communs »), puis « APP35 » → « App 35 », « BUREAU17 » → « Bureau 17 »,
    et un autre code en majuscules mis en forme (« COMMERCE » → « Commerce »)."""
    if apt in ZONE_LABEL_OVERRIDES:
        return ZONE_LABEL_OVERRIDES[apt]
    m = re.fullmatch(r"(?i)APP(\d+)", apt)
    if m:
        return f"App {int(m.group(1))}"
    m = re.fullmatch(r"(?i)BUREAU(\d+)", apt)
    if m:
        return f"Bureau {int(m.group(1))}"
    return apt.capitalize() if apt.isupper() else apt


def available_range(conn, zones: list[dict], batiment: dict) -> tuple[int, int] | None:
    """Premier et dernier index Statistics des compteurs du décompte.
    Sert à proposer les mois qui ont réellement des relevés. Le collecteur
    n'entre pas dans cette plage."""
    ids = [s["series_id"] for z in zones for s in z["sources"].values() if s]
    ids += [s["series_id"] for s in batiment.values() if s]
    firsts, lasts = [], []
    for sid in set(ids):
        row = conn.execute(
            "SELECT MIN(ts), MAX(ts) FROM statistic_samples WHERE series_id = ?", (sid,)
        ).fetchone()
        if row and row[0] is not None:
            firsts.append(row[0])
            lasts.append(row[1])
    if not firsts:
        return None
    return min(firsts), max(lasts)
