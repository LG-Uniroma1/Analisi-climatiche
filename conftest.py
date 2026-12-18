# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Configurazione comune dei test: nessuna richiesta di rete per lo sfondo cartografico.

Le mappe statiche hanno lo sfondo Esri satellite attivo per predefinito. Nei test non si scaricano tessere: contextily.bounds2img
fallisce subito (come senza rete), cosi la mappa viene salvata con la nota «Sfondo cartografico non disponibile». I test che
verificano lo sfondo sostituiscono contextily con un finto modulo (monkeypatch.setitem su sys.modules) e non sono toccati.
"""
import pytest


@pytest.fixture(autouse=True)
def _senza_rete_per_lo_sfondo(monkeypatch):
    try:
        import contextily as cx
    except Exception:
        return

    def _niente_rete(*a, **k):
        raise OSError("rete disabilitata nei test")
    monkeypatch.setattr(cx, "bounds2img", _niente_rete, raising=False)


@pytest.fixture(autouse=True)
def _senza_rete_per_la_release_overture(monkeypatch):
    """La scoperta della release Overture (STAC, poi elenco S3) non usa la rete nei test: fallisce subito e si usa RELEASE_DEFAULT con un avviso.
    I test della scoperta passano un finto `release_get` (o sostituiscono http_get)."""
    try:
        import edh_overture as ov
    except Exception:
        return

    def _niente_rete(*a, **k):
        raise OSError("rete disabilitata nei test")
    monkeypatch.setattr(ov, "http_get", _niente_rete, raising=False)


@pytest.fixture(autouse=True)
def _senza_rete_per_worldcover(monkeypatch):
    """I tasselli WorldCover (emissività per classe, attiva di base) non usano la rete nei test: _esiste fallisce subito sugli URL http(s),
    quindi senza un finto `scarica` la fonte per classe risulta non disponibile e vale Sobrino. I percorsi locali funzionano come sempre."""
    try:
        import edh_emissivita as em
    except Exception:
        return
    originale = em._esiste

    def _esiste_senza_rete(url):
        if str(url).startswith(("http://", "https://")):
            raise OSError("rete disabilitata nei test")
        return originale(url)
    monkeypatch.setattr(em, "_esiste", _esiste_senza_rete, raising=False)


@pytest.fixture(autouse=True)
def _senza_attese_per_i_nuovi_tentativi_di_rete(monkeypatch):
    """I nuovi tentativi delle letture DuckDB su rete (edh_duckdb_rete: 10, 30 e 60 s) non attendono nei test: un lettore finto che solleva un errore di rete
    ripete subito. I test dei tempi di attesa passano `attesa_s` e `sleep` espliciti."""
    try:
        import edh_duckdb_rete as dr
    except Exception:
        return
    monkeypatch.setitem(dr.CONFIG, "attesa_s", (0.0,))
