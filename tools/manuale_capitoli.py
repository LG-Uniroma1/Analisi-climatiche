# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Contenuto del manuale del software (docs/MANUALE_SOFTWARE.docx): funzioni di supporto, tabelle lette dal codice, figure.

Il testo dei capitoli è in tools/manuale_testo.py. Qui ci sono gli strumenti comuni:
- tabella(), formula(), figura(), nota(): Markdown per pandoc (formule in LaTeX, poi equazioni Word);
- cit(): citazioni con la stessa numerazione della bibliografia del report (edh_bibliografia);
- tabelle generate dal codice: parametri della configurazione e delle celle «Avanzate», pesi e range dei sotto-indici,
  E e V, mobilità, soglie, classi, moduli, test, catalogo delle formule del report, bibliografia;
- figure disegnate con matplotlib (architettura, modello di rischio, scala del pericolo) e figure di esempio in docs/manuale_figure.
"""
import ast
import datetime as _dt
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIG_REPO = ROOT / "docs" / "manuale_figure"
NOTEBOOK = ROOT / "pipeline_unica_edh.ipynb"

import edh_bibliografia as B          # noqa: E402
import edh_climate as CL             # noqa: E402
import edh_config as CFG             # noqa: E402
import edh_labels as LAB             # noqa: E402
import edh_report_methods as RM      # noqa: E402
import edh_rischio_sottoindici as RS  # noqa: E402
import edh_risk_norm as RN           # noqa: E402
import edh_scala_pericolo as SP      # noqa: E402

NUMERI = B.numerazione(B.chiavi("L"))
_CONT = {"tab": 0, "fig": 0}


def azzera():
    _CONT["tab"] = 0
    _CONT["fig"] = 0


# ---------------------------------------------------------------------------------------------------- formato
def num(x, dec=None):
    """Numero in formato italiano (virgola decimale)."""
    if isinstance(x, bool):
        return "sì" if x else "no"
    if isinstance(x, int):
        return f"{x:,}".replace(",", ".") if abs(x) >= 10000 else str(x)
    if isinstance(x, float):
        if x == float("inf"):
            return "∞"
        if dec is None:
            s = f"{x:.6g}"
        else:
            s = f"{x:.{dec}f}"
        if "e" in s:
            return s.replace(".", ",")
        intero, _, decim = s.partition(".")
        if abs(x) >= 10000:
            intero = f"{int(intero):,}".replace(",", ".")
        return intero + ("," + decim if decim else "")
    return str(x)


_ACCENTI = {"vulnerabilita": "vulnerabilità", "citta": "città", "qualita": "qualità", "mobilita": "mobilità", "attivita": "attività",
            "perche": "perché", "gia": "già", "piu": "più", "sensibilita": "sensibilità", "umidita": "umidità", "capacita": "capacità",
            "accessibilita": "accessibilità", "validita": "validità", "modalita": "modalità", "unita": "unità", "aridita": "aridità",
            "densita": "densità", "continuita": "continuità", "velocita": "velocità", "possibilita": "possibilità", "proprieta": "proprietà",
            "localita": "località", "intensita": "intensità", "comodita": "comodità", "quantita": "quantità", "verra": "verrà",
            "sara": "sarà", "cosi": "così", "puo": "può", "pero": "però", "poiche": "poiché", "affinche": "affinché", "finche": "finché",
            "identita": "identità", "priorita": "priorità", "eta": "età", "necessita": "necessità", "variabilita": "variabilità",
            "probabilita": "probabilità", "affidabilita": "affidabilità", "disponibilita": "disponibilità", "criticita": "criticità"}
_ACC_RE = re.compile(r"\b(" + "|".join(sorted(_ACCENTI, key=len, reverse=True)) + r")\b", re.IGNORECASE)


def accenti(s):
    """Il codice scrive spesso senza accenti (vulnerabilita, piu): nel manuale si rimettono."""
    def _r(m):
        w = _ACCENTI[m.group(1).lower()]
        return w.capitalize() if m.group(1)[0].isupper() else w
    # i nomi di file e percorsi (docs/MOBILITA.md) restano come sono
    parti = re.split(r"(\S+\.(?:md|py|json|ipynb|csv|xlsx|docx|toml)\b)", s)
    return "".join(p if i % 2 else _ACC_RE.sub(_r, p) for i, p in enumerate(parti))


def esc(s):
    s = accenti(str(s)).replace("|", "\\|").replace("\n", " ")
    s = s.replace("*", "\\*").replace("_", "\\_") if "`" not in s else s
    return s


def codice(s):
    return f"`{s}`"


def cit(*chiavi):
    """Rimando alla bibliografia del capitolo 11: «[4]», «[N1]», «[D13]»; chiavi sconosciute -> errore (niente riferimenti inventati)."""
    out = []
    for k in chiavi:
        if k not in NUMERI:
            raise KeyError(f"riferimento sconosciuto: {k}")
        out.append(NUMERI[k])
    return "[" + ", ".join(out) + "]"


def tabella(didascalia, intestazione, righe, larghezze=None):
    """Tabella pipe di pandoc; le larghezze relative si ottengono con trattini proporzionali (righe > 72 caratteri)."""
    _CONT["tab"] += 1
    n = len(intestazione)
    larghezze = larghezze or [1] * n
    tot = sum(larghezze)
    sep = "|" + "|".join("-" * max(3, int(round(120 * w / tot))) for w in larghezze) + "|"
    linee = ["| " + " | ".join(esc(h) for h in intestazione) + " |", sep]
    for r in righe:
        linee.append("| " + " | ".join(c if isinstance(c, _Grezzo) else esc(c) for c in r) + " |")
    return "\n".join(linee) + f"\n\nTable: Tabella {_CONT['tab']}. {didascalia}\n\n"


class _Grezzo(str):
    """Testo di cella già in Markdown (codice o formula): non va protetto."""


def grezzo(s):
    return _Grezzo(s)


def formula(latex, dove=None, fonte=None, unita=None):
    """Equazione in display, poi la legenda dei simboli e la fonte.

    Più formule separate da \\qquad vanno su righe distinte (matrice di equazioni centrata): LibreOffice non rende lo spazio \\qquad e
    mostra i segni di allineamento «&», che genera_manuale toglie dalle matrici di equazioni."""
    if r"\qquad" in latex:
        corpo = latex.replace(r"\begin{aligned}", "").replace(r"\end{aligned}", "")
        latex = r"\begin{aligned} " + corpo.replace(r"\qquad", r" \\ ") + r" \end{aligned}"
    out = f"$$\n{latex}\n$$\n\n"
    if dove:
        out += "dove: " + "; ".join(dove) + ".\n\n"
    if unita:
        out += f"Unità: {unita}.\n\n"
    if fonte:
        out += f"Fonte: {fonte}.\n\n"
    return out


def figura(file, didascalia, larghezza_cm=15):
    _CONT["fig"] += 1
    return f"![Figura {_CONT['fig']}. {didascalia}]({file}){{width={larghezza_cm}cm}}\n\n"


def nota(titolo, testo):
    return f"> **{titolo}** {testo}\n\n"


def elenco(voci):
    return "\n".join(f"- {v}" for v in voci) + "\n\n"


def stato(chiave):
    """Livello di verifica, sempre dichiarato con le stesse parole."""
    return {"sandbox": "provato in sandbox con dati sintetici",
            "reale": "provato in sandbox con dati reali scaricati",
            "colab": "provato in Colab",
            "no": "non provato"}[chiave]


# ---------------------------------------------------------------------------------------------------- informazioni
def info_versione():
    try:
        h = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cs"], capture_output=True, text=True, check=True).stdout.split()
        versione = f"commit {h[0]} del {h[1]}" if len(h) == 2 else "n.d."
    except Exception:
        versione = "n.d."
    return {"versione": versione, "data": _dt.date.today().strftime("%d/%m/%Y")}


# ---------------------------------------------------------------------------------------------------- configurazione
def _celle():
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]


def _senza_simboli(s):
    s = re.sub(r"[\U00010000-\U0010FFFF\u2190-\u2BFF\uFE0F]", "", s)
    return s.replace("*", "").strip()


def config_principale():
    """Parametri della cella di configurazione (id c00cfg001), nell'ordine del modulo: (gruppo, nome, valore, tipo, commento)."""
    cella = next(c for c in _celle() if c.get("id") == "c00cfg001")
    gruppo, out = "", []
    for riga in "".join(cella["source"]).splitlines():
        m = re.match(r"#@markdown ## (.+)", riga)
        if m:
            gruppo = _senza_simboli(m.group(1))
            continue
        m = re.match(r"^([A-Z][A-Z0-9_]*) = (.+?)\s+#@param\s+(\{[^}]*\}|\[[^\]]*\])\s*(?:#\s*(.*))?$", riga)
        if m:
            nome, val, spec, comm = m.groups()
            out.append((gruppo, nome, val.strip(), spec, (comm or "").strip()))
    return out


def tipo_param(spec):
    if spec.startswith("["):
        try:
            # spazio invisibile dopo il punto: i nomi lunghi (Esri.WorldImagery) vanno a capo lì
            return "scelta: " + ", ".join(str(v).replace(".", ".\u200b") for v in ast.literal_eval(spec))
        except Exception:
            return "scelta"
    m = re.search(r'type:"(\w+)"', spec)
    t = m.group(1) if m else ""
    if t == "slider":
        mn = re.search(r"min:([\d.]+)", spec)
        mx = re.search(r"max:([\d.]+)", spec)
        return f"cursore {num(float(mn.group(1)) if '.' in mn.group(1) else int(mn.group(1)))}–{num(float(mx.group(1)) if '.' in mx.group(1) else int(mx.group(1)))}" if mn and mx else "cursore"
    return {"boolean": "sì/no", "number": "numero", "string": "testo", "raw": "dizionario Python"}.get(t, t)


def valore(v):
    v = str(v).strip()
    if v in ("True", "False"):
        return "sì" if v == "True" else "no"
    if re.fullmatch(r"-?\d+\.\d+", v):
        return v.replace(".", ",")
    if v == '""':
        return "(vuoto)"
    return v.strip('"')


def tabella_sezione(sez, didascalia=None):
    """Parametri di una cella «Avanzate – sezione X» letti da edh_config.SEZIONI."""
    d = CFG.SEZIONI[sez]
    righe = []
    for p in d["parametri"]:
        if isinstance(p, str):
            continue
        nome, pred, spec, descr = p
        if isinstance(pred, (dict, list, tuple)):
            pv = json.dumps(pred, ensure_ascii=False) if pred else "(vuoto)"
        elif isinstance(pred, str):
            pv = pred if pred else "(vuoto)"
        else:
            pv = num(pred)
        righe.append((grezzo(codice(nome)), pv, descr))
    return tabella(didascalia or f"Parametri della cella «Avanzate – sezione {sez}» ({d['titolo']}).",
                   ["Parametro", "Predefinito", "Significato"], righe, [3.7, 1.7, 6.2])


def sezioni_avanzate():
    return [s for s in CFG.SEZIONI if s != "pesi"]


def sempre_attivi():
    return [(k, v[0], v[1]) for k, v in CFG.SEMPRE_ATTIVI.items()]


# ---------------------------------------------------------------------------------------------------- rischio
def nome_indicatore(k):
    try:
        return LAB.indicator_label_unit(k)
    except Exception:
        return k


def tabella_sottoindici():
    righe = []
    for si, ind in RS.INDICATORI_PREDEFINITI.items():
        titolo = dict(RS.SOTTOINDICI, **RS.INFO).get(si, (si,))[0]
        for i, (k, (w, lo, hi)) in enumerate(ind.items()):
            righe.append((titolo if i == 0 else "", grezzo(codice(k)), nome_indicatore(k), num(w), num(lo), num(hi)))
    return tabella("Indicatori, pesi interni e range di normalizzazione dei sotto-indici di pericolo (edh_rischio_sottoindici.INDICATORI_PREDEFINITI). "
                   "Se il minimo supera il massimo, la scala è invertita: valori più bassi danno più pericolo.",
                   ["Sotto-indice", "Indicatore", "Significato", "Peso", "Min", "Max"], righe, [2.1, 3.1, 4.8, 0.8, 0.8, 0.8])


def tabella_ev():
    nomi = {"densita_ab_km2": "Densità di popolazione [ab/km²] (ISTAT 2021)",
            "funzioni_sensibili": "Funzioni sensibili pesate per km² della zona (ospedali, scuole, strutture per anziani)",
            "anziani_pct": "Quota di residenti con 65 anni e oltre [%] (ISTAT 2021)",
            "impermeabilizzazione_pct": "Impermeabilizzazione del suolo [%] (Copernicus HRL o ISPRA)",
            "verde_pct": "Copertura arborea [%] (Copernicus Tree Cover Density)"}
    righe = []
    for k, s in RN.EV_SPEC.items():
        norm = "assoluta" if s["norm"] == "absolute" else "relativa tra zone (min–max)"
        rng = f"{num(s['lo'])}–{num(s['hi'])}" if s["norm"] == "absolute" else "—"
        righe.append((s["group"], nomi.get(k, k), num(s["weight"]), "+" if s["direction"] > 0 else "− (più verde, meno rischio)", norm, rng))
    return tabella("Componenti di esposizione (E) e vulnerabilità (V) (edh_risk_norm.EV_SPEC) con pesi, verso e normalizzazione.",
                   ["Gruppo", "Componente", "Peso", "Verso", "Normalizzazione", "Range"], righe, [1.1, 4.8, 0.8, 2.2, 2.2, 1.2])


def tabella_assi_adattamento():
    """Assi del radar delle criticità e famiglie d'intervento con i codici PNACC (edh_adattamento.ASSI e INTERVENTI)."""
    import edh_adattamento as AD
    tipi = {"pericolo": "pericolo (cambia tra i periodi)", "satellite": "osservazione satellitare", "componente": "esposizione o vulnerabilità"}
    righe = []
    for a in AD.ASSI:
        fam, codici, nota_ = AD.INTERVENTI[a["chiave"]]
        col = a["col"] if isinstance(a["col"], str) else " / ".join(a["col"])
        righe.append((a["nome"], tipi.get(a["tipo"], a["tipo"]), grezzo(codice(col)), "; ".join(fam), ", ".join(codici) + (f" ({nota_})" if nota_ else "")))
    return tabella("Assi del radar delle criticità, colonne lette dal risultato del rischio, famiglie d'intervento e codici delle azioni del PNACC, Allegato IV "
                   "(edh_adattamento.ASSI e INTERVENTI). Indicazioni orientative di screening, non progettuali.",
                   ["Asse", "Tipo", "Colonna", "Famiglie d'intervento", "Azioni PNACC"], righe, [2.3, 1.6, 3.7, 3.0, 2.2])


def tabella_pericoli_ue():
    """Copertura dei 28 pericoli della sezione II dell'Appendice A (edh_adattamento.PERICOLI_UE)."""
    import edh_adattamento as AD
    righe = [(tipo, gruppo, it, cop) for tipo, gruppo, _en, it, cop, _ind in AD.PERICOLI_UE]
    return tabella("Pericoli dell'elenco UE (regolamento delegato (UE) 2021/2139, Appendice A, sezione II) e copertura nel progetto (edh_adattamento.PERICOLI_UE).",
                   ["Tipo", "Gruppo", "Pericolo", "Copertura"], righe, [1.6, 2.2, 6.2, 2.2])


def tabella_mobilita():
    righe = []
    for k, (w, lo, hi, gruppo, perche) in RS.MOBILITA_PREDEFINITI.items():
        righe.append(("E" if gruppo == "esposizione" else "V", grezzo(codice(k)), nome_indicatore(k), num(w), num(lo), num(hi)))
    return tabella("Indicatori di accessibilità e mobilità (edh_rischio_sottoindici.MOBILITA_PREDEFINITI): gruppo, peso interno e range. "
                   "Per gli indicatori di capacità il range è invertito: più servizio, meno vulnerabilità.",
                   ["Gruppo", "Indicatore", "Significato", "Peso", "Min", "Max"], righe, [1.1, 3.6, 4.8, 0.9, 0.9, 0.9])


def tabella_classi():
    righe = []
    b = SP.CLASSI_BINS
    for i, et in enumerate(SP.CLASSI_ETICHETTE):
        lo, hi = b[i], b[i + 1]
        lo_s = "0" if lo < 0 else num(round(lo, 2))
        hi_s = "∞" if hi == float("inf") else num(round(hi, 2))
        par = "[" if lo < 0 else "("
        righe.append((par + lo_s + "; " + hi_s + ("]" if hi != float("inf") else ")"), et,
                      "range di riferimento" if hi <= 1.0000001 else "oltre il massimo del range"))
    return tabella("Classi del rischio e del pericolo normalizzato (edh_scala_pericolo.CLASSI_BINS e CLASSI_ETICHETTE).",
                   ["Intervallo del valore", "Classe", "Lettura"], righe, [3, 3, 4])


def tabella_soglie():
    t = CL.THR
    righe = [("Giorno estivo", "Tmax > " + num(t["summer_day"]) + " °C"), ("Giorno caldo", "Tmax > " + num(t["hot_day"]) + " °C"),
             ("Giorno molto caldo", "Tmax > " + num(t["very_hot_day"]) + " °C"), ("Notte tropicale", "Tmin > " + num(t["tropical_night"]) + " °C"),
             ("Giorno di gelo", "Tmin < " + num(t["frost"]) + " °C"),
             ("Ondata di calore (definizione semplice)", f"almeno {t['heatwave_min_len']} giorni consecutivi con Tmax > {num(t['heatwave_tx'])} °C"),
             ("Giorno piovoso", "precipitazione ≥ " + num(t["wet_day"]) + " mm"), ("Giorno di pioggia intensa", "precipitazione ≥ " + num(t["heavy_rain"]) + " mm"),
             ("Gradi-giorno di riscaldamento (HDD)", "base " + num(t["hdd_base"]) + " °C"), ("Gradi-giorno di raffrescamento (CDD)", "base " + num(t["cdd_base"]) + " °C")]
    nomi = {"t2m_c": "temperatura dell'aria", "heat_index": "Heat Index", "wbgt_shade": "WBGT all'ombra", "utci": "UTCI"}
    for k, v in t["hours"].items():
        righe.append((f"Ore sopra soglia: {nomi.get(k, k)}", ", ".join(num(x) for x in v) + " °C"))
    return tabella("Soglie degli indicatori di base (edh_climate.THR).", ["Indicatore", "Soglia"], righe, [4, 5])


def tabella_utci():
    righe = []
    for lo, hi, et in CL.UTCI_CLASSES:
        a = "−∞" if lo == float("-inf") else num(lo)
        b = "+∞" if hi == float("inf") else num(hi)
        righe.append((f"{a} … {b}", et))
    return tabella("Classi di stress termico dell'UTCI (edh_climate.UTCI_CLASSES, scala UTCI [12]).", ["UTCI [°C]", "Stress termico"], righe, [2, 3])


# ---------------------------------------------------------------------------------------------------- moduli e test
CATEGORIE = [
    ("Configurazione e flusso", ["edh_config", "edh_pipeline", "edh_flusso", "edh_stato", "edh_memoria", "edh_performance", "edh_cache", "edh_manifest",
                                 "edh_registro", "edh_servizi", "edh_plain", "edh_colab", "edh_contract",
                                 "edh_cronometri", "edh_licenza", "edh_metadata", "edh_raw", "edh_qualita_dati", "edh_descrizioni", "edh_caricamento", "edh_nd"]),
    ("Dati climatici e indicatori", ["edh_climate", "edh_core", "edh_download", "edh_indici", "edh_ehf", "edh_lancet", "edh_sun", "edh_solar", "edh_cams",
                                     "edh_quota", "edh_qdm", "edh_era5", "edh_utci", "edh_wbgt", "edh_radiation",
                                     "edh_tmy_sandia", "edh_weather_years", "edh_windows_ranges", "edh_validazione"]),
    ("Dati del territorio", ["edh_open_data", "edh_istat", "edh_soil", "edh_clms", "edh_tcd", "edh_facilities", "edh_salute", "edh_overture", "edh_sensibili",
                             "edh_osm", "edh_mobilita", "edh_gtfs", "edh_sentinel", "edh_lst", "edh_ndvi", "edh_erba", "edh_acqua", "edh_terreno",
                             "edh_tinitaly", "edh_shadow", "edh_gba", "edh_pun", "edh_aoi", "edh_autodata", "edh_socio",
                             "edh_gridarea", "edh_margini", "edh_raster_nativo"]),
    ("Mappe, grafici ed esportazioni", ["edh_scala_grafica"]),
    ("Modello di rischio", ["edh_risk", "edh_rischio", "edh_scala_pericolo", "edh_pesi", "edh_calibr", "edh_sensib", "edh_weights", "edh_pesature"]),
    ("Mappe, grafici ed esportazioni", ["edh_gridmap", "edh_map", "edh_mappe", "edh_cmcc", "edh_export", "edh_excel", "edh_maplegend", "edh_fonts",
                                         "edh_labels", "edh_scale", "edh_immagini", "edh_grafic", "edh_figure", "edh_gridscale"]),
    ("Report Word", ["edh_report", "edh_bibliografia", "edh_docx", "edh_adattamento", "edh_toc"]),
]


def _categoria(nome):
    for cat, prefissi in CATEGORIE:
        for p in prefissi:
            if nome == p or nome.startswith(p + "_") or nome.startswith(p):
                return cat
    return "Altri moduli"


def moduli():
    out = []
    for f in sorted(ROOT.glob("edh_*.py")):
        try:
            doc = ast.get_docstring(ast.parse(f.read_text(encoding="utf-8"))) or ""
        except SyntaxError:
            doc = ""
        prima = re.split(r"(?<=[.])\s|\n\s*\n", doc.strip(), maxsplit=1)[0] if doc else ""
        prima = " ".join(prima.split()).rstrip(":;,")
        if prima and not prima.endswith((".", ")")):
            prima += "."
        if len(prima) > 230:
            prima = prima[:227].rsplit(" ", 1)[0] + " …"
        out.append((_categoria(f.stem), f.stem, prima, sum(1 for _ in f.open(encoding="utf-8"))))
    ordine = list(dict.fromkeys([c for c, _ in CATEGORIE])) + ["Altri moduli"]
    return sorted(out, key=lambda r: (ordine.index(r[0]), r[1]))


def tabella_moduli():
    righe, prima = [], None
    for c, n, d, l in moduli():
        righe.append((c if c != prima else "", grezzo(codice(n + ".py")), d, num(l)))
        prima = c
    return tabella(f"Moduli Python del repository ({len(righe)} file edh_*.py), raggruppati per funzione; descrizione dalla prima frase della docstring.",
                   ["Area", "Modulo", "Che cosa fa", "Righe"], righe, [1.7, 3.9, 7, 0.8])


def test_files():
    cella = next(c for c in _celle() if "TEST_FILES = [" in "".join(c["source"]))
    s = "".join(cella["source"])
    blocco = s[s.index("TEST_FILES = [") + len("TEST_FILES = "):]
    blocco = blocco[:blocco.index("]") + 1]
    return ast.literal_eval(blocco)


def tabella_test():
    righe = []
    for f in test_files():
        p = ROOT / f
        doc = ""
        if p.exists():
            try:
                doc = ast.get_docstring(ast.parse(p.read_text(encoding="utf-8"))) or ""
            except SyntaxError:
                pass
        prima = re.split(r"(?<=[.])\s|\n\s*\n", doc.strip(), maxsplit=1)[0] if doc else ""
        prima = " ".join(prima.split()).rstrip(":;,")
        if prima and not prima.endswith((".", ")")):
            prima += "."
        if not prima:
            mod = "edh_" + f[len("test_"):-len(".py")] + ".py"
            prima = f"Test del modulo {mod} (file senza descrizione)." if (ROOT / mod).exists() else "File senza descrizione."
        if len(prima) > 200:
            prima = prima[:197].rsplit(" ", 1)[0] + " …"
        righe.append((grezzo(codice(f)), prima))
    return tabella(f"File di test eseguiti dalla sezione 14 del notebook (lista TEST_FILES, {len(righe)} file): tutti usano dati sintetici o "
                   "piccoli ritagli locali, salvo dove indicato.", ["File", "Che cosa verifica"], righe, [4.3, 7.7])


# ---------------------------------------------------------------------------------------------------- catalogo delle formule
def _md_testo_formula(s):
    return esc(s)


def catalogo_formule():
    """Tutte le formule dichiarate nel report (edh_report_methods.GROUPS), con limiti e riferimenti."""
    out = []
    for g in RM.GROUPS:
        out.append(f"### {g['name']}\n\n")
        for f in g["formulas"]:
            out.append(f"- {esc(f)}\n")
        out.append("\n")
        if g.get("refs"):
            validi = [k for k in g["refs"] if k in NUMERI]
            if validi:
                out.append(f"Riferimenti: {cit(*validi)}.\n\n")
        if g.get("limits"):
            out.append("Limiti: " + " ".join(esc(x) for x in g["limits"]) + "\n\n")
    return "".join(out)


# ---------------------------------------------------------------------------------------------------- bibliografia
def bibliografia(sez):
    titolo = {"L": "Letteratura scientifica e tecnica", "N": "Normativa e documenti di indirizzo", "D": "Fonti dei dati e licenze"}[sez]
    out = [f"## {titolo}\n\n"]
    for k in B.chiavi(sez):
        testo = B.formatta(k)
        out.append(f"[{NUMERI[k]}] {esc(testo)}\n\n")
    return "".join(out)


# ---------------------------------------------------------------------------------------------------- figure
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    return plt


def figura_architettura(path):
    plt = _plt()
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fig, ax = plt.subplots(figsize=(10, 7.4), dpi=170)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 74)
    ax.axis("off")
    blu, azz, gri, ver = "#1F4E79", "#DCE6F1", "#F2F2F2", "#E2EFDA"

    def box(x, y, w, h, titolo, righe=(), fc=azz, ec=blu):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc, ec=ec, lw=1.1))
        ax.text(x + w / 2, y + h - 1.9, titolo, ha="center", va="top", fontsize=9, weight="bold", color="#1A1A1A")
        for i, r in enumerate(righe):
            ax.text(x + w / 2, y + h - 5.0 - i * 2.55, r, ha="center", va="top", fontsize=7.4, color="#262626")

    def freccia(a, b, testo=None, rad=0.0):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, lw=1.0, color="#404040", connectionstyle=f"arc3,rad={rad}"))
        if testo:
            ax.text((a[0] + b[0]) / 2 + 0.8, (a[1] + b[1]) / 2, testo, fontsize=7, color="#404040")

    # colonna 1: ingresso
    box(1, 52, 22, 20, "Configurazione", ["cella di configurazione", "(area, periodi, pesi,", "sezioni da eseguire)", "celle «Avanzate – sez. X»", "Secrets di Colab"], fc=gri, ec="#7F7F7F")
    box(1, 23, 22, 25, "Fonti esterne", ["Earth Data Hub: Climate DT", "ISTAT, ISPRA, Copernicus", "(CLMS, CAMS, Sentinel)", "OSM, Overture, Min. Salute", "GBA (edifici), TINITALY", "ERA5 (validazione)"], fc=gri, ec="#7F7F7F")
    box(1, 2, 22, 17, "Cache su disco", ["anni, variabili e tessere", "già scaricati non si", "scaricano di nuovo", "(indice_cache.json)"], fc=gri, ec="#7F7F7F")
    # colonna 2: elaborazione
    box(30, 52, 31, 20, "1. Area di studio e dati", ["sez. 1–4: clone, Secrets, zone", "sez. 5–5g: dati aperti, funzioni", "sensibili, terreno, ombra, mobilità,", "satelliti, erba e acqua, CAMS"])
    box(30, 27, 31, 21, "2. Clima per cella e per zona", ["sez. 6: download orario Climate DT,", "correzione di quota, radiazione,", "Tmr, UTCI, WBGT, Heat Index", "6b–6c: campione ampio, indici", "giornalieri (EHF, Lancet, ETCCDI)"])
    box(30, 2, 31, 21, "3. Modello di rischio", ["sez. 6 e 6d: pericolo H per", "sotto-indici, esposizione E,", "vulnerabilità V, R = (H·E·V)^(1/3)", "6c2: calibrazione dei range (opz.)", "pesi, sensibilità, classi"])
    # colonna 3: uscite
    box(68, 52, 31, 20, "4. Mappe e grafici", ["sez. 7, 7b, 7c: mappe del rischio,", "mappa interattiva per cella", "sez. 9: immagini PNG", "sez. 10: grafici CMCC"], fc=ver, ec="#548235")
    box(68, 27, 31, 21, "5. Tabelle e report", ["sez. 8: Excel dati_climatici.xlsx", "sez. 11: report Word per", "l'adattamento: criticità,", "metodo, formule, limiti,", "normativa e bibliografia", "sez. 13: validazione ERA5 (opz.)"], fc=ver, ec="#548235")
    box(68, 2, 31, 21, "6. Consegna", ["sez. 12: ZIP con tutti gli output", "pipeline_manifest.json,", "pesi_rischio.json, CSV, GPKG", "sez. 14: test (opzionale)"], fc=ver, ec="#548235")
    # connettori ortogonali: una barra verticale raccoglie gli ingressi, una distribuisce le uscite
    linea = dict(color="#404040", lw=1.0, solid_capstyle="butt")
    xi, xu = 26.5, 64.5
    for y in (62, 37.5, 12.5):                      # configurazione, fonti, cache -> barra degli ingressi
        ax.plot([23.6, xi], [y, y], **linea)
    ax.plot([xi, xi], [12.5, 62], **linea)
    for y in (62, 37.5):                            # barra -> blocchi 1 e 2
        freccia((xi, y), (29.4, y))
    freccia((45.5, 51.5), (45.5, 48.6))             # 1 -> 2
    freccia((45.5, 26.5), (45.5, 23.6))             # 2 -> 3
    for y in (37.5, 12.5):                          # blocchi 2 e 3 -> barra delle uscite
        ax.plot([61.6, xu], [y, y], **linea)
    ax.plot([xu, xu], [12.5, 62], **linea)
    for y in (62, 37.5, 12.5):                      # barra -> 4, 5, 6
        freccia((xu, y), (67.4, y))
    ax.text(xi, 64.2, "ingressi", ha="center", fontsize=6.8, color="#404040")
    ax.text(xu, 64.2, "uscite", ha="center", fontsize=6.8, color="#404040")
    ax.text(50, 73.6, "Flusso del notebook pipeline_unica_edh.ipynb (moduli edh_*.py)", ha="center", fontsize=10, weight="bold", color=blu)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figura_modello(path):
    plt = _plt()
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=170)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")
    blu = "#1F4E79"

    def box(x, y, w, h, t, s="", fc="#DCE6F1"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1", fc=fc, ec=blu, lw=1))
        ax.text(x + w / 2, y + h / 2 + (1.3 if s else 0), t, ha="center", va="center", fontsize=8.6, weight="bold")
        if s:
            ax.text(x + w / 2, y + h / 2 - 1.9, s, ha="center", va="center", fontsize=7.2)

    def fr(a, b):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, lw=0.9, color="#404040"))

    w = RS.PESI_H_CALDO
    box(38, 47, 24, 7.5, "Rischio R", "R = (H · E · V)^(1/3)", fc="#FCE4D6")
    box(3, 31, 28, 8, "Pericolo H (caldo)", f"{num(w['caldo_diurno'])} diurno + {num(w['caldo_notturno'])} notturno")
    box(36, 31, 28, 8, "Esposizione E", "media pesata, normalizzata")
    box(69, 31, 28, 8, "Vulnerabilità V", "media pesata, normalizzata")
    fr((50, 46.5), (17, 39.6))
    fr((50, 46.5), (50, 39.6))
    fr((50, 46.5), (83, 39.6))
    ev = RN.EV_SPEC
    piccoli = [(1, 14.5, "Caldo diurno", "UTCI, WBGT, HI, Tmr"), (16.5, 14.5, "Caldo notturno", "notti tropicali, EHF"),
               (33.5, 10.5, "Densità", f"peso {num(ev['densita_ab_km2']['weight'])}"),
               (44.75, 10.5, "Funzioni sens.", f"peso {num(ev['funzioni_sensibili']['weight'])}"),
               (56, 10.5, "Mobilità E", f"peso {num(RS.MOBILITA_PESO_E_PREDEFINITO)}"),
               (68, 7.3, "Anziani", num(ev['anziani_pct']['weight'])), (75.8, 7.3, "Imperm.", num(ev['impermeabilizzazione_pct']['weight'])),
               (83.6, 7.3, "Verde", num(ev['verde_pct']['weight']) + " (−)"), (91.4, 7.6, "Mobilità V", num(RS.MOBILITA_PESO_V_PREDEFINITO))]
    for x0, ww, t, st in piccoli:
        ax.add_patch(FancyBboxPatch((x0, 15), ww, 9, boxstyle="round,pad=0.3,rounding_size=1", fc="#DCE6F1", ec=blu, lw=1))
        ax.text(x0 + ww / 2, 21.0, t, ha="center", va="center", fontsize=7.4, weight="bold")
        ax.text(x0 + ww / 2, 17.6, st, ha="center", va="center", fontsize=6.8)
    for x in (8.2, 23.7):
        fr((17, 30.5), (x, 24.6))
    for x in (38.75, 50, 61.25):
        fr((50, 30.5), (x, 24.6))
    for x in (71.65, 79.45, 87.25, 95.2):
        fr((83, 30.5), (x, 24.6))
    box(1, 1, 30, 9, "Altri sotto-indici di pericolo", "precipitazioni, siccità, vento: rischi R_k separati", fc="#F2F2F2")
    box(34, 1, 64, 9, "Ogni indicatore x → n = min(c, max(0, (x − min)/(max − min))), c = " + num(SP.PERICOLO_CAP),
        "poi media pesata con i pesi rinormalizzati sugli indicatori presenti", fc="#F2F2F2")
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figura_scala(path):
    plt = _plt()
    import numpy as np
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=170)
    x = np.linspace(-100, 1700, 400)
    lo, hi = 0, 900
    n_cap = np.minimum(SP.PERICOLO_CAP, np.maximum(0, (x - lo) / (hi - lo)))
    n_1 = np.minimum(1, np.maximum(0, (x - lo) / (hi - lo)))
    cols = ["#FFF5CC", "#FEE391", "#FDB863", "#F4A582", "#E66101", "#D6604D", "#B2182B", "#67001F", "#40000F"]
    b = SP.CLASSI_BINS
    for i in range(len(cols)):
        y0 = max(0, b[i])
        y1 = min(2.2, b[i + 1])
        if y1 > y0:
            ax.axhspan(y0, y1, color=cols[i], alpha=0.35, lw=0)
            ax.text(1690, (y0 + y1) / 2, SP.CLASSI_ETICHETTE[i], ha="right", va="center", fontsize=7)
    ax.plot(x, n_cap, color="#1F4E79", lw=2, label="con PERICOLO_OLTRE_SATURAZIONE = sì (tetto " + num(SP.PERICOLO_CAP) + ")")
    ax.plot(x, n_1, color="#404040", lw=1.2, ls="--", label="con PERICOLO_OLTRE_SATURAZIONE = no (tetto 1)")
    ax.set_xlim(-100, 1700)
    ax.set_ylim(0, 2.2)
    ax.set_xlabel("Ore all'anno con UTCI ≥ 32 °C (range di riferimento 0–900)")
    ax.set_ylabel("Valore normalizzato n")
    ax.legend(loc="upper left", fontsize=7.5, frameon=False)
    ax.grid(alpha=0.25)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}".replace(".", ",")))
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0])
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def prepara_figure(cartella):
    cartella = Path(cartella)
    figura_architettura(cartella / "architettura.png")
    figura_modello(cartella / "modello_rischio.png")
    figura_scala(cartella / "scala_pericolo.png")
    for f in FIG_REPO.glob("*.png"):
        shutil.copy(f, cartella / f.name)
    return cartella


# ---------------------------------------------------------------------------------------------------- documento
def documento(cartella_figure):
    """Markdown completo del manuale e informazioni per la copertina."""
    import manuale_testo as T
    azzera()
    prepara_figure(cartella_figure)
    # niente emoji o simboli decorativi copiati dalle docstring
    testo = re.sub(r"[\u2600-\u27BF\uFE0F\U0001F000-\U0001FFFF]\s?", "", T.testo())
    # i capitoli si compongono in ordine diverso da quello di lettura: numerazione nell'ordine del documento
    for prefisso in ("Table: Tabella ", "![Figura "):
        conta = iter(range(1, 10000))
        testo = re.sub(re.escape(prefisso) + r"\d+\.", lambda m: f"{prefisso}{next(conta)}.", testo)
    return testo, info_versione()
