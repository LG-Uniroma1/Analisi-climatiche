# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Avanzamento a video dei download (celle 6-1 e 13-1) e delle fasi della pipeline (cella 6, 13): piano e avanzamento con dati simulati, interruzione e ripresa,
stampa non interattiva e interattiva, formato dei messaggi. Dati sintetici; i 'download' sono contati sostituendo edh_climate.carica_anno. Non provato qui: Colab reale."""
import re
import warnings

import numpy as np
import pandas as pd
import pytest

import edh_avanzamento as AV
import edh_cache as K
import edh_climate as E
import edh_performance as PF
import edh_pipeline as P
import edh_scarico as SC
import test_pipeline as TP
from test_cache_indice import Rete

warnings.simplefilter("ignore")


class Orologio:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def passa(self, s):
        self.t += s


class Testo:
    def __init__(self):
        self.parti = []

    def __call__(self, t):
        self.parti.append(t)

    @property
    def tutto(self):
        return "".join(self.parti)

    @property
    def righe(self):
        return [r for r in self.tutto.replace("\r", "\n").split("\n") if r.strip()]


@pytest.fixture
def amb(monkeypatch, tmp_path):
    K.apply()
    K.reset_stats()
    monkeypatch.setattr(K, "_sleep", lambda s: None)
    monkeypatch.setattr(K, "RISCARICA", False)
    monkeypatch.setattr(K, "PARALLELO_DOWNLOAD", 1)
    yield Rete(monkeypatch), tmp_path / "cache"
    K.restore()


# ---------------------------------------------------------------------------------------------- formato e calcoli di Avanzamento
def test_durata_leggibile():
    assert AV.formatta_durata(None) == "n.d."
    assert AV.formatta_durata(7.4) == "7 s"
    assert AV.formatta_durata(185) == "3 min 05 s"
    assert AV.formatta_durata(4320) == "1 h 12 min"


def test_riga_di_blocco_anni_mb_velocita_residuo_percentuale():
    ck, out = Orologio(), Testo()
    av = AV.Avanzamento(anni_totali=10, clock=ck, interattivo=False, intervallo_s=0, out=out)
    b = av.blocco("historical griglia fine", {y: 1 for y in range(2000, 2010)})
    for y in range(2000, 2003):
        ck.passa(60)
        b.scritto([y], 100.0)
    ultima = out.righe[-1]
    assert ultima.startswith("[scarico] historical griglia fine: 3/10 anni (30%)")
    assert "300 MB" in ultima and "1.7 MB/s" in ultima
    assert "trascorso 3 min 00 s" in ultima
    assert "residuo ~ 7 min 00 s" in ultima                      # media 60 s per anno x 7 anni mancanti
    assert "totale" not in ultima                                # un solo blocco con tutti gli anni: nessuna ripetizione


def test_totale_su_piu_blocchi_e_residuo_dalla_media():
    ck, out = Orologio(), Testo()
    av = AV.Avanzamento(anni_totali=8, clock=ck, interattivo=False, intervallo_s=0, out=out)
    a = av.blocco("historical griglia fine", {2000: 1, 2001: 1, 2002: 1, 2003: 1})
    for y in range(2000, 2004):
        ck.passa(30)
        a.scritto([y], 10.0)
    a.chiudi()
    b = av.blocco("SSP3-7.0 griglia fine", {2030: 1, 2031: 1, 2032: 1, 2033: 1})
    ck.passa(30)
    b.scritto([2030], 10.0)
    ultima = out.righe[-1]
    assert "1/4 anni (25%)" in ultima and re.search(r"totale 5/8 \(6[23]%\)", ultima)
    assert ultima.endswith("~ 1 min 30 s")                       # totale: (150 s / 5 anni) x 3 anni; blocco: 30 s x 3 anni
    av.stampa_riepilogo()
    assert "completato: 5 anni scaricati, 50 MB" in out.righe[-1]


def test_un_anno_e_completo_solo_con_tutti_i_pezzi_anche_in_parallelo():
    ck, out = Orologio(), Testo()
    av = AV.Avanzamento(anni_totali=3, clock=ck, interattivo=False, intervallo_s=0, out=out)
    b = av.blocco("x", {2000: 2, 2001: 1, 2002: 1})
    ck.passa(10)
    b.scritto([2000], 5.0)                                       # primo pezzo dell'anno 2000 (due gruppi di variabili): non e ancora completo
    assert b.fatti == 0 and "0/3 anni (0%)" in out.righe[-1]
    b.scritto([2001, 2002], 5.0)                                 # blocco di due anni insieme
    assert b.fatti == 2
    b.scritto([2000], 5.0)
    assert b.fatti == 3 and "3/3 anni (100%)" in b.linea() and "residuo ~ 0 s" in b.linea()


def test_senza_anni_completati_il_residuo_e_non_disponibile():
    ck = Orologio()
    av = AV.Avanzamento(anni_totali=5, clock=ck, interattivo=False, out=Testo())
    b = av.blocco("x", {y: 1 for y in range(5)})
    ck.passa(20)
    assert "0/5 anni (0%)" in b.linea() and "residuo ~ n.d." in b.linea()


def test_non_interattivo_righe_a_intervalli_non_una_per_anno():
    ck, out = Orologio(), Testo()
    av = AV.Avanzamento(anni_totali=25, clock=ck, interattivo=False, intervallo_s=30, out=out)
    b = av.blocco("historical griglia fine", {y: 1 for y in range(1990, 2015)})
    for y in range(1990, 2015):
        ck.passa(2)                                              # un anno ogni 2 s: 25 anni in 50 s
        b.scritto([y], 1.0)
    b.chiudi()
    righe = out.righe
    assert 3 <= len(righe) <= 6, righe                           # inizio, 1-2 intermedie, fine: non 25
    assert "\r" not in out.tutto and out.tutto.endswith("\n")
    assert "25/25 anni (100%)" in righe[-1]


def test_interattivo_una_sola_riga_che_si_aggiorna():
    ck, out = Orologio(), Testo()
    av = AV.Avanzamento(anni_totali=4, clock=ck, interattivo=True, out=out)
    b = av.blocco("x", {y: 1 for y in range(4)})
    for y in range(4):
        ck.passa(5)
        b.scritto([y], 1.0)
    b.chiudi()
    t = out.tutto
    assert t.count("\r") >= 5 and t.count("\n") == 2             # a capo solo dopo la riga di inizio e dopo quella finale
    assert t.rstrip("\n").split("\r")[-1].strip().startswith("[scarico] x: 4/4 anni (100%)")


def test_interattivo_nessun_residuo_di_riga_piu_lunga():
    out = Testo()
    s = AV.Scrittore(interattivo=True, out=out)
    s.riga("a" * 40)
    s.riga("b" * 10)
    assert out.parti[-1] == "\r" + "b" * 10 + " " * 30           # la riga piu corta cancella la precedente
    s.a_capo()
    assert out.parti[-1] == "\n"
    s.a_capo()
    assert out.tutto.count("\n") == 1                            # chiamare due volte non aggiunge righe vuote


def test_blocco_interrotto_dichiara_che_resta_in_cache():
    out = Testo()
    av = AV.Avanzamento(anni_totali=3, clock=Orologio(), interattivo=False, out=out)
    b = av.blocco("x", {1: 1, 2: 1, 3: 1})
    b.scritto([1], 1.0)
    b.chiudi(errore=True)
    b.chiudi()                                                   # idempotente
    assert "INTERROTTO" in out.righe[-1] and out.tutto.count("INTERROTTO") == 1


def test_rilevamento_interattivo_fuori_da_colab():
    assert AV.e_interattivo() is False                           # pytest: non e Colab ne un kernel Jupyter


def test_rilevamento_colab_simulato(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "google.colab", object())
    assert AV.e_interattivo() is True


# ---------------------------------------------------------------------------------------------- recorder e fasi
def test_recorder_senza_progresso_non_cambia_e_i_contatori_sono_no_op():
    PF.avanza("lettura")                                         # nessun ascoltatore: nessun effetto
    PF.pianifica("lettura", 5)
    rec = PF.ExecutionRecorder(memoria=False)
    with rec.fase("indicatori"):
        PF.avanza("indicatori")
    assert [f["fase"] for f in rec.fasi] == ["indicatori"]
    assert PF._ASCOLTATORI == [] and PF._CONTATORI == {}


def test_recorder_con_progresso_eventi_di_fase_e_contatori():
    ev = []
    rec = PF.ExecutionRecorder(memoria=False, progresso=ev.append)
    with rec.fase("estrazione", anni_storico=2):
        PF.pianifica("lettura", 3)
        for _ in PF.conta(range(3), "lettura"):
            with rec.fase("annidata"):
                pass
    with rec.fase("indicatori"):
        PF.avanza("indicatori")                                  # senza piano: totale ignoto
    tipi = [(e["evento"], e.get("fase") or e.get("nome")) for e in ev]
    assert tipi[0] == ("inizio", "estrazione") and ("piano", "lettura") in tipi
    letture = [e["fatti"] for e in ev if e["evento"] == "avanza" and e["nome"] == "lettura"]
    assert letture == [1, 2, 3] and [e["totale"] for e in ev if e["evento"] == "avanza" and e["nome"] == "lettura"] == [3, 3, 3]
    assert [e["totale"] for e in ev if e.get("nome") == "indicatori"][-1] is None
    fine = [e for e in ev if e["evento"] == "fine" and e["livello"] == 0]
    assert [e["fase"] for e in fine] == ["estrazione", "indicatori"] and all(e["durata_s"] >= 0 and e["stato"] == "ok" for e in fine)
    assert sum(1 for e in ev if e["evento"] == "avanza") == 4    # nessun evento duplicato dalle fasi annidate
    assert PF._ASCOLTATORI == []


def test_un_errore_nel_callback_non_ferma_il_calcolo():
    def guasto(e):
        raise RuntimeError("stampa rotta")
    rec = PF.ExecutionRecorder(memoria=False, progresso=guasto)
    with rec.fase("indicatori"):
        PF.avanza("indicatori")
    assert rec.fasi[0]["stato"] == "ok" and PF._ASCOLTATORI == []


def test_fase_in_errore_rimuove_l_ascoltatore_ed_emette_fine_con_errore():
    ev = []
    rec = PF.ExecutionRecorder(memoria=False, progresso=ev.append)
    with pytest.raises(ValueError):
        with rec.fase("rischio"):
            raise ValueError("x")
    assert ev[-1]["evento"] == "fine" and ev[-1]["stato"] == "errore" and PF._ASCOLTATORI == []


def test_fasi_avanzamento_formato_con_percentuali_e_residuo():
    ck, out = Orologio(), Testo()
    cb = AV.FasiAvanzamento(fasi_previste=4, clock=ck, interattivo=False, intervallo_s=0, out=out)
    rec = PF.ExecutionRecorder(memoria=False, progresso=cb, clock=ck)
    with rec.fase("estrazione"):
        PF.pianifica("lettura", 49)
        for i in range(17):
            ck.passa(2)
            PF.avanza("lettura")
    with rec.fase("indicatori"):
        ck.passa(1)
    righe = out.righe
    assert righe[0] == "[pipeline] fase 1/4 estrazione: inizio | complessivo 0% | fase 0 s | totale 0 s"
    assert any(r.startswith("[pipeline] fase 1/4 estrazione: lettura per anno 17/49 (35%) | complessivo 9% | fase 34 s | residuo ~ 1 min 04 s | totale 34 s") for r in righe), righe
    assert "[pipeline] fase 1/4 estrazione: fatto in 34 s (100%) | complessivo 25%" in righe
    assert righe[-1].startswith("[pipeline] fase 2/4 indicatori: fatto in 1 s (100%) | complessivo 50%")


def test_fasi_avanzamento_interattivo_una_riga_e_non_interattivo_a_intervalli():
    ck = Orologio()
    out_i, out_n = Testo(), Testo()
    ci = AV.FasiAvanzamento(clock=ck, interattivo=True, out=out_i)
    cn = AV.FasiAvanzamento(clock=ck, interattivo=False, intervallo_s=30, out=out_n)
    for cb in (ci, cn):
        cb({"evento": "inizio", "fase": "indicatori", "livello": 0})
        cb({"evento": "piano", "nome": "indicatori", "fatti": 0, "totale": 49})
    for i in range(1, 50):
        ck.passa(1)
        for cb in (ci, cn):
            cb({"evento": "avanza", "nome": "indicatori", "fatti": i, "totale": 49})
    for cb in (ci, cn):
        cb({"evento": "fine", "fase": "indicatori", "livello": 0, "durata_s": 49.0, "stato": "ok"})
    assert out_i.tutto.count("\r") >= 49 and out_i.tutto.count("\n") == 3
    assert 3 <= len(out_n.righe) <= 6 and "\r" not in out_n.tutto
    assert "indicatori per anno 49/49 (100%)" in out_i.tutto
    assert "fase 1 indicatori: fatto in 49 s (100%)" in out_n.righe[-1]


# ---------------------------------------------------------------------------------------------- download vero (dati simulati)
def _dati(radiazione=False):
    d = dict(h=TP._synthetic_ds((2013, 2014)), f=TP._synthetic_ds((2030, 2031), 2.5))
    if radiazione:
        d["sh"], d["sf"] = _std((2013, 2014)), _std((2030, 2031))
    return d


def _std(anni):
    import edh_radiation as R
    ds = TP._synthetic_std_rad(anni)
    for v in R.STD_WANTED:
        if v not in ds:
            ds[v] = ds["avg_sdswrf"] * 0.1
    return ds


def _scarica(cache, dati, **k):
    out = Testo()
    r = SC.scarica_modello(TP._zones(), (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), ds_hist=dati["h"], ds_fut=dati["f"],
                           ds_std_hist=dati.get("sh"), ds_std_fut=dati.get("sf"), interattivo=False, intervallo_s=0, out=out, stampa=False, **k)
    return r, out


def test_piano_modello_come_la_sezione_6(amb):
    rete, cache = amb
    pm = SC.piano_modello(TP._zones(), (2013, 2014), (2030, 2031), pad_cells=1, with_radiation=True, cache_dir=str(cache))
    assert [(b["esperimento"], b["griglia"], b["anni"], b["anni_da_scaricare"]) for b in pm["blocchi"]] == [
        ("historical", "fine", 2, 2), ("SSP3-7.0", "fine", 2, 2), ("historical", "standard", 2, 2), ("SSP3-7.0", "standard", 2, 2)]
    assert pm["anni_da_scaricare"] == 8
    pm2 = SC.piano_modello(TP._zones(), (2013, 2014), (2030, 2031), pad_cells=1, with_radiation=False, cache_dir=str(cache))
    assert [b["griglia"] for b in pm2["blocchi"]] == ["fine", "fine"]
    assert rete.chiamate == []                                   # il piano non scarica nulla


def test_scarico_poi_pipeline_senza_nessun_download_e_stessi_risultati(amb, tmp_path):
    rete, cache = amb
    dati = _dati(radiazione=True)
    r, out = _scarica(cache, dati, with_radiation=True)
    assert r["anni"] == 8 and r["gia_in_cache"] is False and r["mb"] > 0
    assert rete.anni == [2013, 2014, 2030, 2031]
    scaricate = len(rete.chiamate)
    righe = out.righe
    assert sum(1 for x in righe if "anni da scaricare" in x) == 4 and "totale 8/8 (100%)" in righe[-1]
    # sezione 6 dopo la 6-1: tutto dalla cache, nessuna lettura di rete e nessun dataset passato
    out6 = P.run_pipeline(TP._zones(), hist_window=(2013, 2014), fut_window=(2030, 2031), with_radiation=True, outdir=tmp_path / "o1", cache_dir=str(cache), pad_cells=1)
    assert len(rete.chiamate) == scaricate
    # riferimento: la pipeline che scarica da sola in una cache nuova
    rif = P.run_pipeline(TP._zones(), hist_window=(2013, 2014), fut_window=(2030, 2031), with_radiation=True, outdir=tmp_path / "o2", cache_dir=str(tmp_path / "cache2"),
                         pad_cells=1, ds_hist=dati["h"], ds_fut=dati["f"], ds_std_hist=dati["sh"], ds_std_fut=dati["sf"])
    pd.testing.assert_frame_equal(out6["climate"]["table"], rif["climate"]["table"])


def test_riavvio_salta_quanto_e_in_cache_e_lo_dichiara(amb, capsys):
    rete, cache = amb
    dati = _dati()
    _scarica(cache, dati, with_radiation=False)
    rete.reset()
    out = Testo()
    r = SC.scarica_modello(TP._zones(), (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), ds_hist=dati["h"], ds_fut=dati["f"], interattivo=False, out=out)
    assert r["anni"] == 0 and r["gia_in_cache"] is True and rete.chiamate == []
    assert "niente da scaricare" in capsys.readouterr().out


def test_interruzione_a_meta_e_ripresa_scarica_solo_il_resto(amb):
    rete, cache = amb
    dati = _dati()
    rete.errori = [None, KeyboardInterrupt()]                    # storico 2013 scritto, poi interruzione durante il 2014
    with pytest.raises(KeyboardInterrupt):
        _scarica(cache, dati, with_radiation=False)
    import edh_cache_indice as IX
    scritti = sorted(p.name[:4] for p in (cache / "anni").rglob("*.nc") if "static" not in p.name)
    assert scritti == ["2013"]                                   # solo anni completi e atomici: nessun .tmp lasciato
    assert not list(cache.rglob("*.tmp*")) and not list(cache.rglob("*.part"))
    rete.reset()
    r, _ = _scarica(cache, dati, with_radiation=False)
    assert rete.anni == [2014, 2030, 2031]                       # il 2013 non si riscarica
    assert r["anni"] == 3


def test_messaggio_di_interruzione_e_blocco_chiuso(amb, capsys):
    rete, cache = amb
    dati = _dati()
    rete.errori = [KeyboardInterrupt()]
    with pytest.raises(KeyboardInterrupt):
        SC.scarica_modello(TP._zones(), (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), ds_hist=dati["h"], ds_fut=dati["f"], interattivo=False)
    o = capsys.readouterr().out
    assert "INTERROTTO" in o and "rilancia la cella per riprendere" in o
    assert K.AVANZAMENTO is None                                 # il contesto e sempre ripristinato


def test_download_in_parallelo_conta_gli_anni_senza_perderne(amb, monkeypatch):
    rete, cache = amb
    monkeypatch.setattr(K, "PARALLELO_DOWNLOAD", 4)
    dati = _dati()
    r, out = _scarica(cache, dati, with_radiation=False)
    assert r["anni"] == 4 and "totale 4/4 (100%)" in out.righe[-1]


def test_senza_cache_per_anno_attiva_errore_chiaro(monkeypatch, tmp_path):
    K.restore()
    with pytest.raises(RuntimeError, match="cache per anno non e attiva"):
        SC.scarica_modello(TP._zones(), (2013, 2014), (2030, 2031), cache_dir=str(tmp_path))


def test_solo_scarico_non_legge_i_dati(amb):
    rete, cache = amb
    from test_cache_indice import mk, area
    ds = mk()
    raw, mask, plan = E.extract("historical", area(), variables=["t2m"], start="1990-01-01", end="1992-12-31", mode="timeseries", cache_dir=str(cache), ds=ds, stampa=False,
                                solo_scarico=True)
    assert raw is None and mask is None and plan["mode"] == "timeseries"
    assert rete.anni == [1990, 1991, 1992]
    assert not list((cache / "_viste").rglob("*.nc")) if (cache / "_viste").exists() else True    # nessuna vista costruita
    rete.reset()
    E.extract("historical", area(), variables=["t2m"], start="1990-01-01", end="1992-12-31", mode="timeseries", cache_dir=str(cache), ds=ds, stampa=False)
    assert rete.chiamate == []


# ---------------------------------------------------------------------------------------------- cella 6: fasi con percentuale
def test_pipeline_con_recorder_con_progresso_stampa_le_fasi_e_non_cambia_i_numeri(amb, tmp_path):
    rete, cache = amb
    dati = _dati(radiazione=True)
    _scarica(cache, dati, with_radiation=True)
    out = Testo()
    cb = AV.FasiAvanzamento(fasi_previste=None, interattivo=False, intervallo_s=0, out=out)
    rec = PF.ExecutionRecorder(memoria=False, progresso=cb)
    ris = P.run_pipeline(TP._zones(), hist_window=(2013, 2014), fut_window=(2030, 2031), with_radiation=True, outdir=tmp_path / "o1", cache_dir=str(cache), pad_cells=1,
                         correzione_quota=False, recorder=rec)
    testo = "\n".join(out.righe)
    for atteso in ("fase 1 zone: inizio", "estrazione: lettura per anno 1/4 (25%)", "estrazione: lettura per anno 4/4 (100%)", "indicatori: indicatori per anno 4/4 (100%)",
                   "radiazione: lettura per anno 4/4 (100%)", "radiazione: radiazione per anno 2/4 (50%)", "radiazione: radiazione per anno 4/4 (100%)",
                   "esportazione: fatto in"):
        assert atteso in testo, (atteso, testo)
    base = P.run_pipeline(TP._zones(), hist_window=(2013, 2014), fut_window=(2030, 2031), with_radiation=True, outdir=tmp_path / "o2", cache_dir=str(cache), pad_cells=1,
                          correzione_quota=False)
    pd.testing.assert_frame_equal(ris["climate"]["table"], base["climate"]["table"])
    assert PF._ASCOLTATORI == []


# ---------------------------------------------------------------------------------------------- ERA5 (sezione 13)
def _era5(anni):
    ds = TP._synthetic_ds(anni).rename({"avg_tprate": "tp"})
    return ds.assign(tp=ds["tp"] * 3.6e-3 / 1000.0 * 1000.0 / 1000.0)


def test_scarico_era5_poi_validazione_senza_download(amb, monkeypatch):
    import era5_compare as EC
    rete, cache = amb
    dati = _dati()
    era = _era5((2013, 2014))
    zone = P.prepare_zones(TP._zones())
    out = Testo()
    r = SC.scarica_era5(zone, (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), anni_max=1, blocco_anni=1, workers=1, retain_raw=False, controllo=False,
                        interattivo=False, intervallo_s=0, out=out, stampa=False, ds_hist=dati["h"], ds_era5=era)
    assert r["finestra"] == (2014, 2014) and r["anni"] == 2      # un anno di modello storico e un anno di ERA5
    assert "ERA5" in " ".join(out.righe) and "totale 2/2 (100%)" in out.righe[-1]
    monkeypatch.setattr(EC, "open_era5", lambda *a, **k: (_ for _ in ()).throw(AssertionError("apertura di ERA5 non attesa")))
    rete.reset()
    res = P.run_era5_validation(zone, hist_window=(2013, 2014), fut_window=(2030, 2031), pad_cells=1, cache_dir=str(cache), retain_raw=False, completo=False,
                                anni_max=1, blocco_anni=1, workers=1)
    assert rete.chiamate == [] and res["anni_validazione"]["finestra_validata"] == (2014, 2014)
    # riavvio della cella 13-1: niente da scaricare, nessuna apertura di ERA5
    r2 = SC.scarica_era5(zone, (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), anni_max=1, blocco_anni=1, retain_raw=False, controllo=False, interattivo=False, stampa=False)
    assert r2["gia_in_cache"] is True and rete.chiamate == []


def test_scarico_era5_stessi_numeri_della_validazione_che_scarica_da_sola(amb, tmp_path):
    rete, cache = amb
    dati = _dati()
    era = _era5((2013, 2014))
    zone = P.prepare_zones(TP._zones())
    SC.scarica_era5(zone, (2013, 2014), (2030, 2031), pad_cells=1, cache_dir=str(cache), anni_max=2, blocco_anni=1, workers=1, retain_raw=False, controllo=False,
                    interattivo=False, stampa=False, ds_hist=dati["h"], ds_era5=era)
    dopo = P.run_era5_validation(zone, hist_window=(2013, 2014), fut_window=(2030, 2031), pad_cells=1, cache_dir=str(cache), retain_raw=False, completo=False,
                                 anni_max=2, blocco_anni=1, workers=1)
    da_sola = P.run_era5_validation(zone, hist_window=(2013, 2014), fut_window=(2030, 2031), pad_cells=1, cache_dir=str(tmp_path / "altra"), retain_raw=False, completo=False,
                                    anni_max=2, blocco_anni=1, workers=1, ds_hist=dati["h"], ds_era5=era)
    pd.testing.assert_frame_equal(dopo["indicator_bias"], da_sola["indicator_bias"])


def test_scarico_era5_interrotto_riprende(amb):
    rete, cache = amb
    dati = _dati()
    era = _era5((2013, 2014))
    kw = dict(pad_cells=1, cache_dir=str(cache), anni_max=2, blocco_anni=1, workers=1, retain_raw=False, controllo=False, interattivo=False, stampa=False,
              ds_hist=dati["h"], ds_era5=era)
    rete.errori = [None, None, KeyboardInterrupt()]              # storico 2013 e 2014 scritti, ERA5 2013 interrotto
    with pytest.raises(KeyboardInterrupt):
        SC.scarica_era5(P.prepare_zones(TP._zones()), (2013, 2014), (2030, 2031), **kw)
    rete.reset()
    r = SC.scarica_era5(P.prepare_zones(TP._zones()), (2013, 2014), (2030, 2031), **kw)
    assert r["anni"] == 2 and len(rete.chiamate) == 2             # solo i due anni di ERA5 (le variabili del modello sono gia in cache)


# ---------------------------------------------------------------------------------------------- notebook
def _nb():
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    return nb, {c["id"]: "".join(c["source"]) for c in nb["cells"]}, [c["id"] for c in nb["cells"]]


def test_notebook_84_celle_ordine_e_nessun_parametro_nuovo():
    nb, src, ids = _nb()
    assert len(ids) == 84 and len(set(ids)) == 84
    assert all(c["outputs"] == [] and c["execution_count"] is None for c in nb["cells"] if c["cell_type"] == "code")
    assert ids.index("c60diag01") < ids.index("cav006000") < ids.index("c61scar001") < ids.index("c128eb1fa")
    assert ids.index("cav013000") < ids.index("c131scar01") < ids.index("c28a38d08")
    assert src["c61scar001"].startswith("#@title ▶ 6-1. Scarica i dati del modello")
    assert src["c131scar01"].startswith("#@title ▶ 13-1. Scarica i dati ERA5")
    for cid in ("c61scar001", "c131scar01"):
        assert "#@param" not in src[cid]                          # nessun parametro nuovo: solo quelli esistenti
    assert "progresso=AV.FasiAvanzamento" in src["c128eb1fa"] and "progresso=AV.FasiAvanzamento" in src["c28a38d08"] and "progresso=AV.FasiAvanzamento" in src["c6d000002"]


def test_cella_6_1_chiama_il_download_con_gli_stessi_argomenti_della_6(monkeypatch):
    _, src, _ = _nb()
    visti = {}
    monkeypatch.setattr(SC, "scarica_modello", lambda *a, **k: visti.update(a=a, k=k) or "ok")
    g = {"_richiede": lambda *n: None, "zones": "Z", "HIST_WINDOW": (1990, 2014), "FUT_WINDOW": (2026, 2049), "PAD_CELLS": 2, "WITH_RADIATION": True}
    exec(compile(src["c61scar001"], "6-1", "exec"), g)
    assert visti["a"] == ("Z", (1990, 2014), (2026, 2049)) and visti["k"] == dict(pad_cells=2, with_radiation=True, cache_dir="/content/edh_cache")
    assert g["SCARICO_MODELLO"] == "ok" and "pad_cells=PAD_CELLS" in src["c128eb1fa"]


def test_cella_13_1_con_run_era5_falso_non_scarica_e_con_vero_passa_i_parametri_esistenti(monkeypatch):
    _, src, _ = _nb()
    visti = {}
    monkeypatch.setattr(SC, "scarica_era5", lambda *a, **k: visti.update(a=a, k=k) or "ok")
    base = {"_richiede": lambda *n: None, "zones": "Z", "HIST_WINDOW": (1990, 2014), "FUT_WINDOW": (2026, 2049), "PAD_CELLS": 1, "ERA5_ANNI_MAX": 10, "ERA5_BLOCCO_ANNI": None,
            "ERA5_WORKERS": 1, "ERA5_COMPLETA": False, "RISPARMIA_RAM": True}
    exec(compile(src["c131scar01"], "13-1", "exec"), dict(base, RUN_ERA5=False))
    assert visti == {}
    g = dict(base, RUN_ERA5=True)
    exec(compile(src["c131scar01"], "13-1", "exec"), g)
    assert visti["k"] == dict(pad_cells=1, anni_max=10, blocco_anni=None, workers=1, completo=False, retain_raw=False, cache_dir="/content/edh_cache")


def test_cella_6_usa_le_stesse_chiamate_di_cache_della_6_1():
    """La 6-1 non diverge dalla 6: nessun parametro di estrazione passato nella 6 che la 6-1 non conosca (variabili, modalita, max_gb, land_only sono gli stessi di run_analysis)."""
    _, src, _ = _nb()
    for k in ("variables=", "land_only=", "max_gb="):
        assert k not in src["c128eb1fa"]                          # la cella 6 usa i predefiniti di run_pipeline: la 6-1 usa gli stessi (piano_modello)


# ---------------------------------------------------------------------------------------------- 6-1 con CACHE_SU_DRIVE
from test_cache_drive_incrementale import colab  # noqa: E402,F401  (fixture: Drive simulato con un modulo google.colab finto)


def test_scarico_con_drive_copia_ogni_anno_e_dopo_interruzione_drive_ha_gli_anni_completi(amb, colab):
    import edh_cache_drive as D
    rete, cache = amb
    mnt, _ = colab
    dati = _dati()
    D.configura(True, "edh_cache_clima")
    D.avvia(str(cache), stampa=False)
    rete.errori = [None, KeyboardInterrupt()]                    # storico 2013 completo, poi interruzione
    with pytest.raises(KeyboardInterrupt):
        _scarica(cache, dati, with_radiation=False)
    su_drive = sorted(p.name[:4] for p in (mnt / "MyDrive" / "edh_cache_clima").rglob("*.nc") if "static" not in p.name)
    assert su_drive == ["2013"]                                   # copiato prima della fine del download, senza file parziali
    assert not list((mnt / "MyDrive" / "edh_cache_clima").rglob("*.tmp*"))
    rete.reset()
    r, _ = _scarica(cache, dati, with_radiation=False)
    assert rete.anni == [2014, 2030, 2031] and r["anni"] == 3
    su_drive = sorted({p.name[:4] for p in (mnt / "MyDrive" / "edh_cache_clima").rglob("*.nc") if "static" not in p.name})
    assert su_drive == ["2013", "2014", "2030", "2031"]
