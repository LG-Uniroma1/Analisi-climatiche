# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-10: harness di validazione per distribuzioni, stagionalita, quantili, frequenze e durata degli eventi; rapporto archiviabile. Solo dati sintetici."""
import json

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_validazione as V


def _giornaliero(seed, phi=0.5, bias=0.0, anni=("1990-01-01", "2014-12-31"), amp=10.0, p_pioggia=0.3, scala_pioggia=6.0, anni_vuoti=()):
    """Serie giornaliere sintetiche: stagione sinusoidale piu rumore AR(1) standardizzato (varianza costante per ogni phi); pioggia a eventi."""
    rng = np.random.default_rng(seed)
    t = pd.date_range(*anni, freq="D")
    n = len(t)
    doy = t.day_of_year.to_numpy()
    e = rng.normal(size=n)
    z = np.zeros(n)
    for i in range(1, n):
        z[i] = phi * z[i - 1] + np.sqrt(1 - phi ** 2) * e[i]
    stag = 14 + amp * np.sin(2 * np.pi * (doy - 110) / 365.25)
    tmedia = stag + 3 * z + bias
    tx = tmedia + 5 + 1.0 * rng.normal(size=n)
    tn = tmedia - 5 + 1.0 * rng.normal(size=n)
    rr = np.where(rng.random(n) < p_pioggia, rng.gamma(0.8, scala_pioggia, n), 0.0)
    for a in anni_vuoti:
        s = t.year == a
        tx[s] = tn[s] = tmedia[s] = rr[s] = np.nan
    mk = lambda v: xr.DataArray(v, coords={"time": t}, dims="time")
    return xr.Dataset({"tx": mk(tx), "tn": mk(tn), "tmedia": mk(tmedia), "rr": mk(rr)})


def test_serie_non_sincronizzate_stessa_distribuzione_metriche_piccole_ma_rmse_grande():
    m, o = _giornaliero(1), _giornaliero(2)         # stesso clima, rumore indipendente: nessuna sincronia
    rep = V.valida(m, o, giornalieri=True)
    r = rep["risultati"]["area"]
    for v in ("tx", "tn", "tmedia"):
        d = r["variabili"][v]
        assert abs(d["distribuzione"]["bias_medio"]) < 0.2 and d["distribuzione"]["ks"] < 0.03 and d["quantili"]["errore_assoluto_medio"] < 0.4
        assert d["stagionalita"]["correlazione_climatologie"] > 0.99
    # un RMSE giornaliero sincronizzato condannerebbe un modello corretto: e proprio la metrica che l'harness NON usa
    rmse = float(np.sqrt(np.mean((m["tx"].values - o["tx"].values) ** 2)))
    assert rmse > 3.0
    blob = json.dumps(rep).lower()
    assert "rmse" not in " ".join(k.lower() for k in _chiavi(rep)) and "RMSE giornaliero sincronizzato" in rep["metriche_non_usate"]
    assert "ks_pvalue" not in blob and "p_value" not in blob


def _chiavi(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in ("metriche_non_usate", "avvertenze"):
                yield str(k)
                yield from _chiavi(v)
    elif isinstance(x, list):
        for v in x:
            yield from _chiavi(v)


def test_bias_termico_costante_si_vede_su_media_quantili_e_frequenze():
    m, o = _giornaliero(1, bias=2.0), _giornaliero(2)
    r = V.valida(m, o, giornalieri=True)["risultati"]["area"]
    d = r["variabili"]["tx"]
    assert d["distribuzione"]["bias_medio"] == pytest.approx(2.0, abs=0.25) and d["quantili"]["errore_assoluto_medio"] == pytest.approx(2.0, abs=0.35)
    assert d["distribuzione"]["ks"] > 0.05 and d["distribuzione"]["wasserstein"] == pytest.approx(2.0, abs=0.25)
    su30 = next(f for f in r["frequenze"]["soglie_fisse"] if f["condizione"] == ">= 30" and f["variabile"] == "tx")
    assert su30["differenza"] > 0       # il modello caldo ha piu giorni sopra 30 gradi
    p90 = next(f for f in r["frequenze"]["percentili_del_riferimento"] if f["variabile"] == "tx" and f["percentile_riferimento"] == 90)
    assert p90["frequenza_modello"] > 0.15 and p90["frequenza_attesa"] == pytest.approx(0.10)


def test_stagionalita_sfasata_e_ampiezza_diversa():
    o = _giornaliero(2)
    m = _giornaliero(1, amp=15.0)
    s = V.valida(m, o, giornalieri=True)["risultati"]["area"]["variabili"]["tmedia"]["stagionalita"]
    assert s["rapporto_ampiezze"] == pytest.approx(1.5, abs=0.1) and s["correlazione_climatologie"] > 0.99
    assert s["mese_massimo_modello"] == s["mese_massimo_riferimento"]
    sf = _giornaliero(1)
    sf = sf.assign_coords(time=sf["time"] + pd.Timedelta(days=90))      # stagione ritardata di tre mesi: stessa distribuzione, stagionalita diversa
    sf = sf.sel(time=slice("1990-04-01", "2014-12-31"))
    r = V.valida(sf, o, giornalieri=True)["risultati"]["area"]["variabili"]["tmedia"]
    assert r["stagionalita"]["bias_assoluto_medio"] > 5 and r["distribuzione"]["ks"] < 0.05     # distribuzione uguale, stagionalita sbagliata


def test_durata_eventi_distingue_persistenza_con_marginali_uguali():
    o = _giornaliero(2, phi=0.3)
    m = _giornaliero(1, phi=0.9)
    r = V.valida(m, o, giornalieri=True)["risultati"]["area"]
    caldo = next(e for e in r["eventi"] if e["evento"].startswith("ondate di caldo"))
    assert caldo["rapporto_durata_media"] > 1.3 and caldo["modello"]["durata_media"] > caldo["riferimento"]["durata_media"]
    assert caldo["modello"]["durata_max"] >= caldo["riferimento"]["durata_max"]
    assert abs(r["variabili"]["tmedia"]["distribuzione"]["bias_medio"]) < 0.3


def test_lunghezze_sequenze_nan_interrompe():
    mask = np.array([1, 1, 1, 0, 1, 1, 1, 1, 0, 1], bool)
    valid = np.ones(10, bool)
    assert V.lunghezze_sequenze(mask, valid).tolist() == [3, 4, 1]
    valid[1] = False                      # un NaN spezza la sequenza e non conta come evento
    assert V.lunghezze_sequenze(mask, valid).tolist() == [1, 1, 4, 1]
    assert V.lunghezze_sequenze(np.zeros(5, bool), np.ones(5, bool)).size == 0


def test_precipitazione_su_giorni_umidi_e_periodi_secchi():
    o, m = _giornaliero(2), _giornaliero(1, p_pioggia=0.15)       # il modello piove la meta
    r = V.valida(m, o, giornalieri=True)["risultati"]["area"]
    assert r["variabili"]["rr"]["frequenza_giorni_umidi"]["modello"] < 0.7 * r["variabili"]["rr"]["frequenza_giorni_umidi"]["riferimento"]
    secchi = next(e for e in r["eventi"] if e["evento"].startswith("periodi secchi"))
    assert secchi["modello"]["durata_media"] > secchi["riferimento"]["durata_media"]
    assert r["variabili"]["rr"]["distribuzione"]["n_riferimento"] < 0.5 * len(o["time"])      # solo giorni umidi


def test_variabilita_interannuale_e_anni_insufficienti():
    o, m = _giornaliero(2), _giornaliero(1)
    vi = {d["variabile"]: d for d in V.valida(m, o, giornalieri=True)["risultati"]["area"]["variabilita_interannuale"]}
    assert vi["tmedia"]["valutabile"] and vi["tmedia"]["rapporto"] == pytest.approx(1.0, abs=0.6)
    corto = _giornaliero(3, anni=("2000-01-01", "2004-12-31"))
    vc = {d["variabile"]: d for d in V.valida(corto, o, giornalieri=True)["risultati"]["area"]["variabilita_interannuale"]}
    assert not vc["tmedia"]["valutabile"] and vc["tmedia"]["rapporto"] is None


def test_periodi_diversi_e_anno_vuoto_non_diventano_zero():
    o = _giornaliero(2)
    m = _giornaliero(1, anni=("1995-01-01", "2014-12-31"), anni_vuoti=(2003,))
    rep = V.valida(m, o, giornalieri=True)
    ing = rep["ingressi"]["modello"]["area"]
    assert ing["inizio"] == "1995-01-01" and ing["variabili"]["tx"]["n_mancanti"] == 365
    r = rep["risultati"]["area"]
    assert r["variabili"]["rr"]["distribuzione"]["n_modello"] > 0
    nan_zero = _giornaliero(1, anni=("1995-01-01", "2014-12-31"), anni_vuoti=())
    frequenze = {f["indice"]: f for f in r["frequenze"]["soglie_fisse"]}
    n_anni = frequenze["giorni umidi (rr >= 1 mm)"]["anni_modello"]
    assert n_anni == 19      # l'anno 2003 e escluso dal conteggio annuo, non contato come anno con zero giorni umidi
    assert V.valida(nan_zero, o, giornalieri=True)["risultati"]["area"]["frequenze"]["soglie_fisse"][0]["anni_modello"] == 20


def test_unita_sbagliate_rifiutate():
    o = _giornaliero(2)
    kelvin = o.copy(deep=True)
    kelvin["tx"] = kelvin["tx"] + 273.15
    with pytest.raises(ValueError, match="unita"):
        V.valida(kelvin, o, giornalieri=True)
    with pytest.raises(ValueError, match="riferimento"):
        V.valida(o, kelvin, giornalieri=True)
    with pytest.raises(ValueError, match="nessuna variabile"):
        V.valida(o[["tx"]].rename(tx="x"), o[["tx"]].rename(tx="y"), giornalieri=True)


def test_rapporto_riproducibile_archiviabile_e_verificabile(tmp_path):
    m, o = _giornaliero(1, bias=1.0), _giornaliero(2)
    r1 = V.valida(m, o, {"modello": "sintetico A", "riferimento": "sintetico B", "area": "prova"}, giornalieri=True)
    r2 = V.valida(m.copy(deep=True), o.copy(deep=True), {"modello": "sintetico A", "riferimento": "sintetico B", "area": "prova"}, giornalieri=True)
    assert r1["contenuto_sha256"] == r2["contenuto_sha256"] and r1 == r2
    r3 = V.valida(_giornaliero(1, bias=1.5), o, giornalieri=True)
    assert r3["contenuto_sha256"] != r1["contenuto_sha256"]
    p = V.archivia(r1, tmp_path / "val")
    letto = json.loads((tmp_path / "val" / "validazione.json").read_text(encoding="utf-8"))
    assert letto["contenuto_sha256"] == r1["contenuto_sha256"] and V.ricalcola_impronta(letto)
    letto["risultati"]["area"]["variabili"]["tx"]["distribuzione"]["bias_medio"] = 99.0
    assert not V.ricalcola_impronta(letto)       # una modifica a mano e rilevata
    md = (tmp_path / "val" / "validazione.md").read_text(encoding="utf-8")
    assert "Rapporto di validazione" in md and r1["contenuto_sha256"] in md and "RMSE giornaliero sincronizzato" in md and "ERA5 e una rianalisi" in md
    assert "Durata degli eventi" in md and "Variabilita interannuale" in md and len(p["sha256_json"]) == 64
    assert "NaN" not in (tmp_path / "val" / "validazione.json").read_text(encoding="utf-8")


def test_tolleranze_facoltative_e_giudizio():
    m, o = _giornaliero(1, bias=2.0), _giornaliero(2)
    senza = V.valida(m, o, giornalieri=True)
    assert senza["esiti"] == [] and "alcun giudizio" in senza["giudizio"]
    con = V.valida(m, o, giornalieri=True, tolleranze={"bias_medio": {"tx": 1.0, "tn": 3.0}, "ks": 0.05, "correlazione_climatologie_min": 0.9})
    es = {(e["variabile"], e["criterio"]): e["esito"] for e in con["esiti"]}
    assert es[("tx", "bias_medio")] == "fuori" and es[("tn", "bias_medio")] == "entro" and es[("tx", "ks")] == "fuori"
    assert es[("tx", "correlazione_climatologie_min")] == "entro"
    assert "Esiti rispetto alle tolleranze" in V.rapporto_markdown(con)
    with pytest.raises(ValueError, match="tolleranze sconosciute"):
        V.valida(m, o, giornalieri=True, tolleranze={"rmse": 1.0})


def _orario(giorni_dati, seed=0, bias=0.0, ora_mancante=None):
    t = pd.date_range("2000-01-01", periods=24 * giorni_dati, freq="h")
    rng = np.random.default_rng(seed)
    doy = t.day_of_year.to_numpy(); h = t.hour.to_numpy()
    t2m = 12 + 8 * np.sin(2 * np.pi * (doy - 110) / 365.25) + 4 * np.sin(2 * np.pi * (h - 9) / 24) + bias + rng.normal(0, 1, len(t))
    pr = np.where(rng.random(len(t)) < 0.05, rng.gamma(0.8, 1.0, len(t)), 0.0)
    f = xr.Dataset({"t2m_c": ("time", t2m), "pr_mm_h": ("time", pr), "rh": ("time", 60 + 10 * rng.normal(size=len(t))), "wind10": ("time", np.abs(3 + rng.normal(size=len(t))))},
                   coords={"time": t})
    if ora_mancante is not None:
        f["t2m_c"].values[ora_mancante] = np.nan
    return f


def test_da_campi_orari_a_giornalieri_giorno_incompleto_nan():
    f = _orario(400, ora_mancante=30)           # un'ora mancante nel secondo giorno
    d = V.giornalieri_da_campi(f)
    assert set(d.data_vars) == {"tx", "tn", "tmedia", "rr", "rh", "wind10"} and d.sizes["time"] == 400
    assert np.isnan(d["tx"].values[1]) and np.isnan(d["tn"].values[1]) and np.isfinite(d["tx"].values[0]) and np.isfinite(d["rr"].values[1])   # NaN solo per la temperatura
    assert d["tx"].values[0] == pytest.approx(f["t2m_c"].values[:24].max()) and d["rr"].values[0] == pytest.approx(f["pr_mm_h"].values[:24].sum())
    assert V.giornalieri_da_campi(f, min_ore=23)["tx"].values[1] > -100      # soglia piu bassa: il giorno con 23 ore e usato


def test_orario_contro_giornaliero_stesso_rapporto():
    m, o = _orario(3 * 365, seed=1, bias=1.0), _orario(3 * 365, seed=2)
    r_or = V.valida(m, o)
    r_gi = V.valida(V.giornalieri_da_campi(m), V.giornalieri_da_campi(o), giornalieri=True)
    assert r_or["contenuto_sha256"] != "" and r_or["risultati"] == r_gi["risultati"]      # stessi risultati; cambia solo il parametro ore_minime_per_giorno
    assert r_or["parametri"]["ore_minime_per_giorno"] == 24 and r_gi["parametri"]["ore_minime_per_giorno"] is None
    assert r_or["risultati"]["area"]["variabili"]["tx"]["distribuzione"]["bias_medio"] == pytest.approx(1.0, abs=0.3)


def test_siti_multipli_e_dimensioni_non_ridotte():
    a, b = _giornaliero(1), _giornaliero(2)
    m = xr.concat([a, b], dim=pd.Index(["A", "B"], name="site"))
    o = xr.concat([_giornaliero(3), _giornaliero(4)], dim=pd.Index(["A", "B"], name="site"))
    rep = V.valida(m, o, giornalieri=True)
    assert set(rep["risultati"]) == {"A", "B"}
    with pytest.raises(ValueError, match="siti diversi"):
        V.valida(m, o.sel(site=["A"]), giornalieri=True)
    griglia = a.expand_dims(latitude=[41.9, 42.0])
    with pytest.raises(ValueError, match="dimensioni non ridotte"):
        V.valida(griglia, a, giornalieri=True)


def test_valida_da_confronto_usa_fields_m_e_fields_o():
    m, o = _orario(3 * 365, seed=1), _orario(3 * 365, seed=2)
    rep = V.valida_da_confronto({"fields_m": m, "fields_o": o}, etichette={"area": "Roma"})
    assert rep["etichette"]["riferimento"].startswith("ERA5") and rep["etichette"]["area"] == "Roma"
    with pytest.raises(ValueError, match="fields_o"):
        V.valida_da_confronto({"fields_m": m})


def test_area_del_rapporto_mai_vuota():
    """Colab mostrava «Area: -»: il rapporto riporta nome, numero di zone e rettangolo WGS84, o dichiara che l'area non e indicata."""
    import geopandas as gpd
    from shapely.geometry import box
    zone = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.45, 41.88, 12.47, 41.90), box(12.47, 41.88, 12.50, 41.91)], crs=4326)
    testo = V.descrivi_area(zone, "Roma centro")
    assert testo.startswith("Roma centro - 2 zone") and "12.45000, 41.88000, 12.50000, 41.91000" in testo
    assert V.descrivi_area(None, None) is None and V.descrivi_area(None, " ") is None
    assert "12.45000, 41.88000, 12.50000, 41.91000" in V.descrivi_area(zone.to_crs(32633))     # CRS proiettato: ricondotto a WGS84
    m, o = _orario(3 * 365, seed=1), _orario(3 * 365, seed=2)
    conf = {"fields_m": m, "fields_o": o, "area_descrizione": "Roma - 1 zona; rettangolo WGS84 (ovest, sud, est, nord): 12, 41, 13, 42"}
    rep = V.valida_da_confronto(conf)                                    # dal confronto (era5_compare)
    assert rep["etichette"]["area"].startswith("Roma - 1 zona") and "Area: Roma - 1 zona" in V.rapporto_markdown(rep)
    rep2 = V.valida_da_confronto(conf, area=zone)                         # argomento esplicito sulle zone
    assert "2 zone" in rep2["etichette"]["area"]
    rep3 = V.valida_da_confronto(conf, etichette={"area": "Area scelta"}, area=zone)   # l'etichetta esplicita non si sovrascrive
    assert rep3["etichette"]["area"] == "Area scelta"
    rep4 = V.valida_da_confronto({"fields_m": m, "fields_o": o})
    md = V.rapporto_markdown(rep4)
    assert "- Area: non indicata" in md and "- Area: -" not in md
