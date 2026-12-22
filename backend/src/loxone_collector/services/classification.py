"""
classification.py
------------------
Devine automatiquement, à partir du nom d'un capteur Loxone (label du
contrôle), deux informations que Loxone ne fournit pas nativement :

  - l'appartement concerné (ex: "APP01"), via une expression régulière
    configurable qui exploite la seule convention observée dans
    l'installation existante ;
  - le type de ressource (eau chaude/froide, énergie solaire/réseau/
    batterie/consommée), via une liste de règles mots-clés configurable
    (faute de convention de nommage fiable pour ça dans Loxone Config),
    complétée par une reconnaissance fiable du type de contrôle Loxone
    "EFM" (bloc "Moniteur de flux d'énergie") -- voir guess_resource_type.

Ces devinettes sont volontairement best-effort : l'objectif est de
pré-remplir correctement la majorité des capteurs pour limiter le travail
de correction manuelle via /admin, pas d'être infaillible. Toute correction
faite dans /admin est mémorisée en base (voir db.set_series_classification)
et n'est plus jamais écrasée par ce module.
"""

from __future__ import annotations

import re
import unicodedata

# Motif par défaut : capture "APP" suivi de chiffres, avec ou sans espace
# (ex: "APP01", "App 12", "app3"), insensible à la casse -- plus quelques
# noms de zones non numérotées ou différemment numérotées observées en
# pratique sur deux installations mixtes distinctes (immeubles avec
# appartements + locaux non résidentiels + parties communes) :
# "Commerce"/"Rez Jardin"/"Commun(s)" (MS-Arlopi), "Bureau <n>" (unité de
# bureau numérotée, MS-PPE-Horizon -- même principe que "Commerce" : un lot
# non résidentiel facturé comme une zone à part). Un seul groupe capturant
# est attendu. Reste volontairement best-effort : toute zone non reconnue
# ici (ex: un compteur d'immeuble global comme "Réseau" ou "Production")
# atterrit dans "Sans appartement" et peut être classée à la main via
# /admin. « Rez_Jardin » (tiret bas) : Arlopy depuis son renommage dans
# Loxone Config (2026-11), à côté de « Rez Jardin Eau Chaude ».
DEFAULT_APARTMENT_PATTERN = r"(?i)(APP(?:ARTEMENT)?\s*\d+|Bureau\s*\d+|Commerce|Rez[\s_]*Jardin|Commun)"

# Règles appliquées dans l'ordre : la première dont le motif matche le nom
# du capteur l'emporte. Chaque règle est un dict {"match": <regex>, "type": <clé>}.
DEFAULT_RESOURCE_TYPE_RULES: list[dict] = [
    {"match": r"(?i)(ecs\b|eau[ _-]?chaude|ww\b|warmwasser)", "type": "eau_chaude"},
    {"match": r"(?i)(eau[ _-]?froide|kw\b|kaltwasser)", "type": "eau_froide"},
    {"match": r"(?i)(batter|accumulateur)", "type": "energie_batterie"},
    {"match": r"(?i)(pv\b|photovolta|solaire|solar)", "type": "energie_solaire"},
    # Défini pour un vrai compteur d'injection dédié, mais n'a jamais matché
    # sur l'installation observée : l'export y est plutôt porté par les
    # states totalNeg* d'un compteur bidirectionnel "energie_reseau" (voir
    # guess_resource_type ci-dessous et CLAUDE.md, section Dashboard énergie).
    {"match": r"(?i)(injection|export|feed[ -]?in|einspeisung)", "type": "energie_injectee"},
    {"match": r"(?i)(r[ée]seau|grid|netz|import)", "type": "energie_reseau"},
    # Fallback générique "eau" (sans qualificatif) : on suppose eau froide,
    # hypothèse la plus courante pour un compteur d'eau non qualifié. \b
    # obligatoire ici (contrairement aux autres règles ci-dessus) : sans
    # borne de mot, "eau" matche comme sous-chaîne de "Bureau" -- découvert
    # en ajoutant "Bureau" à DEFAULT_APARTMENT_PATTERN (MS-PPE-Horizon),
    # qui aurait fait classer un compteur électrique "Compteur Bureau 17" en
    # eau froide.
    {"match": r"(?i)(\beau\b|\bwater\b)", "type": "eau_froide"},
]

# Libellés affichés dans le dashboard / la page d'admin pour chaque type.
DEFAULT_RESOURCE_TYPE_LABELS: dict[str, str] = {
    "eau_chaude": "Eau chaude",
    "eau_froide": "Eau froide",
    "energie_solaire": "Énergie solaire",
    "energie_reseau": "Énergie réseau (import)",
    "energie_injectee": "Énergie injectée (export)",
    "energie_consommee": "Énergie consommée",
    "energie_batterie": "Énergie batterie (stockage)",
    "energie_flux": "Flux d'énergie (Moniteur Loxone)",
    "autre": "Autre",
}


def extract_apartment(text: str, pattern: str | None = None) -> str:
    """Retourne l'identifiant d'appartement trouvé dans `text` (ex: "APP01"),
    normalisé en majuscules sans espace, ou "" si rien ne matche."""
    if not text:
        return ""
    pattern = pattern or DEFAULT_APARTMENT_PATTERN
    try:
        m = re.search(pattern, text)
    except re.error:
        return ""
    if not m:
        return ""
    value = m.group(1) if m.groups() else m.group(0)
    value = re.sub(r"[\s_]+", "", value).upper()
    # "Appartement 1" et "App 1" doivent tomber dans la même zone.
    value = re.sub(r"^APPARTEMENT", "APP", value)
    return value


def guess_resource_type(text: str, control_type: str = "",
                         rules: list[dict] | None = None) -> str:
    """Devine le type de ressource à partir du nom du capteur, puis, à
    défaut de correspondance, du type de contrôle Loxone (un "Meter" sans
    mot-clé reconnu est supposé être un compteur d'énergie générique).
    Retourne "autre" si rien ne permet de trancher."""
    # Le bloc Loxone "Moniteur de flux d'énergie" (EFM) est identifiable de
    # façon fiable par son type de contrôle -- inutile de chercher un
    # mot-clé dans son label, qui reprend souvent juste le nom de la zone
    # (ex: "App 1", "Commerce").
    if control_type == "EFM":
        return "energie_flux"
    rules = rules if rules is not None else DEFAULT_RESOURCE_TYPE_RULES
    if text:
        for rule in rules:
            pattern = rule.get("match")
            rtype = rule.get("type")
            if not pattern or not rtype:
                continue
            try:
                if re.search(pattern, text):
                    return rtype
            except re.error:
                continue
    if control_type == "Meter":
        return "energie_consommee"
    return "autre"


def resource_type_label(rtype: str, labels: dict[str, str] | None = None) -> str:
    labels = labels or DEFAULT_RESOURCE_TYPE_LABELS
    if not rtype:
        return "Non classé"
    return labels.get(rtype, rtype)


# Catégorie Loxone des compteurs qui ne mesurent rien de facturable :
# valeurs calculées (« Communs sans PAC » de Sequoia = Communs − PAC),
# sous-compteurs déjà inclus dans un autre compteur. Convention décidée
# avec l'utilisateur le 2026-10-28 : la catégorie est relue à chaque poll
# et ne change pas l'identifiant de la série, l'historique est gardé.
# Un compteur en panne n'en fait pas partie : il doit rester signalé.
CATEGORIE_HORS_DECOMPTE = "hors-décompte"

# Comparée sans casse, accents, espaces ni tirets, à deux fautes de frappe
# près (« Hors décompte », « HorsDecompte », « hors-decomtpe »,
# « Hors décomptes »).
HORS_DECOMPTE_TOLERANCE = 2


def _cle_categorie(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in sans_accents.lower() if "a" <= c <= "z")


def _distance(a: str, b: str) -> int:
    """Distance de Levenshtein : lettres ajoutées, retirées ou changées.
    Une interversion de deux lettres compte pour deux."""
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        courante = [i]
        for j, cb in enumerate(b, 1):
            courante.append(min(
                precedente[j] + 1,
                courante[j - 1] + 1,
                precedente[j - 1] + (ca != cb),
            ))
        precedente = courante
    return precedente[-1]


_CLE_HORS_DECOMPTE = _cle_categorie(CATEGORIE_HORS_DECOMPTE)


def _distance_dans(motif: str, texte: str) -> int:
    """Plus petite distance de Levenshtein entre `motif` et un morceau
    quelconque de `texte` (le motif peut commencer et finir n'importe où)."""
    precedente = [0] * (len(texte) + 1)
    for i, cm in enumerate(motif, 1):
        courante = [i]
        for j, ct in enumerate(texte, 1):
            courante.append(min(
                precedente[j] + 1,
                courante[j - 1] + 1,
                precedente[j - 1] + (cm != ct),
            ))
        precedente = courante
    return min(precedente)


def est_hors_decompte(category: str | None, label: str | None = None) -> bool:
    """Le compteur est-il hors décompte ? Soit par sa catégorie Loxone
    (convention du 2026-10-28), soit par le flag « hors-décompte » écrit
    n'importe où dans son nom (2026-12-22, demande de l'utilisateur :
    changer la catégorie déplace le compteur dans l'app Loxone, ce qui
    n'est pas toujours possible ; le client voit le nom d'affichage).
    Même tolérance dans les deux cas."""
    if category and _distance(_cle_categorie(category), _CLE_HORS_DECOMPTE) <= HORS_DECOMPTE_TOLERANCE:
        return True
    if label:
        return _distance_dans(_CLE_HORS_DECOMPTE, _cle_categorie(label)) <= HORS_DECOMPTE_TOLERANCE
    return False
