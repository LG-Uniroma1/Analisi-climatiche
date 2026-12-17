# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cella di configurazione essenziale e celle «⚙️ Avanzate – sezione X» del notebook (edh_config.py).

Controlla: predefiniti delle celle Avanzate = edh_config.SEZIONI; ogni cella Avanzate sta subito prima della cella che esegue la sezione;
opzioni sempre attive fissate in codice (non piu #@param); modello di rischio unico a sotto-indici (legacy rimosso il 10/12/2026); controlli dei valori;
celle rimosse assenti e celle da conservare presenti; sezione 5e senza credenziali saltata con messaggio. Solo dati sintetici, nessuna rete.
"""
import json
import re
import sys
import types
from pathlib import Path

import pytest

import edh_config as CFG

ROOT = Path(__file__).parent
NB = json.loads((ROOT / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
CELLE = NB["cells"]
IDS = [c["id"] for c in CELLE]


def _src(id_):
    return "".join(CELLE[IDS.index(id_)]["source"])


def _params(testo):
    return re.findall(r"^([A-Z][A-Z0-9_]*) = .*#@param", testo, re.M)


def _id_avanzate(sez):
    return "cav" + sez.zfill(3) + "000"


PRIMA_DI = {"2": "c02e00001", "4": "c0872dfee", "5": "c1030aa02", "5b": "c1030aa04", "5b2": "c5b2000002", "5c": "c1030aa06", "5d": "c5d0000002", "5e": "c5e000002", "5f": "c5f000002", "5g": "c5g000002",
            "6": "c128eb1fa", "6b": "c6b000002", "6c": "c6c000002", "6d": "c6d000002", "7b": "c1636027d", "8": "c18e79ab3",
            "9": "c2039bd6b", "10": "c2266c525", "11": "c241e1b60", "13": "c28a38d08"}


# celle di solo download tra le Avanzate e la cella della sezione (17/12/2026): 6-1 (modello) e 13-1 (ERA5)
INTERPOSTE = {"6": ["c61scar001"], "13": ["c131scar01"]}


def test_ogni_sezione_ha_la_sua_cella_avanzate_subito_prima_della_cella_che_la_esegue():
    assert set(PRIMA_DI) == set(CFG.ORDINE)
    for sez, cid in PRIMA_DI.items():
        i = IDS.index(_id_avanzate(sez))
        assert IDS[i + 1:i + 2 + len(INTERPOSTE.get(sez, []))] == INTERPOSTE.get(sez, []) + [cid], sez
        assert CELLE[i]["cell_type"] == "code" and CELLE[i]["outputs"] == [] and CELLE[i]["execution_count"] is None
        testo = _src(_id_avanzate(sez))
        assert testo.splitlines()[0].startswith(f"#@title ⚙️ Avanzate – sezione {sez}:") and 'display-mode: "form"' in testo.splitlines()[0]
        assert testo.splitlines()[1].startswith("#@markdown ")   # descrizione breve in italiano
        assert testo == CFG.cella(sez), f"la cella Avanzate {sez} non coincide con edh_config.cella({sez!r})"


def test_predefiniti_delle_celle_avanzate_coincidono_con_edh_config():
    for sez in CFG.ORDINE:
        g = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate", "display": lambda x: None}
        exec(compile(_src(_id_avanzate(sez)), f"avanzate_{sez}", "exec"), g)
        for n, v in CFG.predefiniti(sez).items():
            assert g[n] == v or (v == "" and g[n] is None), (sez, n)   # i percorsi vuoti diventano None
        assert (CFG.tabella(g, sez)["Predefinito"] == "sì").all(), sez


def test_parametri_essenziali_e_avanzati_non_si_sovrappongono():
    cfg = _src("c00cfg001")
    pesi = set(CFG.nomi("pesi"))
    essenziali = set(_params(cfg)) - pesi        # i pesi sono nella cella di configurazione ma sono gestiti da edh_config (sezione «pesi»)
    assert pesi <= set(_params(cfg)) and pesi, "i pesi devono stare nella cella di configurazione"
    assert CFG.cella_pesi() in cfg, "il blocco Pesi della cella di configurazione non coincide con edh_config.cella_pesi()"
    avanzati = {n for sez in CFG.ORDINE for n in CFG.nomi(sez)}
    assert not essenziali & avanzati and not pesi & avanzati
    tutti = [n for c in CELLE if c["cell_type"] == "code" for n in _params("".join(c["source"]))]
    doppi = {n for n in tutti if tutti.count(n) > 1}
    assert not doppi, f"parametri definiti in piu celle: {doppi}"
    assert essenziali == {"AOI_MODE", "LAT", "LON", "BUFFER_KM", "ADDRESS", "GEOJSON_TEXT", "HIST_START", "HIST_END", "FUT_START", "FUT_END",
                          "WITH_RADIATION", "WITH_UTCI", "IMPERVIOUS_TIF_PATH", "SHADE_SOURCE", "LOCATION_NAME", "REPORT_TITLE", "AUTHOR", "REPORT_LAYOUT", "BASEMAP_SOURCE",
                          "IMG_DPI", "RUN_CALIBRAZIONE", "RUN_INDICI_NUOVI", "RUN_MAPPE_RISCHIO", "RUN_MAPPE_DATI", "RUN_MAPPA_CELLE", "RUN_EXCEL",
                          "RUN_IMMAGINI", "RUN_CMCC", "RUN_REPORT", "RUN_ZIP", "SCARICA_FILE", "RUN_ERA5", "ERA5_COMPLETA", "RUN_TESTS", "OUTDIR", "DATI_DIR"}


def test_sempre_attivi_fissati_in_codice_e_non_piu_nel_modulo():
    cfg = _src("c00cfg001")
    for n, (v, _d) in CFG.SEMPRE_ATTIVI.items():
        assert re.search(rf"^{n} = {v!r}\s+#", cfg, re.M), n
        assert not re.search(rf"^{n} = .*#@param", cfg, re.M), n
    testo = "\n".join("".join(c["source"]) for c in CELLE if c["cell_type"] == "code")
    for n in CFG.SEMPRE_ATTIVI:
        assert not re.search(rf"^\s*{n} = (?!{CFG.SEMPRE_ATTIVI[n][0]!r})", testo, re.M), f"{n} riassegnato altrove"
    assert "VERIFICA_CATALOGO" not in json.dumps(NB, ensure_ascii=False)


def test_modello_legacy_rimosso_dal_notebook_e_dalla_configurazione():
    """Il modello standard (legacy) e la sua calibrazione a quantili non esistono piu: nessuna opzione, nessuna cella, nessun modulo."""
    testo = json.dumps(NB, ensure_ascii=False)
    for nome in ("MODELLO_RISCHIO", "import edh_calibrate_range", "calibrate_from_climate(", "CR.", "modula_rischio_legacy", "risk_legacy", "pesi_rischio_legacy", "PESO_H_UTCI_GE32", "PESO_TROPICAL_NIGHTS", "RANGE_CAL"):
        assert nome not in testo, nome
    assert "MODELLO_RISCHIO" not in CFG.predefiniti() and "PESO_H_UTCI_GE32" not in CFG.predefiniti()
    assert "c6b000003" not in [c["id"] for c in NB["cells"]]
    assert not (ROOT / "edh_calibrate_range.py").exists() and not (ROOT / "test_calibrate_range.py").exists()
    av6 = _src(_id_avanzate("6"))
    assert "PERICOLO_CAP" in av6 and "PESO_E_DENSITA" not in av6    # i pesi sono nella sezione «Pesi» della cella di configurazione
    assert "PESO_E_DENSITA" in _src("c00cfg001") and "PESO_V_VERDE" in _src("c00cfg001")


def _esegui_config(monkeypatch, **campi):
    mem = types.ModuleType("edh_memoria")
    mem.attiva_registro = lambda *a, **k: None
    mem.stampa_ram = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "edh_memoria", mem)
    testo = _src("c00cfg001")
    for n, v in campi.items():
        testo, k = re.subn(rf"^{n} = .*$", f"{n} = {v!r}", testo, count=1, flags=re.M)
        assert k == 1, n
    g = {}
    exec(compile(testo, "configurazione", "exec"), g)
    return g


def test_cella_di_configurazione_esegue_controlla_e_mostra_il_riepilogo(monkeypatch):
    mostrati = []
    ip, ipd = types.ModuleType("IPython"), types.ModuleType("IPython.display")   # IPython puo mancare fuori da Colab
    ipd.HTML = lambda s: s
    ipd.display = mostrati.append
    ip.display = ipd
    monkeypatch.setitem(sys.modules, "IPython", ip)
    monkeypatch.setitem(sys.modules, "IPython.display", ipd)
    g = _esegui_config(monkeypatch)
    assert g["HIST_WINDOW"] == (1990, 2014) and g["FUT_WINDOW"] == (2026, 2049) and g["IMPERVIOUS_TIF"] is None
    assert g["RISPARMIA_RAM"] is True and g["RISCARICA"] is False and g["RUN_MOBILITA"] is True and g["RUN_SENTINEL"] is True
    html = mostrati[-1]
    for n in ("AOI_MODE", "HIST_WINDOW", "RUN_ERA5", "ERA5_COMPLETA", "RISPARMIA_RAM", "RISCARICA", "RUN_MOBILITA", "RUN_SENTINEL", "Sempre attivi", "sotto-indici"):
        assert n in html, n
    with pytest.raises(ValueError, match="periodo storico deve stare"):
        _esegui_config(monkeypatch, HIST_START=1980)
    with pytest.raises(ValueError, match="GEOJSON_TEXT"):
        _esegui_config(monkeypatch, AOI_MODE="geojson")


def test_completa_imposta_i_predefiniti_e_i_derivati_senza_toccare_i_valori_gia_scelti():
    ns = {"PESO_V_VERDE": 0.9, "SHADE_SOURCE": "gba"}
    nuovi = CFG.completa(ns)
    assert "PESO_V_VERDE" not in nuovi and ns["PESO_V_VERDE"] == 0.9
    assert ns["MOBILITA_NEL_RISCHIO"] is True and ns["MOBILITA_PESO_E"] == 0.05 and ns["MOBILITA_PESO_V"] == 0.10
    assert ns["ERA5_ANNI_MAX"] == 10
    assert ns["BUILDINGS_PATH"] is None and ns["FRAME_PNG"] is None and ns["SERIE_CONTINUA"] is False and ns["SCALA_MAPPE_MODE"] == "periodi"
    assert ns["EXCEL_ORARIO_MODE"] == "auto" and ns["IMG_MAX_IND"] is None and ns["HEIGHT_RASTER"] is None
    assert ns["RISCARICA"] is False and ns["RISPARMIA_RAM"] is True
    for sez in CFG.ORDINE:   # i predefiniti superano tutti i controlli
        assert CFG.controlla(dict(ns, AOI_MODE="coordinate"), sez) == [], sez


@pytest.mark.parametrize("sez,modifica,messaggio", [
    ("pesi", {"PESO_V_ANZIANI": -1}, "negativi"),
    ("6", {"SENS_SPREAD": 0}, "SENS_SPREAD"),
    ("2", {"PARALLELO_DOWNLOAD": 9}, "PARALLELO_DOWNLOAD"),
    ("4", {"USER_AGENT": "INSERISCI-CONTATTO", "AOI_MODE": "indirizzo"}, "USER_AGENT"),
    ("5c", {"SHADE_SOURCE": "file"}, "BUILDINGS_PATH"),
    ("pesi", {"MOBILITA_PESO_E": -0.1}, "MOBILITA_PESO_E"),
    ("pesi", {"PESI_MOBILITA": {"sconosciuto": 1.0}}, "mobilita"),
    ("5e", {"SENTINEL_INDICATORI": ["xx"]}, "SENTINEL_INDICATORI"),
    ("5g", {"CAMS_PERIODO": [2001, 2010]}, "CAMS_PERIODO"),
    ("5g", {"CAMS_MAX_PUNTI": 0}, "CAMS_MAX_PUNTI"),
    ("5g", {"CAMS_SCOMPOSIZIONE": "si"}, "CAMS_SCOMPOSIZIONE"),
    ("pesi", {"PESI_METODO": "boh"}, "PESI_METODO"),
    ("13", {"ERA5_ANNI_MAX": 0}, "ERA5_ANNI_MAX"),
])
def test_applica_rifiuta_i_valori_non_validi_con_messaggio_chiaro(sez, modifica, messaggio):
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate"}
    CFG.completa(ns)
    ns.update(modifica)
    with pytest.raises(ValueError, match=("Pesi" if sez == "pesi" else f"Avanzate – sezione {sez}")) as e:
        CFG.applica(ns, sez, mostra=False)
    assert messaggio in str(e.value)


def test_applica_mostra_quali_parametri_sono_modificati(capsys):
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate"}
    CFG.completa(ns)
    ns["SCALA_MAPPE"] = "una scala per ogni mappa (come prima)"
    CFG.applica(ns, "7b", mostra=False)
    assert ns["SCALA_MAPPE_MODE"] == "singola"
    t = CFG.tabella(ns, "7b")
    assert t.loc[t.Parametro == "SCALA_MAPPE", "Predefinito"].iloc[0] == "no (modificato)"
    with pytest.raises(ValueError, match="parametri mancanti"):
        CFG.applica({}, "8", mostra=False)


def test_celle_rimosse_assenti_e_celle_da_conservare_presenti():
    for id_ in ("c0567e85f", "c06723842"):   # sezione 3 «Verifica del catalogo EDH»
        assert id_ not in IDS
    for id_ in ("c27a88bc0", "c28a38d08", "c13d000001", "c13d000002", "c27a88c14", "c27a88c15"):   # 13, 13a e test
        assert id_ in IDS
    assert "run_epw" not in _src("c28a38d08") and "raw_site" not in _src("c28a38d08")
    assert "lettura ok" not in _src("c6b000002")
    assert len(IDS) == len(set(IDS))


def test_cella_1b_completa_i_parametri_avanzati():
    s = _src("c02db96f4")
    assert "import edh_config as CFG" in s and "CFG.completa(globals())" in s
    assert s.index("sys.path.insert") < s.index("CFG.completa")


def test_sezione_5e_senza_credenziali_si_salta_con_un_messaggio(capsys, monkeypatch):
    import edh_albedo, edh_emissivita  # noqa: F401  (importati prima dei moduli finti: dipendono dal vero edh_sentinel anche eseguendo il file da solo)
    chiamato = []
    se = types.ModuleType("edh_sentinel")
    se.esegui = lambda *a, **k: chiamato.append(k)
    sa = types.ModuleType("edh_sentinel_analisi")
    sr = types.ModuleType("edh_sentinel_raster")      # stub anche del raster: il vero modulo legge edh_sentinel.SCL_VALIDE all'import
    raster = []
    sr.prepara = lambda zones, **k: raster.append(k) or {"extra": {}, "avvisi": [], "esiti": [], "pu_stimate": 0.0, "anno": None}
    sr.sintesi = lambda r: []
    for nome, m in (("edh_sentinel", se), ("edh_sentinel_analisi", sa), ("edh_sentinel_raster", sr)):
        monkeypatch.setitem(sys.modules, nome, m)
    import os
    g = {"_richiede": lambda *n: None, "_secret": lambda k: None, "RUN_SENTINEL": True, "zones": None, "DATI_DIR": "/tmp", "os": os,
         **CFG.predefiniti("5e")}
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g)
    out = capsys.readouterr().out
    assert g["SENTINEL"] is None and not chiamato
    assert len(raster) == 1 and raster[0]["cliente"] is None and g["RASTER_SENTINEL"] is None   # senza credenziali nessuna richiesta di rete: solo cache
    assert "mancano i Secrets CDSE_CLIENT_ID e CDSE_CLIENT_SECRET" in out and "Non è un errore" in out
    # con un solo secret: messaggio con quello mancante, ancora nessuna richiesta
    g2 = dict(g, _secret=lambda k: "x" if k == "CDSE_CLIENT_ID" else None)
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g2)
    assert "mancano i Secrets CDSE_CLIENT_SECRET" in capsys.readouterr().out and not chiamato


def test_sezione_5e_con_credenziali_chiama_sentinel_senza_riscaricare(capsys, monkeypatch):
    import os
    import edh_albedo, edh_emissivita  # noqa: F401  (importati prima dei moduli finti: dipendono dal vero edh_sentinel anche eseguendo il file da solo)
    chiamato, raster = [], []
    se = types.ModuleType("edh_sentinel")
    se.nuovo_cliente = lambda **k: types.SimpleNamespace(quota=types.SimpleNamespace(riepilogo=lambda: {"richieste_esecuzione": 3, "pu_stimate_esecuzione": 2.5}))
    se.esegui = lambda zones, **k: chiamato.append(k) or {"meta": {"avvisi": [], "stato": "ok", "soglie_ndvi": None, "quota": {"richieste_esecuzione": 0, "pu_stimate_esecuzione": 0}}, "tab": None}
    sa = types.ModuleType("edh_sentinel_analisi")
    sa.aggiungi_a_zone = lambda z, t: z
    sa.disponibili = lambda z: []
    sr = types.ModuleType("edh_sentinel_raster")
    sr.prepara = lambda zones, **k: raster.append(k) or {"extra": {"ndvi": ("da", "crs")}, "avvisi": ["avviso di prova"], "esiti": [], "pu_stimate": 1.0, "anno": 2026}
    sr.sintesi = lambda r: ["NDVI prova"]
    piano, pianificato = {"passi_serie": {"ndvi": 10.0}, "voci": []}, []
    sp = types.ModuleType("edh_sentinel_piano")
    sp.pianifica = lambda zones, **k: pianificato.append(k) or piano
    se.riepilogo_passi = lambda p: ["NDVI prova: passo 10 m"]
    se.aggiorna_meta = lambda meta, cli, rr: meta.__setitem__("quota", cli.quota.riepilogo()) or meta
    for nome, m in (("edh_sentinel", se), ("edh_sentinel_analisi", sa), ("edh_sentinel_raster", sr), ("edh_sentinel_piano", sp)):
        monkeypatch.setitem(sys.modules, nome, m)
    for k in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"):
        monkeypatch.setenv(k, "x")      # il valore e poi ripristinato: la cella scrive i Secrets in os.environ
        monkeypatch.delenv(k)
    g = {"_richiede": lambda *n: None, "_secret": lambda k: "finto", "RUN_SENTINEL": True, "zones": "Z", "DATI_DIR": "/tmp", "os": os, **CFG.predefiniti("5e")}
    assert g["SENTINEL_RASTER"] is True                      # predefinito: raster attivi
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g)
    assert len(chiamato) == 1 and chiamato[0]["riscarica"] is False and g["SENTINEL"]["meta"]["stato"] == "ok"
    assert len(raster) == 1 and raster[0]["cliente"] is chiamato[0]["cliente"] and chiamato[0]["cliente"] is not None   # una sola Quota condivisa
    assert g["RASTER_SENTINEL"] == {"ndvi": ("da", "crs")} and g["SENTINEL"]["meta"]["quota"]["richieste_esecuzione"] == 3
    # il piano di PU e dei passi e fatto una volta, prima delle richieste, e condiviso da serie (5e) e raster (7b)
    assert len(pianificato) == 1 and pianificato[0]["con_albedo"] is True and pianificato[0]["cliente"] is chiamato[0]["cliente"] and pianificato[0]["riscarica"] is False
    assert chiamato[0]["piano"] is piano and raster[0]["piano"] is piano
    out = capsys.readouterr().out
    assert "Passo e PU: NDVI prova: passo 10 m" in out
    assert "finto" not in out and "Raster satellitare: NDVI prova" in out and "AVVISO raster satellitare: avviso di prova" in out and "Emissività" in out   # i valori dei Secrets non sono stampati
    assert g["_cli"] is None and g["_cred"] is None
    # SENTINEL_RASTER = False: nessuna richiesta di raster e nessun livello
    assert g["ALBEDO_FONTE"] == "sentinel2" and raster[0]["con_albedo"] is True   # albedo Sentinel-2 predefinita: stessa richiesta, banda in più
    assert g["ALBEDO"]["stato"] == "modello"                  # il finto risultato non ha la banda: ripiego dichiarato
    assert g["EMISSIVITA_COSTRUITO"] == "auto" and raster[0]["con_emissivita"] is True   # emissività a catena (CLMS, ISPRA, WorldCover) predefinita: banda in più nella stessa richiesta Landsat
    assert g["EMISSIVITA"]["stato"] == "sobrino" and g["EMISSIVITA"]["scelta_usata"] == "sobrino"   # il finto risultato non ha la banda: ripiego dichiarato
    g2 = dict(g, SENTINEL_RASTER=False, ALBEDO_FONTE="modello", EMISSIVITA_COSTRUITO="nessuno")
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g2)
    assert len(raster) == 1 and g2["RASTER_SENTINEL"] is None and g2["ALBEDO"]["stato"] == "non_richiesto" and g2["EMISSIVITA"]["stato"] == "non_richiesto"
    # senza raster ma con albedo Sentinel-2: la composita si richiede lo stesso, solo per l'albedo
    g3 = dict(g, SENTINEL_RASTER=False)
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g3)
    assert len(raster) == 2 and raster[1]["con_albedo"] is True and raster[1]["indicatori"] == []
    g4 = dict(g, SENTINEL_RASTER=False, ALBEDO_FONTE="modello")           # solo l'emissività: la composita si richiede lo stesso, con la sola LST
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g4)
    assert len(raster) == 3 and raster[2]["con_emissivita"] is True and raster[2]["con_albedo"] is False and raster[2]["indicatori"] == []


def test_sezione_5e_passa_alla_catena_l_esito_clms_il_suolo_ispra_e_l_italia(capsys, monkeypatch):
    import os
    import edh_albedo, edh_emissivita as EM  # noqa: F401
    preso = []
    sr = types.ModuleType("edh_sentinel_raster")
    chiamate = []
    sr.prepara = lambda zones, **k: chiamate.append(k) or {"extra": {}, "avvisi": [], "esiti": [], "pu_stimate": 0.0, "anno": 2026, "emissivita": None}
    sr.sintesi = lambda r: []
    se = types.ModuleType("edh_sentinel")
    se.nuovo_cliente = lambda **k: types.SimpleNamespace(quota=types.SimpleNamespace(riepilogo=lambda: {"richieste_esecuzione": 0, "pu_stimate_esecuzione": 0}))
    se.esegui = lambda zones, **k: {"meta": {"avvisi": [], "stato": "ok", "soglie_ndvi": None, "quota": {"richieste_esecuzione": 0, "pu_stimate_esecuzione": 0}}, "tab": None}
    sa = types.ModuleType("edh_sentinel_analisi")
    sa.aggiungi_a_zone = lambda z, t: z
    sa.disponibili = lambda z: []
    sp = types.ModuleType("edh_sentinel_piano")
    sp.pianifica = lambda zones, **k: {"passi_serie": {}, "voci": []}
    se.riepilogo_passi = lambda p: []
    se.aggiorna_meta = lambda meta, cli, rr: meta
    for nome, m in (("edh_sentinel", se), ("edh_sentinel_analisi", sa), ("edh_sentinel_raster", sr), ("edh_sentinel_piano", sp)):
        monkeypatch.setitem(sys.modules, nome, m)
    orig = EM.prepara
    monkeypatch.setattr(EM, "prepara", lambda *a, **k: preso.append((a, k)) or orig(*a, **k))
    for k in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"):
        monkeypatch.setenv(k, "x")
        monkeypatch.delenv(k)
    esito = {"stato": "ispra", "path": None, "dettaglio": "Secret CLMS_SERVICE_KEY assente"}
    suolo = {"codes": [[1]], "x0": 0.0, "y_top": 0.0, "res": 10.0, "crs": 32632}
    g = {"_richiede": lambda *n: None, "_secret": lambda k: "finto", "RUN_SENTINEL": True, "zones": "Z", "DATI_DIR": "/tmp", "os": os, **CFG.predefiniti("5e"),
         "IMPERV_ESITO": esito, "SOIL": {"soil": suolo}, "IST": {"location": {"comune": "Roma"}}}
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g)
    (a, k), = preso
    assert a[2] == "auto" and k["clms"] is esito and k["suolo"] is suolo and k["in_italia"] is True and g["EMISSIVITA"]["tentativi"] == []   # nessuna fonte letta senza raster LST
    # senza i risultati della sezione 5 (celle non eseguite) o fuori dall'Italia: nessun errore, in_italia sconosciuto
    g2 = {key: v for key, v in g.items() if key not in ("IMPERV_ESITO", "SOIL", "IST")}
    g2["EMISSIVITA_COSTRUITO"] = "clms"
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g2)
    assert preso[1][1]["clms"] is None and preso[1][1]["suolo"] is None and preso[1][1]["in_italia"] is None
    # «sobrino» (nome precedente) = nessuno: nessuna seconda banda nella richiesta Landsat
    g3 = dict(g, EMISSIVITA_COSTRUITO="sobrino")
    exec(compile(_src("c5e000002"), "cella_5e", "exec"), g3)
    assert chiamate[-1]["con_emissivita"] is False and g3["EMISSIVITA"]["stato"] == "non_richiesto" and g3["EMISSIVITA"]["scelta"] == "nessuno"
    assert chiamate[0]["con_emissivita"] is True


def _g_5g(chiave, **extra):
    import os
    import pandas as pd
    return {"_richiede": lambda *n: None, "_secret": lambda k: chiave, "RUN_CAMS": True, "WITH_RADIATION": True, "HIST_WINDOW": (1995, 2014), "zones": "Z", "DATI_DIR": "/tmp", "os": os,
            "display": lambda x: None, **CFG.predefiniti("5g"), **extra}


def test_sezione_5g_senza_chiave_si_salta_con_un_messaggio_e_senza_richieste(capsys):
    g = _g_5g(None)
    exec(compile(_src("c5g000002"), "cella_5g", "exec"), g)
    out = capsys.readouterr().out
    assert g["CAMS"]["stato"] == "non_attivo" and g["CAMS"]["curva"] is None and g["CAMS"]["richieste"] == 0
    assert "ADS_API_KEY" in out and "Erbs" in out and "Non è un errore" in out
    g2 = _g_5g("x", RUN_CAMS=False)
    exec(compile(_src("c5g000002"), "cella_5g", "exec"), g2)
    assert g2["CAMS"] is None and "RUN_CAMS = False" in capsys.readouterr().out
    g3 = _g_5g("x", WITH_RADIATION=False)
    exec(compile(_src("c5g000002"), "cella_5g", "exec"), g3)
    assert g3["CAMS"] is None and "WITH_RADIATION" in capsys.readouterr().out


def test_sezione_5g_con_chiave_chiama_cams_senza_riscaricare_e_senza_stampare_la_chiave(capsys, monkeypatch):
    import edh_cams as CAM
    chiamato = []
    monkeypatch.setattr(CAM, "esegui", lambda zones, **k: chiamato.append(k) or {"stato": "errore", "messaggio": "x", "avvisi": ["a"], "curva": None})
    g = _g_5g("chiave-segreta-123")
    exec(compile(_src("c5g000002"), "cella_5g", "exec"), g)
    assert len(chiamato) == 1 and chiamato[0]["riscarica"] is False and chiamato[0]["chiave"] == "chiave-segreta-123" and chiamato[0]["max_punti"] == 4
    assert chiamato[0]["timeout_s"] == 900 and chiamato[0]["usa_curva"] is True and chiamato[0]["periodo"] is None and chiamato[0]["hist_window"] == (1995, 2014)
    assert "chiave-segreta-123" not in capsys.readouterr().out
    g2 = _g_5g("k", CAMS_PERIODO=[2010, 2020])
    exec(compile(_src("c5g000002"), "cella_5g", "exec"), g2)
    assert str(chiamato[-1]["periodo"][0]) == "2010-01-01" and str(chiamato[-1]["periodo"][1]) == "2020-12-31"


def test_cams_passata_alla_pipeline_e_al_report():
    assert 'cams=globals().get("CAMS")' in _src("c128eb1fa") and 'cams=out["climate"].get("cams")' in _src("c241e1b60")
    assert IDS.index("c5g000002") < IDS.index("c128eb1fa") and IDS.index("c5f000002") < IDS.index("cav05g000") < IDS.index("c5g000002")
    assert "RUN_CAMS" in CFG.SEMPRE_ATTIVI and "cdsapi" in _src("c02a00001")


def test_validazione_era5_prima_del_report_e_stato_qdm_passato():
    """13a e 13 stanno prima della 11: il report trova validazione.json alla prima esecuzione; la 13 passa out["qdm"] al report."""
    pos = {i: IDS.index(i) for i in ("c2266c525", "c13d000001", "c13d000002", "c27a88bc0", "cav013000", "c28a38d08", "c23e50d52", "c241e1b60", "c26413b00")}
    assert pos["c2266c525"] < pos["c13d000001"] < pos["c13d000002"] < pos["c27a88bc0"] < pos["cav013000"] < pos["c28a38d08"] < pos["c23e50d52"] < pos["c241e1b60"] < pos["c26413b00"]
    assert 'out["qdm"] = P.stato_qdm(era5_res)' in _src("c28a38d08")
    assert "validazione=(VALIDAZIONE_PERCORSO or None)" in _src("c241e1b60") and "VALIDAZIONE_PERCORSO" in CFG.nomi("11")


def test_stato_qdm():
    import edh_pipeline as P
    assert P.stato_qdm({"correction_effect": None}) is False and P.stato_qdm(None) is False
    assert P.stato_qdm({"correction_effect": object()}) is True


def test_run_era5_validation_completa_valorizza_qdm(tmp_path):
    import edh_pipeline as P
    from test_pipeline import _synthetic_ds, _zones
    z = P.prepare_zones(_zones())
    ds_h, ds_f = _synthetic_ds((2013, 2014)), _synthetic_ds((2030, 2031), temp_offset=2.0)
    ds_e = ds_h.drop_vars("avg_tprate").assign(tp=ds_h["avg_tprate"] * 3.6)
    res = P.run_era5_validation(z, hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=tmp_path / "c", ds_hist=ds_h, ds_fut=ds_f, ds_era5=ds_e)
    assert res["correction_effect"] is not None and res["qdm"] is True


def test_tcd_year_auto_predefinito_e_anno_numerico_valido():
    p = CFG.predefiniti("5")
    assert p["TCD_YEAR"] == "auto"
    assert CFG.controlla(dict(p), "5") == []
    assert CFG.controlla(dict(p, TCD_YEAR="2023"), "5") == [] and CFG.controlla(dict(p, TCD_YEAR=2024), "5") == []
    for x in ("2017", 2012, "domani", None):
        assert any("TCD_YEAR" in e for e in CFG.controlla(dict(p, TCD_YEAR=x), "5")), x
    ns = dict(p, TCD_YEAR="2023")
    CFG.deriva(ns, "5")
    assert ns["TCD_YEAR"] == 2023
    ns = dict(p)
    CFG.deriva(ns, "5")
    assert ns["TCD_YEAR"] == "auto"
    riga = [r for r in CFG.cella("5").splitlines() if r.startswith("TCD_YEAR")][0]
    assert '#@param ["auto", "2025"' in riga and "allow-input: true" in riga


def test_pesi_della_cella_di_configurazione_coincidono_con_i_predefiniti_e_sono_validi():
    testo = _src("c00cfg001")
    pred = CFG.predefiniti("pesi")
    for n, v in pred.items():
        m = re.search(rf"^{re.escape(n)} = (.+?)(?:\s+#.*)?$", testo, re.M)
        assert m, n
        assert eval(m.group(1)) == v, n
    ns = dict(pred)
    assert CFG.controlla(ns, "pesi") == []


# ---------------------------------------------------------------- moduli del notebook: checkbox e menu a tendina
_RIGA_PARAM = re.compile(r"^([A-Z][A-Z0-9_]*) = (.*?)\s*#@param\s*(.*?)(?:\s{2,}#.*)?$", re.M)


def _tutti_i_parametri():
    """(nome, valore scritto, annotazione) di ogni #@param del notebook, celle di configurazione e Avanzate comprese."""
    out = []
    for c in CELLE:
        if c["cell_type"] == "code":
            out += [(m.group(1), m.group(2).strip(), m.group(3).strip()) for m in _RIGA_PARAM.finditer("".join(c["source"]))]
    return out


def test_tutti_i_booleani_del_notebook_sono_checkbox():
    par = _tutti_i_parametri()
    assert len(par) > 80
    for n, v, a in par:
        if v in ("True", "False"):
            assert a.startswith('{type:"boolean"}'), f"{n}: booleano senza checkbox ({a})"
        if a.startswith('{type:"boolean"}'):
            assert v in ("True", "False"), f"{n}: checkbox con valore non booleano ({v})"
    # nessun booleano assegnato fuori dai #@param, salvo le opzioni fissate in codice (SEMPRE_ATTIVI)
    for c in CELLE:
        if c["cell_type"] != "code":
            continue
        for m in re.finditer(r"^([A-Z][A-Z0-9_]*) = (True|False)\b(?!.*#@param)", "".join(c["source"]), re.M):
            assert m.group(1) in CFG.SEMPRE_ATTIVI, f"{m.group(1)}: booleano senza checkbox e non fissato in SEMPRE_ATTIVI"


def test_le_scelte_tra_valori_discreti_sono_menu_a_tendina():
    par = {n: (v, a) for n, v, a in _tutti_i_parametri()}
    menu = {"AOI_MODE", "SHADE_SOURCE", "BASEMAP_SOURCE", "PESI_METODO", "AOI_BASEMAP", "TCD_YEAR", "CLMS_RISOLUZIONE", "ORDINE_BBOX", "RISK_METHOD",
            "CAL_MODE", "SCALA_MAPPE", "EXCEL_ORARIO", "SERIE_CMCC", "PARALLELO_DOWNLOAD", "ADDRESS_PICK", "INDICI_LANCET_MIN_GIORNI", "ERA5_WORKERS"}
    for n in menu:
        assert n in par, f"{n}: parametro assente"
        assert par[n][1].startswith("["), f"{n}: scelta discreta senza menu a tendina ({par[n][1]})"
    for n, (v, a) in par.items():
        if a.startswith("["):
            opzioni = a[: a.index("]") + 1]
            assert str(eval(v)) in [str(x) for x in eval(opzioni)], f"{n}: il valore predefinito non e tra le opzioni"
    # la sezione dei predefiniti (edh_config) coincide con le annotazioni del notebook
    for sez in CFG.TUTTE:
        for riga in CFG.SEZIONI[sez]["parametri"]:
            if not isinstance(riga, tuple):
                continue
            nome, pre, ann = riga[:3]
            if nome in par:
                assert par[nome][1] == ann, f"{nome}: annotazione diversa da edh_config"


def test_menu_discreti_validati_da_controlla():
    base = CFG.predefiniti("5")
    assert base["ORDINE_BBOX"] == "WNES" and CFG.controlla(base, "5") == []
    assert any("ORDINE_BBOX" in e for e in CFG.controlla(dict(base, ORDINE_BBOX="ESWN"), "5"))
    assert any("INDICI_LANCET_MIN_GIORNI" in e for e in CFG.controlla(dict(CFG.predefiniti("6c"), INDICI_LANCET_MIN_GIORNI=4), "6c"))
    assert any("ADDRESS_PICK" in e for e in CFG.controlla(dict(CFG.predefiniti("4"), ADDRESS_PICK=7), "4"))


def test_celle_avanzate_rimettono_il_repository_nel_percorso_dopo_un_riavvio_del_runtime(tmp_path):
    """Dopo un riavvio del runtime (per esempio per RAM esaurita con ERA5_COMPLETA = True) sys.path non contiene piu il repository, aggiunto solo dalla cella 1b:
    la prima cella Avanzate falliva con «ModuleNotFoundError: No module named 'edh_config'». Ogni cella Avanzate ora rimette il repository nel percorso."""
    import subprocess
    avanzate = [c for c in CELLE if c["id"].startswith("cav")]
    assert len(avanzate) == 20
    for c in avanzate:
        src = "".join(c["source"])
        assert src.count("import edh_config as CFG") == 1
        assert src.index('sys.path.insert(0, "/content/Analisi-climatiche")') < src.index("import edh_config as CFG"), c["id"]
    finto = tmp_path / "Analisi-climatiche"
    finto.symlink_to(ROOT, target_is_directory=True)       # nel sandbox non esiste /content: il percorso di Colab e sostituito da un collegamento al repository
    codice = _src("cav013000").replace("/content/Analisi-climatiche", str(finto))
    prova = ("import os, sys\nos.chdir(%r)\nsys.path = [p for p in sys.path if p not in ('', %r) and os.path.abspath(p) != %r]\n"
             "assert 'edh_config' not in sys.modules\nexec(compile(%r, 'cav013', 'exec'), {})\nprint('OK', str(%r) in sys.path)\n") % (str(tmp_path), str(ROOT), str(ROOT), codice, str(finto))
    env = {k: v for k, v in __import__("os").environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-c", prova], capture_output=True, text=True, env=env, cwd=str(tmp_path))
    assert r.returncode == 0 and "OK True" in r.stdout, r.stdout + r.stderr
    # la stessa cella senza la correzione (il repository non nel percorso) darebbe l'errore osservato in Colab
    senza = codice.replace('sys.path.insert(0, "%s")' % finto, "pass")
    r2 = subprocess.run([sys.executable, "-c", prova.replace(repr(codice), repr(senza))], capture_output=True, text=True, env=env, cwd=str(tmp_path))
    assert r2.returncode != 0 and "No module named 'edh_config'" in r2.stderr
