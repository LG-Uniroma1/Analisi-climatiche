# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test del dizionario unico delle descrizioni (edh_descrizioni): copertura, lunghezza, coerenza con etichette e formule, uso nel report e nella 7b."""
import re
import warnings
import pytest
import edh_descrizioni as D
import edh_labels as L
import edh_climate as E
import edh_report_methods as RM
import edh_report_vars as V
import edh_indici_nuovi as IN
import edh_rischio_sottoindici as M
import edh_mobilita as MB
import edh_sentinel_analisi as SN
import edh_erba_acqua as EA
import edh_terreno as TR

LETTURA = re.compile(r"alt|bass|più|meno|positiv|negativ|vicin|lontan|non è un punteggio|diagnostic|informativ", re.I)
NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _universo():
    chiavi = set(L.BASE) | set(V.HOURLY)
    for var, livelli in E.THR["hours"].items():
        pref = "utci_shade" if var == "utci" else var
        chiavi |= {f"h_{pref}_ge{lv}" for lv in livelli}
    for gruppo in M.INDICATORI_PREDEFINITI.values():
        chiavi |= set(gruppo)
    chiavi |= {"h_utci_sun_ge32", "h_utci_sun_ge38", "h_wbgt_sun_ge28", "h_wbgt_sun_ge31", "h_utci_shade_tmr_ge32", "h_utci_shade_tmr_ge38", "h_tmr_sun_ge55", "h_tmr_sun_ge60"}
    chiavi |= {"utci_h_" + c[2].replace(" ", "_") for c in E.UTCI_CLASSES}
    chiavi |= {"H", "E", "V", "R", "SI_mobilita"} | {"SI_" + k for k in M.SOTTOINDICI} | {"SI_" + k for k in M.INFO} | {"SI_" + k for k in M.DESCRITTIVI}
    chiavi |= {"Z_densita_ab_km2", "Z_funzioni_sensibili", "Z_anziani_pct", "Z_impermeabilizzazione_pct", "Z_verde_pct"}
    chiavi |= {"mob_" + k for k in MB.ETICHETTE} | set(SN.COLONNE) | set(EA.COLONNE) | set(TR.COLONNE)
    return sorted(chiavi)


def test_ogni_indicatore_del_report_ha_una_descrizione():
    mancanti = [k for k in _universo() if not D.descrizione(k)]
    assert not mancanti, f"indicatori senza descrizione: {mancanti}"


def test_descrizioni_da_una_a_tre_frasi_con_lettura_e_senza_residui():
    for k in _universo():
        t = D.descrizione(k)
        assert 1 <= D.frasi(t) <= 3, (k, D.frasi(t), t)
        assert LETTURA.search(t), (k, "manca come leggerlo", t)
        assert "{" not in t and "None" not in t and not re.search(r"\bnan\b", t.lower()), (k, t)
        assert t.endswith("."), k
        assert len(t) < 520, (k, len(t))


def _formule(k):
    testo = []
    for g in RM.GROUPS:
        if k in g["exact"] or any(k.startswith(p) for p in g["prefix"]):
            testo += g["formulas"]
    return " ".join(testo)


def _numeri(t):
    return {x.replace(",", ".") for x in NUM.findall(t)}


def test_numeri_della_descrizione_coerenti_con_etichetta_e_formula_della_scheda():
    """Ogni numero scritto nella descrizione di un indicatore annuale deve comparire nell'etichetta, nella definizione o nelle formule della stessa scheda."""
    problemi = []
    for k in L.BASE:
        rif = " ".join([L.indicator_label(k), V.DESCR.get(k, ""), IN.DESCRIZIONI.get(k, ""), IN.ETICHETTE.get(k, ""), _formule(k)])
        extra = _numeri(D.descrizione(k)) - _numeri(rif)
        if extra:
            problemi.append((k, sorted(extra)))
    assert not problemi, problemi


def test_soglie_dei_conteggi_orari_coerenti_con_etichetta():
    for k in [k for k in _universo() if k.startswith("h_")]:
        t = D.descrizione(k)
        soglia = re.search(r"_ge([0-9.]+)$", k).group(1)
        assert f"{soglia} °C" in t, (k, t)
        assert soglia in L.indicator_label(k), (k, L.indicator_label(k))


def test_classi_utci_con_limiti_delle_classi():
    for lo, hi, nome in E.UTCI_CLASSES:
        t = D.descrizione("utci_h_" + nome.replace(" ", "_"))
        assert nome in t
        for x in (lo, hi):
            if abs(x) != float("inf"):
                assert f"{x:g}" in t, (nome, x)


def test_formula_del_rischio_coerente_con_la_scheda():
    assert "1/3" in " ".join(f for g in RM.GROUPS if g["risk"] for f in g["formulas"])
    assert "1/3" in D.descrizione("R")
    testo_risk = " ".join(f for g in RM.GROUPS if g["multi"] or g["risk"] for f in g["formulas"]).replace(",", ".")
    for x in _numeri(D.descrizione("H")):
        assert x in testo_risk or x in ("0", "1"), x
    t = D.descrizione("Z_funzioni_sensibili").replace(",", ".")
    assert "1.5" in t and "1.0" in t and M.CATEGORY_WEIGHTS == {"ospedale": 1.5, "scuola": 1.0, "struttura_anziani": 1.5}
    assert "0.60" in D.descrizione("H").replace(",", ".") and M.PESI_H_CALDO == {"caldo_diurno": 0.6, "caldo_notturno": 0.4}


def test_pericoli_a_parte_dichiarati_fuori_dal_rischio_complessivo():
    for k in M.PERICOLI_A_PARTE:
        assert "non entra nel rischio complessivo" in D.descrizione("SI_" + k)


def test_sat_e_mobilita_coerenti_con_le_etichette():
    for c in SN.COLONNE:
        assert D.descrizione(c)
    assert "0,2" in SN.DESCRIZIONI["sat_verde_ndvi_pct"] and "0,8" in SN.DESCRIZIONI["sat_verde_ndvi_pct"]
    assert "0,2" in D.descrizione("sat_verde_ndvi_pct") and "0,8" in D.descrizione("sat_verde_ndvi_pct")
    for k in ("tpl_cop300_pct", "tpl_cop500_pct", "tpl_cop500_rapido_pct"):
        n = re.search(r"entro (\d+) m", MB.ETICHETTE[k]).group(1)
        assert n in D.descrizione("mob_" + k), k


def test_nella_scheda_il_testo_sta_sotto_il_titolo():
    import docx
    doc = docx.Document()
    doc.add_heading("1.1 Giorni caldi", 2)
    p = D.aggiungi(doc, "very_hot_days")
    assert p is not None and p.text == D.descrizione("very_hot_days")
    assert [x.text for x in doc.paragraphs][1] == p.text
    assert D.aggiungi(doc, "chiave_inesistente") is None


def test_elenco_rischio_e_mobilita_nel_documento():
    import docx
    doc = docx.Document()
    n = D.aggiungi_elenco(doc, ["H", "E", "V", "R", "SI_caldo_diurno", "mob_tpl_cop500_pct", "chiave_inesistente"], "Intestazione:")
    assert n == 6
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "Rischio R: " in testo and "Accessibilità" not in testo and D.descrizione("SI_caldo_diurno") in testo
    assert D.etichetta_rischio("SI_caldo_diurno") == M.SOTTOINDICI["caldo_diurno"][0]


def test_la_7b_riporta_la_nota_nella_legenda():
    import edh_gridmap as G
    assert G._nota("tmean") == D.descrizione("tmean") != ""
    assert G._nota("chiave_inesistente") == ""
    assert G._descrizione("tmean") == ""       # la definizione estesa degli indici aggiuntivi resta separata
    assert "m.nota" in G._JS
