"""
Lignes des tableaux du décompte d'une période (électricité, détail par
mois, chauffage, eau chaude, buanderie) et export CSV. La période est un
mois (clé « 2026-10 ») ou une plage de dates (`billing.cumul_periodes`). Le classeur Excel
(exports/decompte_xlsx.py) part des mêmes lignes. Aucun calcul ici : les
kWh viennent de services/billing.py (`compute_decompte`, `compute_postes`).
"""

from __future__ import annotations

import re

from loxone_collector.services.billing import (
    ZONE_PAC,
    parse_period_key,
    period_label,
)

EXPORT_HEADERS = [
    "Mois", "Zone", "Consommation totale (kWh)", "Solaire (kWh)", "Réseau (kWh)", "État",
]
_BUANDERIE_HEADER = "Buanderie (kWh)"


def restreindre_a_zone(payload: dict, zone: str) -> dict:
    """Décompte d'une seule zone (départ d'un locataire). Le calcul reste
    celui de l'immeuble entier (verdict de répartition, bilan du bâtiment) :
    seules les lignes des autres zones sont retirées, partout (électricité,
    détail par mois, chauffage, eau chaude, buanderie). Lève KeyError si
    la zone n'est pas dans le décompte."""
    garder = [z for z in payload.get("zones") or [] if z["zone"] == zone]
    if not garder:
        raise KeyError(zone)
    out = {**payload, "zones": garder, "zone_unique": garder[0]["label"]}
    if payload.get("detail"):
        detail = payload["detail"]
        out["detail"] = {**detail, "zones": [z for z in detail["zones"] if z["zone"] == zone]}
    if payload.get("postes"):
        out["postes"] = {
            cle: {**postes, **{
                role: [ligne for ligne in postes.get(role) or [] if ligne["zone"] == zone]
                for role in ("chauffage", "eau_chaude", "buanderie")
            }}
            for cle, postes in payload["postes"].items()
        }
    if payload.get("chiffrage"):
        out["chiffrage"] = {cle: _chiffrage_de_la_zone(c, zone)
                            for cle, c in payload["chiffrage"].items()}
    return out


def _chiffrage_de_la_zone(c: dict, zone: str) -> dict:
    """Montants restreints à une zone. Le coût de la PAC et celui de chaque
    poste de chaleur restent ceux de l'immeuble : c'est ce qui a été réparti."""
    m = c["montants"]
    recap = [ligne for ligne in m["recapitulatif"] if ligne["zone"] == zone]

    def poste(p):
        if not p:
            return p
        par_zone = p["par_zone"]
        return {**p, "par_zone": None if par_zone is None
                else {z: v for z, v in par_zone.items() if z == zone}}

    params = c["parametres"]
    return {**c, "parametres": {
        **params,
        "frais": [f for f in params["frais"] if f["zone"] == zone],
        "frais_hors_periode": [f for f in params["frais_hors_periode"] if f["zone"] == zone],
    }, "montants": {
        **m,
        "electricite": {z: v for z, v in m["electricite"].items() if z == zone},
        "chauffage": poste(m["chauffage"]),
        "eau_chaude": poste(m["eau_chaude"]),
        "buanderie": {z: v for z, v in m["buanderie"].items() if z == zone},
        "frais": [f for f in m["frais"] if f["zone"] == zone],
        "recapitulatif": recap,
        "total": recap[0]["total"] if recap else None,
    }}


def chiffrage_du_mois(payload: dict, period_key: str) -> dict | None:
    """Montants de la période exportée (`payload["chiffrage"]`), ou None
    (payload sans paramètres : page, anciens appels)."""
    return (payload.get("chiffrage") or {}).get(period_key)


# Composantes du récapitulatif : (clé, titre de colonne).
COMPOSANTES_RECAP = (
    ("electricite", "Électricité"),
    ("chauffage", "Chauffage"),
    ("eau_chaude", "Eau chaude"),
    ("buanderie", "Buanderie"),
    ("frais", "Frais accessoires"),
)


def lignes_recapitulatif(c: dict | None) -> tuple[list[tuple[str, str]], list[dict], dict | None]:
    """Colonnes présentes (une composante n'apparaît que si une zone l'a),
    lignes `{zone, <composante>: TTC ou None, ht, tva, ttc}` et total."""
    if not c:
        return [], [], None
    recap = c["montants"]["recapitulatif"]
    colonnes = [(k, t) for k, t in COMPOSANTES_RECAP if any(k in ligne for ligne in recap)]
    lignes = []
    for ligne in recap:
        out = {"zone": ligne["label"]}
        for k, _t in colonnes:
            if k in ligne:
                out[k] = ligne[k]["ttc"] if ligne[k] else None
        total = ligne["total"]
        out.update(ht=total["ht"] if total else None, tva=total["tva"] if total else None,
                   ttc=total["ttc"] if total else None)
        lignes.append(out)
    return colonnes, lignes, c["montants"]["total"]


def calcul_pac(payload: dict, period_key: str, c: dict | None) -> list[dict] | None:
    """Étapes du calcul de la PAC, pour que l'administrateur puisse le
    refaire (tableau « Calcul de la PAC » sous l'onglet Électricité) :
    kWh solaire et réseau de la PAC × prix = coût de la chaleur, puis la
    clé chauffage / eau chaude et le coût par kWh th et par m³ qui en
    découle. Lignes `{etape, quantite, unite, prix, ht, tva, ttc,
    par_unite}`. None sans PAC chiffrée (ni pour le décompte d'une seule
    zone, qui n'a pas de ligne PAC)."""
    if not c:
        return None
    m = c["montants"]
    pac = m.get("pac")
    zone = next((z for z in payload.get("zones") or [] if z.get("zone") == ZONE_PAC), None)
    e = (zone or {}).get("periodes", {}).get(period_key)
    if not pac or not e:
        return None
    valeurs = c["parametres"]["valeurs"]

    def kwh(v):
        return round(v, 2) if v is not None else None

    lignes = [
        {"etape": "PAC solaire", "quantite": kwh(e["solaire"]["kwh"]), "unite": "kWh",
         "prix": f"{_fr(valeurs['prix_solaire']['valeur'], 4)} CHF/kWh", **pac["solaire"]},
        {"etape": "PAC réseau", "quantite": kwh(e["reseau"]["kwh"]), "unite": "kWh",
         "prix": f"{_fr(valeurs['prix_reseau']['valeur'], 4)} CHF/kWh", **pac["reseau"]},
        {"etape": "PAC total = coût de la chaleur", "quantite": kwh(e["total"]), "unite": "kWh",
         "prix": "", **pac["total"]},
    ]
    part = valeurs["pac_part_chauffage"]["valeur"]
    postes = []
    for poste, etape, unite, cle in (("chauffage", "Chauffage", "kWh th", part),
                                     ("eau_chaude", "Eau chaude", "m³", None)):
        res = m.get(poste)
        if not res:
            continue
        q = res["quantite_totale"]
        if q is not None:   # arrondi comme les onglets Chauffage et Eau chaude
            q = round(q, 3 if unite == "m³" else 2)
        postes.append(res)
        lignes.append({
            "etape": etape, "quantite": q, "unite": unite,
            "prix": f"{_fr(cle if cle is not None else 100 - part, 0)} % du coût",
            **res["cout"],
            "par_unite": round(res["cout"]["ttc"] / q, 4) if q else None,
        })
    if postes:
        lignes.append({"etape": "Chauffage + eau chaude", "quantite": None, "unite": "",
                       "prix": "", **{k: round(sum(r["cout"][k] for r in postes), 2) + 0.0
                                      for k in ("ht", "tva", "ttc")}})
    return lignes


def libelle_total(payload: dict) -> str:
    """« Total » d'un décompte d'une seule zone, « Total immeuble » sinon."""
    return "Total" if payload.get("zone_unique") else "Total immeuble"


def etat_zone(entry: dict) -> str:
    """Même libellé que le badge de la page : facturable, mois en cours,
    ou données incomplètes."""
    if entry.get("facturable"):
        return "facturable"
    if entry.get("en_cours"):
        return "mois en cours"
    return "données incomplètes"


def _etat_releve(quantite, en_cours: bool) -> str:
    if en_cours:
        return "mois en cours"
    return "facturable" if quantite is not None else "données incomplètes"


def _postes_du_mois(payload: dict, period_key: str) -> dict | None:
    return (payload.get("postes") or {}).get(period_key)


def _buanderie_par_zone(postes: dict | None) -> dict[str, float | None] | None:
    """kWh de buanderie par code de zone, ou None si le mois n'en a pas
    (site sans buanderie, ou mois antérieur à sa mise en service)."""
    if not postes or not postes.get("buanderie"):
        return None
    return {b["zone"]: b["energie"]["kwh"] for b in postes["buanderie"]}


def _mois_label(payload: dict, period_key: str) -> str:
    for p in payload.get("periodes") or []:
        if p.get("key") == period_key and p.get("label"):
            return p["label"]
    year, month = parse_period_key(period_key)
    return period_label(year, month)


def _est_un_mois(period_key: str) -> bool:
    try:
        parse_period_key(period_key)
    except ValueError:
        return False
    return True


def lignes_detail(payload: dict) -> list[dict]:
    """Une ligne par mois et par zone quand l'export couvre plusieurs mois
    (`payload["detail"]`), sinon aucune. Les kWh sont ceux du décompte de
    chaque mois ; leur somme est la ligne de la zone dans l'onglet
    Électricité."""
    detail = payload.get("detail")
    if not detail:
        return []
    lignes = []
    for p in detail["periodes"]:
        source = (detail["repartition"].get(p["key"]) or {}).get("source")
        for z in detail["zones"]:
            e = z["periodes"].get(p["key"])
            if e is None:
                continue
            lignes.append({
                "mois": p["label"],
                "zone": z.get("label") or z.get("zone"),
                "total": e["total"],
                "solaire": e["solaire"]["kwh"],
                "reseau": e["reseau"]["kwh"],
                "parts": "calculées" if source == "calculee" else "Miniserver",
                "etat": etat_zone(e),
            })
    return lignes


def export_lignes(payload: dict, period_key: str) -> list[list]:
    """Tableau électricité du mois choisi : une ligne par zone puis le
    total. Colonne Buanderie quand le mois en a une. Les kWh sont des
    nombres (ou None), pas des textes formatés. Lève KeyError si le mois
    n'est pas dans le décompte."""
    mois_label = _mois_label(payload, period_key)
    buanderie = _buanderie_par_zone(_postes_du_mois(payload, period_key))

    cles = ["total", "solaire", "reseau"] + (["buanderie"] if buanderie is not None else [])
    rows: list[list] = []
    sums = {k: 0.0 for k in cles}
    seen = {k: False for k in cles}
    found = False
    for z in payload.get("zones", []):
        e = z.get("periodes", {}).get(period_key)
        if e is None:
            continue
        found = True
        vals = {"total": e["total"], "solaire": e["solaire"]["kwh"], "reseau": e["reseau"]["kwh"]}
        if buanderie is not None:
            vals["buanderie"] = buanderie.get(z.get("zone"))
        for key in cles:
            if vals[key] is None:
                continue
            sums[key] += vals[key]
            seen[key] = True
        rows.append([mois_label, z.get("label") or z.get("zone"),
                     *[vals[k] for k in cles], etat_zone(e)])
    if not found:
        raise KeyError(period_key)
    rows.append([mois_label, libelle_total(payload),
                 *[sums[k] if seen[k] else None for k in cles], ""])
    headers = list(EXPORT_HEADERS)
    if not _est_un_mois(period_key):
        headers[0] = "Période"
    if buanderie is not None:
        headers.insert(-1, _BUANDERIE_HEADER)
    return [headers, *rows]


# Tableaux chauffage et eau chaude : (titre, grandeur, unité, décimales).
_POSTE_TABLES = {
    "chauffage": ("Chauffage", "Énergie", "kWh th", 2),
    "eau_chaude": ("Eau chaude", "Volume", "m³", 3),
}
_INDEX_DECIMALES = 3


def _arrondi(value, decimales: int) -> float | None:
    if value is None:
        return None
    return float(f"{float(value):.{decimales}f}")


def _somme_arrondie(values: list, decimales: int) -> float | None:
    nums = [v for v in values if v is not None]
    if not nums:
        return None
    return float(f"{sum(nums):.{decimales}f}")


def _nom_compteur(label: str) -> str:
    return re.sub(r"\s*\(total\)\s*$", "", label or "").strip()


def lignes_compteurs(postes: dict, role: str) -> tuple[list[dict], float | None]:
    """Lignes du tableau chauffage ou eau chaude (une par compteur), avec
    les valeurs arrondies telles qu'affichées, et leur total."""
    dec = _POSTE_TABLES[role][3]
    lignes = []
    for r in postes.get(role) or []:
        lignes.append({
            "zone": r["label"],
            "compteur": _nom_compteur(r["compteur"]),
            "debut": _arrondi(r.get("releve_debut"), _INDEX_DECIMALES),
            "fin": _arrondi(r.get("releve_fin"), _INDEX_DECIMALES),
            "quantite": _arrondi(r.get("kwh"), dec),
            "etat": _etat_releve(r.get("kwh"), r.get("en_cours", False)),
            "alertes": list(r.get("alertes") or []),
        })
    return lignes, _somme_arrondie([ln["quantite"] for ln in lignes], dec)


def lignes_buanderie(postes: dict) -> tuple[list[dict], dict]:
    """Lignes du tableau buanderie (une par appartement) et leurs totaux."""
    lignes = []
    for b in postes.get("buanderie") or []:
        energie, cycles = b["energie"]["kwh"], b["cycles"]["kwh"]
        complet = energie is not None and cycles is not None
        alertes = [f"Énergie : {a}" for a in b["energie"].get("alertes") or []]
        alertes += [f"Cycles : {a}" for a in b["cycles"].get("alertes") or []]
        lignes.append({
            "zone": b["label"],
            "cycles": _arrondi(cycles, 0),
            "energie": _arrondi(energie, 2),
            "etat": _etat_releve(energie if complet else None, b.get("en_cours", False)),
            "alertes": alertes,
        })
    totaux = {
        "cycles": _somme_arrondie([ln["cycles"] for ln in lignes], 0),
        "energie": _somme_arrondie([ln["energie"] for ln in lignes], 2),
    }
    return lignes, totaux


def _fr(value, decimales: int) -> str:
    if value is None or value == "":
        return ""
    return f"{float(value):.{decimales}f}".replace(".", ",")


def export_csv_lignes(payload: dict, period_key: str, methode: bool = True) -> list[list[str]]:
    """CSV du mois : une section par tableau (électricité, chauffage, eau
    chaude, buanderie), séparées par une ligne vide. Point-virgule et
    virgule décimale, déjà formatés. Colonne « Parts réseau / solaire » du
    détail par mois seulement avec `methode` (admin). Lève KeyError si le
    mois n'est pas dans le décompte."""
    elec = export_lignes(payload, period_key)
    mois_label = _mois_label(payload, period_key)
    out: list[list[str]] = [["Électricité"], elec[0]]
    zones = [[_arrondi(c, 2) if not isinstance(c, str) else c for c in row] for row in elec[1:-1]]
    # Total des valeurs affichées, comme le classeur : sinon la somme des
    # lignes du fichier diffère du total d'un centime.
    total = [mois_label, libelle_total(payload)]
    for i in range(2, len(elec[0]) - 1):
        total.append(_somme_arrondie([row[i] for row in zones], 2))
    total.append("")
    for row in [*zones, total]:
        out.append([c if isinstance(c, str) else _fr(c, 2) for c in row])
    pac = calcul_pac(payload, period_key, chiffrage_du_mois(payload, period_key))
    if pac:
        out += [[], ["Calcul de la PAC"], ["Étape", "Quantité", "Unité", "Prix ou clé",
                                           "HT (CHF)", "TVA (CHF)", "TTC (CHF)",
                                           "CHF TTC par unité"]]
        out += [[ln["etape"], _fr(ln["quantite"], 3 if ln["unite"] == "m³" else 2), ln["unite"],
                 ln["prix"], _fr(ln["ht"], 2), _fr(ln["tva"], 2), _fr(ln["ttc"], 2),
                 _fr(ln.get("par_unite"), 4)] for ln in pac]

    detail = lignes_detail(payload)
    if detail:
        out += [[], ["Détail par mois"], [
            "Mois", "Zone", "Consommation totale (kWh)", "Solaire (kWh)", "Réseau (kWh)",
            *(["Parts réseau / solaire"] if methode else []), "État",
        ]]
        for ln in detail:
            out.append([ln["mois"], ln["zone"], _fr(_arrondi(ln["total"], 2), 2),
                        _fr(_arrondi(ln["solaire"], 2), 2), _fr(_arrondi(ln["reseau"], 2), 2),
                        *([ln["parts"]] if methode else []), ln["etat"]])

    postes = _postes_du_mois(payload, period_key)
    if not postes:
        return out + _csv_recapitulatif(payload, period_key)
    for role, (titre, grandeur, unite, dec) in _POSTE_TABLES.items():
        lignes, total = lignes_compteurs(postes, role)
        if not lignes:
            continue
        out += [[], [titre], [
            elec[0][0], "Zone", "Compteur", f"Index début ({unite})", f"Index fin ({unite})",
            f"{grandeur} ({unite})", "État",
        ]]
        for ln in lignes:
            out.append([
                mois_label, ln["zone"], ln["compteur"],
                _fr(ln["debut"], _INDEX_DECIMALES), _fr(ln["fin"], _INDEX_DECIMALES),
                _fr(ln["quantite"], dec), ln["etat"],
            ])
        out.append([mois_label, libelle_total(payload), "", "", "", _fr(total, dec), ""])
    lignes, totaux = lignes_buanderie(postes)
    if lignes:
        out += [[], ["Buanderie"], [elec[0][0], "Zone", "Cycles", "Énergie (kWh)", "État"]]
        for ln in lignes:
            out.append([mois_label, ln["zone"], _fr(ln["cycles"], 0),
                        _fr(ln["energie"], 2), ln["etat"]])
        out.append([mois_label, libelle_total(payload), _fr(totaux["cycles"], 0),
                    _fr(totaux["energie"], 2), ""])
    return out + _csv_recapitulatif(payload, period_key)


def _csv_recapitulatif(payload: dict, period_key: str) -> list[list[str]]:
    """Section Récapitulatif (CHF) : TTC par composante, puis HT, TVA, TTC."""
    colonnes, lignes, total = lignes_recapitulatif(chiffrage_du_mois(payload, period_key))
    if not lignes:
        return []
    out = [[], ["Récapitulatif (CHF)"], [
        "Zone", *[f"{t} TTC" for _k, t in colonnes], "Total HT", "TVA", "Total TTC",
    ]]
    for ln in lignes:
        out.append([ln["zone"], *[_fr(ln.get(k), 2) for k, _t in colonnes],
                    _fr(ln["ht"], 2), _fr(ln["tva"], 2), _fr(ln["ttc"], 2)])
    out.append([libelle_total(payload), *["" for _ in colonnes],
                *([_fr(total["ht"], 2), _fr(total["tva"], 2), _fr(total["ttc"], 2)]
                  if total else ["", "", ""])])
    return out

