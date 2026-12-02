"""
Accès par le cloud Loxone (loxone/acces.py) et reprise du poller.

Constat du 2026-12-02 : Sequoia muet des heures alors que le Miniserver
répondait. Le port publié par l'annuaire change souvent, l'annuaire limite
les appels trop fréquents, et le client retombait alors sur le port du
yaml, fermé.
"""
from unittest import mock

import pytest

from loxone_collector.config import AppConfig, MiniserverConfig
from loxone_collector.loxone import acces
from loxone_collector.loxone.client import LoxoneConnexionError
from loxone_collector.workers import poller

SERIE = "504f94d0e6da"
HOTE = f"168-119-185-175.{SERIE}.dyndns.loxonecloud.com"


@pytest.fixture(autouse=True)
def _etat_vide():
    acces.reinitialiser()
    yield
    acces.reinitialiser()


def _annuaire(*ports):
    """Réponses successives de l'annuaire : un port, ou None pour un refus."""
    reponses = iter(ports)

    def interroger(serial):
        port = next(reponses)
        if port is None:
            return None, "481 Client Error"
        return (HOTE, port), None
    return mock.patch.object(acces, "_interroger_annuaire", side_effect=interroger)


def test_port_memorise_sans_rappeler_l_annuaire():
    with _annuaire(44868) as appel:
        assert acces.resoudre(HOTE, 53581, now=0) == (HOTE, 44868, acces.SOURCE_ANNUAIRE)
        for t in (60, 120, 3600):
            assert acces.resoudre(HOTE, 53581, now=t) == (HOTE, 44868, acces.SOURCE_MEMORISE)
    assert appel.call_count == 1


def test_echec_de_connexion_redemande_le_port():
    with _annuaire(44868, 23095) as appel:
        acces.resoudre(HOTE, 53581, now=0)
        acces.signaler_echec_connexion(HOTE)
        assert acces.resoudre(HOTE, 53581, now=60) == (HOTE, 23095, acces.SOURCE_ANNUAIRE)
    assert appel.call_count == 2


def test_annuaire_qui_refuse_garde_le_dernier_port_et_patiente():
    with _annuaire(44868, None, None, 23095) as appel:
        acces.resoudre(HOTE, 53581, now=0)
        acces.signaler_echec_connexion(HOTE)
        # Refus : le dernier port connu, jamais celui du yaml.
        assert acces.resoudre(HOTE, 53581, now=100) == (HOTE, 44868, acces.SOURCE_MEMORISE)
        # Pendant la pause, l'annuaire n'est pas rappelé.
        acces.resoudre(HOTE, 53581, now=100 + acces.ANNUAIRE_PAUSES_S[0] - 1)
        assert appel.call_count == 2
        # Second refus : pause plus longue.
        t = 100 + acces.ANNUAIRE_PAUSES_S[0]
        acces.resoudre(HOTE, 53581, now=t)
        acces.resoudre(HOTE, 53581, now=t + acces.ANNUAIRE_PAUSES_S[1] - 1)
        assert appel.call_count == 3
        assert acces.annuaire_en_echec(HOTE)
        t2 = t + acces.ANNUAIRE_PAUSES_S[1]
        assert acces.resoudre(HOTE, 53581, now=t2) == (HOTE, 23095, acces.SOURCE_ANNUAIRE)
    assert not acces.annuaire_en_echec(HOTE)


def test_sans_port_connu_le_port_de_la_config():
    with _annuaire(None):
        assert acces.resoudre(HOTE, 53581, now=0) == (HOTE, 53581, acces.SOURCE_CONFIGURATION)


def test_hote_local_sans_annuaire():
    with _annuaire() as appel:
        assert acces.resoudre("192.168.1.10", 80) == ("192.168.1.10", 80, acces.SOURCE_DIRECT)
    appel.assert_not_called()


def test_tentatives_espacees_puis_remises_a_zero():
    t = 1000.0
    for pause in acces.POLL_PAUSES_S + (acces.POLL_PAUSES_S[-1],):
        prochain = acces.noter_echec("S", now=t)
        assert prochain == t + pause
        assert not acces.doit_essayer("S", now=t + pause - acces.POLL_TOLERANCE_S - 1)
        assert acces.doit_essayer("S", now=t + pause - acces.POLL_TOLERANCE_S)
        t = prochain
    acces.noter_succes("S", now=t)
    assert acces.doit_essayer("S", now=t)
    assert acces.etat_site("S")["echecs_consecutifs"] == 0


class _Client:
    def __init__(self, port, source):
        self.host, self.port, self.acces_source = HOTE, port, source

    def close(self):
        pass


def _ms():
    return MiniserverConfig(name="Sequoia", host=HOTE, port=53581, username="u", password="p")


def test_poller_reprend_une_fois_sur_le_nouveau_port():
    clients = [_Client(44868, acces.SOURCE_MEMORISE), _Client(23095, acces.SOURCE_ANNUAIRE)]
    essais = []

    def poll_site(cfg, conn, ms_cfg, client):
        essais.append(client.port)
        if client.port == 44868:
            raise LoxoneConnexionError("refusé")
        return 442, 433

    with mock.patch.object(poller, "client_for", side_effect=clients), \
            mock.patch.object(poller, "_poll_site", side_effect=poll_site):
        poller.poll_once(AppConfig(miniservers=[_ms()]), conn=None)
    assert essais == [44868, 23095]
    assert acces.etat_site("Sequoia")["echecs_consecutifs"] == 0


def test_poller_ne_reprend_pas_sans_autre_port():
    clients = [_Client(44868, acces.SOURCE_MEMORISE), _Client(44868, acces.SOURCE_MEMORISE)]
    with mock.patch.object(poller, "client_for", side_effect=clients), \
            mock.patch.object(poller, "_poll_site", side_effect=LoxoneConnexionError("refusé")) as poll:
        poller.poll_once(AppConfig(miniservers=[_ms()]), conn=None)
    assert poll.call_count == 1
    etat = acces.etat_site("Sequoia")
    assert etat["echecs_consecutifs"] == 1
    # Site en pause : le cycle suivant ne le sollicite pas.
    with mock.patch.object(poller, "client_for") as cf:
        poller.poll_once(AppConfig(miniservers=[_ms()]), conn=None)
    cf.assert_not_called()


def test_port_annuaire_frais_refuse_pas_de_reprise():
    with mock.patch.object(poller, "client_for", side_effect=[_Client(23095, acces.SOURCE_ANNUAIRE)]), \
            mock.patch.object(poller, "_poll_site", side_effect=LoxoneConnexionError("refusé")) as poll:
        poller.poll_once(AppConfig(miniservers=[_ms()]), conn=None)
    assert poll.call_count == 1


def test_prochaine_tentative_pas_avant_le_cycle_suivant():
    assert acces.noter_echec("S", now=0, intervalle_s=3600) == 3600
