"""
Accès aux Miniservers par le cloud Loxone (Remote Connect) : port publié
par l'annuaire, mémorisé tant qu'il fonctionne, et état des tentatives du
poller (échec de communication signalé sur la page Communication).

Constat du 2026-12-02 (Sequoia muet de 3 h 30 jusqu'en fin de matinée,
alors que le Miniserver répondait) : le port publié change souvent
(53581, 44868, 23095 en un quart d'heure) et l'annuaire refuse les appels
trop fréquents (481, et 418 en novembre). Le client interrogeait
l'annuaire à chaque construction (chaque poll, chaque minute, pour chaque
site) et, en cas de refus, retombait sur le port du yaml, fermé depuis
longtemps.

Désormais :
- le port publié est mémorisé et réutilisé tant qu'aucune connexion
  n'échoue ; l'annuaire n'est réinterrogé qu'après un échec ;
- un annuaire qui refuse est laissé en paix de plus en plus longtemps
  (`ANNUAIRE_PAUSES_S`), et le dernier port connu reste préférable à celui
  de la config ;
- après un échec, le poller espace ses tentatives (`POLL_PAUSES_S`).

État en mémoire du processus (le poller et l'API tournent dans le même) :
vidé au redémarrage, ce qui est voulu (un redémarrage repart d'une
résolution fraîche).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass

import requests

logger = logging.getLogger("loxone_client")

ANNUAIRE_URL = "https://dns.loxonecloud.com/?getip&snr={serial}&json=true"
ANNUAIRE_TIMEOUT_S = 5
# Pauses après 1, 2, 3, 4+ refus consécutifs de l'annuaire.
ANNUAIRE_PAUSES_S = (120, 300, 600, 1800)
# Garde pendant un appel en cours : un second thread (synchro Statistics,
# courbe du jour) prend le port connu au lieu de doubler l'appel.
ANNUAIRE_EN_COURS_S = 30
# Délai avant la tentative suivante du poller après 1, 2, 3, 4+ échecs.
POLL_PAUSES_S = (60, 120, 300, 600)
# Un cycle du poller dure un peu moins que son intervalle : une tentative
# due dans les secondes qui viennent est faite tout de suite.
POLL_TOLERANCE_S = 5

# Origine du port utilisé par un client.
SOURCE_DIRECT = "direct"            # hôte qui n'est pas un hôte Cloud DNS
SOURCE_ANNUAIRE = "annuaire"        # publié à l'instant par l'annuaire
SOURCE_MEMORISE = "memorise"        # publié plus tôt, réutilisé
SOURCE_CONFIGURATION = "configuration"  # celui du yaml, faute de mieux

_CLOUD_DNS_HOST = re.compile(r"\.([0-9a-fA-F]{8,})\.dyndns\.loxonecloud\.com$", re.IGNORECASE)

_lock = threading.Lock()


@dataclass
class _Point:
    host: str
    port: int
    depuis_ts: float
    valide: bool = True


@dataclass
class _Annuaire:
    echecs: int = 0
    pause_jusqu_au: float = 0.0


@dataclass
class _Site:
    echecs: int = 0
    depuis_ts: float | None = None          # premier échec de la série en cours
    dernier_essai_ts: float | None = None
    dernier_succes_ts: float | None = None
    prochain_essai_ts: float | None = None


_points: dict[str, _Point] = {}
_annuaires: dict[str, _Annuaire] = {}
_sites: dict[str, _Site] = {}


def reinitialiser() -> None:
    """Oublie tout (tests)."""
    with _lock:
        _points.clear()
        _annuaires.clear()
        _sites.clear()


def serial_cloud(host: str) -> str | None:
    """Numéro de série d'un hôte `*.<série>.dyndns.loxonecloud.com`."""
    match = _CLOUD_DNS_HOST.search(host or "")
    return match.group(1).lower() if match else None


def endpoint_from_cloud_dns(payload: dict, serial: str) -> tuple[str, int] | None:
    """Décode la réponse JSON de dns.loxonecloud.com (champ IPHTTPS)."""
    raw = payload.get("IPHTTPS")
    if not isinstance(raw, str) or ":" not in raw:
        return None
    ip, port_s = raw.rsplit(":", 1)
    try:
        port = int(port_s)
    except ValueError:
        return None
    host = ip.replace(".", "-") + f".{serial}.dyndns.loxonecloud.com"
    return host, port


def _interroger_annuaire(serial: str) -> tuple[tuple[str, int] | None, str | None]:
    try:
        resp = requests.get(ANNUAIRE_URL.format(serial=serial), timeout=ANNUAIRE_TIMEOUT_S)
        resp.raise_for_status()
        found = endpoint_from_cloud_dns(resp.json(), serial)
    except (requests.RequestException, ValueError) as exc:
        return None, str(exc)
    if found is None:
        return None, "réponse sans IPHTTPS"
    return found, None


def _repli(serial: str, host: str, port: int) -> tuple[str, int, str]:
    point = _points.get(serial)
    if point is not None:
        return point.host, point.port, SOURCE_MEMORISE
    return host, port, SOURCE_CONFIGURATION


def resoudre(host: str, port: int, now: float | None = None) -> tuple[str, int, str]:
    """Hôte, port et origine (`SOURCE_*`) à utiliser pour joindre `host`.

    Port mémorisé s'il n'a pas échoué depuis ; sinon l'annuaire, sauf
    pendant une pause après un refus ; à défaut le dernier port connu,
    puis celui de la config."""
    serial = serial_cloud(host)
    if serial is None:
        return host, port, SOURCE_DIRECT
    now = time.time() if now is None else now
    with _lock:
        point = _points.get(serial)
        if point is not None and point.valide:
            return point.host, point.port, SOURCE_MEMORISE
        ann = _annuaires.setdefault(serial, _Annuaire())
        if now < ann.pause_jusqu_au:
            return _repli(serial, host, port)
        ann.pause_jusqu_au = now + ANNUAIRE_EN_COURS_S

    found, erreur = _interroger_annuaire(serial)

    with _lock:
        if found is not None:
            ann.echecs = 0
            ann.pause_jusqu_au = 0.0
            ancien = _points.get(serial)
            _points[serial] = _Point(found[0], found[1], now)
            if ancien is None or (ancien.host, ancien.port) != found:
                logger.info("Cloud DNS %s : %s:%s (config %s:%s)", serial, found[0], found[1], host, port)
            return found[0], found[1], SOURCE_ANNUAIRE
        ann.echecs += 1
        pause = ANNUAIRE_PAUSES_S[min(ann.echecs, len(ANNUAIRE_PAUSES_S)) - 1]
        ann.pause_jusqu_au = now + pause
        h, p, source = _repli(serial, host, port)
        logger.warning(
            "Cloud DNS %s indisponible (%s), port %s conservé (%s), annuaire réessayé dans %d min",
            serial, erreur, p, "dernier port connu" if source == SOURCE_MEMORISE else "config",
            pause // 60,
        )
        return h, p, source


def signaler_echec_connexion(host: str) -> None:
    """Une connexion vers `host` a échoué : le port mémorisé n'est plus sûr,
    la prochaine résolution réinterroge l'annuaire (s'il n'est pas en pause)."""
    serial = serial_cloud(host)
    if serial is None:
        return
    with _lock:
        point = _points.get(serial)
        if point is not None:
            point.valide = False


def annuaire_en_echec(host: str) -> bool:
    serial = serial_cloud(host)
    if serial is None:
        return False
    with _lock:
        ann = _annuaires.get(serial)
        return ann is not None and ann.echecs > 0


# --- Tentatives du poller -------------------------------------------------

def doit_essayer(site: str, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _lock:
        etat = _sites.get(site)
        return etat is None or etat.prochain_essai_ts is None \
            or now >= etat.prochain_essai_ts - POLL_TOLERANCE_S


def noter_succes(site: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    with _lock:
        etat = _sites.setdefault(site, _Site())
        etat.echecs = 0
        etat.depuis_ts = None
        etat.prochain_essai_ts = None
        etat.dernier_essai_ts = now
        etat.dernier_succes_ts = now


def noter_echec(site: str, now: float | None = None, intervalle_s: float = 0) -> float:
    """Enregistre un échec et renvoie l'heure de la tentative suivante,
    jamais plus tôt que le cycle suivant du poller (`intervalle_s`)."""
    now = time.time() if now is None else now
    with _lock:
        etat = _sites.setdefault(site, _Site())
        etat.echecs += 1
        if etat.depuis_ts is None:
            etat.depuis_ts = now
        etat.dernier_essai_ts = now
        pause = POLL_PAUSES_S[min(etat.echecs, len(POLL_PAUSES_S)) - 1]
        etat.prochain_essai_ts = now + max(pause, intervalle_s)
        return etat.prochain_essai_ts


def etat_site(site: str) -> dict | None:
    """État des tentatives d'un site pour /api/collecte, None si le poller
    n'a encore rien tenté (démarrage, collecte désactivée)."""
    with _lock:
        etat = _sites.get(site)
        if etat is None:
            return None

        def ts(v):
            return int(v) if v is not None else None

        return {
            "echecs_consecutifs": etat.echecs,
            "echec_depuis_ts": ts(etat.depuis_ts),
            "dernier_essai_ts": ts(etat.dernier_essai_ts),
            "dernier_succes_ts": ts(etat.dernier_succes_ts),
            "prochain_essai_ts": ts(etat.prochain_essai_ts),
        }
