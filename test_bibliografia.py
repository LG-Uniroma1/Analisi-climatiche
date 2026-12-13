# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Coerenza formule-riferimenti-bibliografia del report Word (registro edh_bibliografia, tag in edh_report_methods.TAGS).

Falliscono: formula senza tag o con tag non valido, chiave non nel registro, voce duplicata (DOI, URL, titolo), formato non uniforme, link non https,
norma senza estremi o senza URL ufficiale, voce di letteratura mai usata, citazione nel documento Word assente dalla bibliografia e viceversa.
I link non si aprono nei test (nessuna rete): li controlla a mano tools/verifica_riferimenti.py.
"""
import re
from docx import Document
import edh_bibliografia as B
import edh_report_methods as M
import edh_report_normativa as RN

PAT_ETICHETTA_FORMULA = re.compile(r"\s\[([^\[\]]+)\]$")
HOST_UFFICIALI_NORME = ("eur-lex.europa.eu", "gazzettaufficiale.it", "normattiva.it", "rgs.mef.gov.it", "salute.gov.it", "mase.gov.it", "isprambiente.it", "istat.it", "mimit.gov.it", "ec.europa.eu", "climate.ec.europa.eu")


def _documento(tutti=True):
    """Documento Word con premessa, formule di tutti i gruppi (anche opzionali) e bibliografia, costruito come add_appendices."""
    groups = [g for g in M.GROUPS]
    order = []
    for g in groups:
        for r in g["refs"]:
            if r not in order:
                order.append(r)
    num = B.numerazione(order)
    doc = Document()
    RN.add_premessa(doc)
    doc.add_heading("Formule", 1)
    M.add_formulas(doc, groups, set(), num, 9)
    doc.add_heading("Riferimenti", 1)
    M.add_references(doc, order, num)
    return doc, groups, order, num


def test_ogni_formula_ha_un_tag_valido():
    for g in M.GROUPS:
        assert len(g["tags"]) == len(g["formulas"]) > 0, g["name"]
        for f, t in zip(g["formulas"], g["tags"]):
            chiavi, prog, defi = M.leggi_tag(t)
            assert chiavi or prog or defi, (g["name"], f)
            for k in chiavi:
                assert k in B.REG and B.REG[k]["sez"] == "L", (g["name"], k)
            assert not (defi and prog), (g["name"], t)
    assert set(M.TAGS) == {g["name"] for g in M.GROUPS}


def test_ogni_chiave_di_letteratura_e_usata():
    usate = {k for g in M.GROUPS for t in g["tags"] for k in M.leggi_tag(t)[0]}
    assert set(B.chiavi("L")) - usate == set(), "voci di letteratura mai citate da una formula"
    assert usate - set(B.REG) == set()


def test_registro_senza_duplicati_e_formato_uniforme():
    visti = {"doi": {}, "url": {}, "titolo": {}}
    for k, v in B.REG.items():
        assert v["sez"] in B.SEZIONI and v["autori"] and v["titolo"] and v["fonte"] and v["anno"] and v["metodo"], k
        assert not (v.get("doi") and v.get("url")), k
        if v.get("doi"):
            assert B.PAT_DOI.match(v["doi"]), k
        for campo, val in (("doi", v.get("doi", "").lower()), ("url", v.get("url", "").lower().rstrip("/")), ("titolo", re.sub(r"\W+", " ", v["titolo"].lower()).strip())):
            if val:
                assert val not in visti[campo], (k, visti[campo].get(val))
                visti[campo][val] = k
        testo = B.formatta(k)
        assert re.match(r"^.+ \((\d{4}[a-z]?|s\.d\.)\), .+, .+\.( https?://\S+| \[senza link: .+\])$", testo), testo
        lk = B.link(k)
        assert lk == "" or lk.startswith("https://") or k in ("bom_at", "rapetti1989"), (k, lk)   # BoM risponde 403 a https per i client automatici; il sito STSN (Rapetti e Vittorini 1989) risponde solo in http
    senza_link = [k for k in B.REG if not B.link(k)]
    assert set(senza_link) <= {"spencer", "sonntag", "huglin",
                               "demartonne1926", "lang1920", "emberger1930"}, senza_link   # citazioni bibliografiche non disponibili online, dichiarate (indici bioclimatici e mensili, sviluppo_indici)


def test_norme_con_estremi_e_link_ufficiale():
    for k in B.chiavi("N"):
        v = B.REG[k]
        assert v["tipo"] == "norma" or v["tipo"] == "atto", (k, v["tipo"])
        assert re.search(r"(\d+/\d+|n\. ?\d+|COM\(\d{4}\) ?\d+|\d{4}/\d+|\d{4})", v["titolo"] + " " + v["fonte"]), k
        assert any(h in v["url"] for h in HOST_UFFICIALI_NORME), (k, v["url"])
        assert v["url"].startswith("https://"), k


def test_premessa_cita_ogni_norma_e_fonte_dati():
    N = B.numerazione([])
    attese = {N[k] for k in B.chiavi("N") + B.chiavi("D")}
    assert attese <= RN.citazioni_usate(), attese - RN.citazioni_usate()
    assert RN.citazioni_usate() <= attese


def test_citazioni_del_documento_coincidono_con_la_bibliografia():
    doc, groups, order, num = _documento()
    testi = [p.text for p in doc.paragraphs]
    # voci in bibliografia: paragrafi «[etichetta] testo» dopo il titolo «Riferimenti»
    i = testi.index("Riferimenti")
    biblio = {}
    for t in testi[i + 1:]:
        m = re.match(r"^\[((?:N|D)?\d+)\] (.+)$", t)
        if m:
            assert m.group(1) not in biblio, f"etichetta duplicata {m.group(1)}"
            biblio[m.group(1)] = m.group(2)
    assert set(biblio) == set(num.values()), set(biblio) ^ set(num.values())
    # citazioni nelle formule: etichetta finale della riga, che contiene solo etichette di letteratura o le parole «scelta di progetto» / «definizione elementare»
    citate = set()
    n_formule = 0
    for g in groups:
        for f, t in zip(g["formulas"], g["tags"]):
            et = M.etichetta_formula(t, num)
            assert et.startswith("[") and et.endswith("]")
            n_formule += 1
            for x in re.findall(r"\b\d+\b", et):
                citate.add(x)
                assert x in biblio
    assert n_formule == sum(len(g["formulas"]) for g in groups)
    # righe «Riferimenti: [n], [m]» dei gruppi e citazioni nella premessa
    for t in testi:
        if t.startswith("Riferimenti: "):
            for x in re.findall(r"\[(\d+)\]", t):
                citate.add(x); assert x in biblio, x
    premessa = " ".join(testi[:testi.index("Formule")])
    citate_nd = set(re.findall(r"\[((?:N|D)\d+)", premessa)) | set(re.findall(r", ((?:N|D)\d+)", premessa))
    for x in citate_nd:
        assert x in biblio, x
    for x in biblio:
        if x[0] in "ND":
            assert x in citate_nd, f"{x} in bibliografia ma mai citata"
        else:
            assert x in citate, f"{x} in bibliografia ma mai citata nelle formule"
    # nessuna etichetta di formula con numero non presente
    for t in testi:
        m = PAT_ETICHETTA_FORMULA.search(t)
        if m and re.fullmatch(r"[\d, ]+(; scelta di progetto)?", m.group(1)):
            for x in re.findall(r"\d+", m.group(1)):
                assert x in biblio, (t, x)


def test_formule_di_progetto_dichiarate():
    doc, *_ = _documento()
    righe = [p.text for p in doc.paragraphs]
    assert any("[scelta di progetto]" in t for t in righe) and any("[definizione elementare]" in t for t in righe)
    # le scelte di progetto note devono essere dichiarate come tali
    tags = dict(zip([g["name"] for g in M.GROUPS], [g["tags"] for g in M.GROUPS]))
    assert "progetto" in tags["Ondate di calore"][0]                      # Tmax > 35 °C per 3 giorni
    assert all("progetto" in t for t in tags["Rischio da caldo (H × E × V)"][3:])   # pesi preimpostati e classi
    assert "progetto" in tags["Osservazioni satellitari: NDVI, temperatura superficiale (LST) e anomalia"][6]   # estremo 0,8 del verde da NDVI


def test_gruppi_opzionali_solo_con_il_contesto():
    nomi = {g["name"]: g["ctx_key"] for g in M.GROUPS if g.get("ctx_key")}
    assert set(nomi.values()) == {"sentinel", "erba_acqua", "terreno", "mobilita", "qdm", "cams", "albedo", "superfici", "emissivita"}
    assert len(nomi) == 9


def test_iso7726_e_la_terza_edizione_2025_con_nota_sul_testo_non_consultato():
    v = B.REG["iso7726"]
    assert v["anno"] == "2025" and "ISO 7726:2025" in v["titolo"] and v["url"] == "https://www.iso.org/standard/78238.html"
    assert "3a edizione" in v["fonte"] and "ottobre 2025" in v["fonte"] and "1998" in v["fonte"]
    m = v["metodo"]
    assert "fondamentali e derivate" in m and "incertezza di misura" in m          # modifiche principali dal preambolo
    assert "NON consultato" in m and "1,1e8" in m and "https://www.mdpi.com/2073-4433/17/12/1214" in m
    assert "ISO 7726:2025" in B.formatta("iso7726") and "78238" in B.formatta("iso7726")


def test_globo_usa_solo_convezione_forzata_e_la_scelta_naturale_forzata_iso_e_ininfluente_col_vento_minimo():
    """Segnalazione (10/12/2026): il codice usa solo c = 1,1e8 v^0,6/(eps D^0,4) (convezione forzata). Con v >= 0,3 m/s e D = 0,15 m
    h_forzata = 6,3 v^0,6/D^0,4 = 6,53 supera h_libera = 1,4 (|Ta-Tg|/D)^0,25 fino a circa 71 K di differenza: la scelta max() non cambierebbe il risultato."""
    import numpy as np
    import xarray as xr
    import edh_radiation as RD
    d = 0.15
    assert 6.3 * 0.3**0.6 / d**0.4 > 1.4 * (60.0 / d) ** 0.25
    assert 1.4 * (72.0 / d) ** 0.25 > 6.3 * 0.3**0.6 / d**0.4 > 1.4 * (70.0 / d) ** 0.25
    ta, tmr, v = xr.DataArray(np.array([32.0])), xr.DataArray(np.array([55.6])), xr.DataArray(np.array([2.0]))
    tg = float(RD.globe_temperature(ta, tmr, v)[0])
    c = 1.1e8 * 2.0**0.6 / (0.95 * d**0.4)
    assert abs((tg + 273.15) ** 4 + c * (tg - 32.0) - (55.6 + 273.15) ** 4) < 1e6  # equazione del globo soddisfatta (K^4, scala 1e10)
    assert abs(tg - 38.1) < 0.2
