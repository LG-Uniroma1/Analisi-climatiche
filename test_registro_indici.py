"""Test del registro unico degli indici (AC-08): coerenza con edh_indici_nuovi, edh_qualita_dati, edh_contesto_batch e documento generato."""
import os

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_contesto_batch as CB
import edh_indici_nuovi as N
import edh_qualita_dati as Q
import edh_registro_indici as R

RADICE = os.path.dirname(os.path.abspath(__file__))


def test_registro_coincide_con_dizionari_di_indici_nuovi():
    for d in (N.ETICHETTE, N.NOMI_BREVI, N.UNITA, N.DESCRIZIONI):
        assert set(R.REGISTRO) == set(d)


def test_registro_valido():
    assert R.valida() == []


def test_tipo_e_soglia_coerenti_con_qualita_dati():
    for k, r in R.REGISTRO.items():
        assert r["tipo"] in Q.SOGLIE_COMPLETEZZA, k
        assert r["soglia_completezza"] == Q.SOGLIE_COMPLETEZZA[r["tipo"]], k


def test_margini_coerenti_con_contesto_batch():
    assert R.REGISTRO["EHF_max"]["margine_batch"] == CB.MARGINI_GIORNI["ehf"]
    for k in ("WSDI", "CSDI", "CWD", "lancet_giorni", "lancet_eventi"):
        assert R.REGISTRO[k]["margine_batch"] is None and CB.MARGINI_GIORNI["sequenze"] is None


def test_percentili_dichiarano_base_quantile_e_metodo():
    for k in ("TX90p", "TN10p", "WSDI", "CSDI", "R95pTOT", "R99pTOT", "EHF_max", "lancet_giorni"):
        r = R.REGISTRO[k]
        assert r["periodo_base"] and r["quantile"] and "tipo 8" in r["metodo_quantile"], k
    for k in ("TXn", "DTR", "SDII", "ID", "GSL"):
        assert not R.REGISTRO[k]["periodo_base"] and R.REGISTRO[k]["quantile"] is None, k


def test_fonti_sono_url():
    for k, r in R.REGISTRO.items():
        assert r["fonti"] and all(f.startswith("https://") for f in r["fonti"]), k


def test_voce_e_scheda():
    s = R.scheda("TX90p")
    assert s["nome"] == N.ETICHETTE["TX90p"] and s["unita_uscita"] == N.UNITA["TX90p"] and s["descrizione"] == N.DESCRIZIONI["TX90p"]
    assert s["versione"] == "1"
    with pytest.raises(KeyError):
        R.voce("inesistente")
    s["versione"] = "x"          # la copia non modifica il registro
    assert R.REGISTRO["TX90p"]["versione"] == "1"


def test_documento_generato_aggiornato():
    p = os.path.join(RADICE, "docs", "REGISTRO_INDICI.md")
    assert os.path.exists(p), "rigenerare: python3 -c 'import edh_registro_indici as R; open(\"docs/REGISTRO_INDICI.md\",\"w\",encoding=\"utf-8\").write(R.tabella_markdown())'"
    assert open(p, encoding="utf-8").read() == R.tabella_markdown()


def test_attributi_versione_negli_indici_calcolati():
    t = pd.date_range("2000-01-01", "2004-12-31", freq="D")
    base = 15 + 10 * np.sin(2 * np.pi * (t.dayofyear - 110) / 365.25)
    tx = xr.DataArray(base + 5, coords={"time": t}, dims="time", name="tx")
    tn = xr.DataArray(base - 5, coords={"time": t}, dims="time", name="tn")
    out = N.calcola_indici_nuovi(tx, tn, base=(2000, 2002), famiglie=("etccdi",))
    assert out["TXn"].attrs["versione_definizione"] == R.REGISTRO["TXn"]["versione"]
    assert out["TX90p"].attrs["tipo_indice"] == "conteggio"
    assert out.attrs["registro_indici_versione"] == R.VERSIONE_REGISTRO
