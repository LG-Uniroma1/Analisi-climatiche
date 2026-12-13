# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Albedo ed emissività per classe di superficie (tabella basso-centrale-alto con fonte e nota) e albedo di zona da frazioni di classe ESA WorldCover (ALBEDO_FONTE = tabella).

Fase 1 di docs/INDAGINE_ALBEDO_EMISSIVITA.md. Sei classi rilevanti in Italia, raggruppate dalle 11 classi di WorldCover 2021 v200:
alberi (10), arbusti (20), prato_coltivo (30 prato, 40 coltivo, 90 zone umide erbacee: assegnazione ipotetica), costruito (50), suolo_nudo (60), acqua (80).
Neve e ghiaccio (70), mangrovie (95), muschi e licheni (100) non sono tabulati: non entrano nella media e sono dichiarati (frazione «non tabulata»).

Per ogni classe: albedo e emissività con tre valori (basso, centro, alto), fonte e nota. Gli estremi derivano da fonti lette il 12/12/2026 (vedi FONTI); il CENTRO è una scelta di progetto dichiarata
(punto medio dell'intervallo, salvo per il costruito: 0,15 = media del rapporto LBL e valore predefinito del suolo di UMEP). L'emissività per classe viene dalla tabella MODIS di banda 31
(Snyder et al. 1998, riportata nel rapporto di Wan 1997): 10,78-11,28 µm, vicina alla banda 10 di Landsat (10,6-11,19 µm), ma l'associazione tra classi IGBP e WorldCover è un'ipotesi
(colonna `ipotesi_eps`). Per il costruito il valore è quello di progetto 0,964 (0,956-0,972) di edh_emissivita, NON modificato qui.

Struttura sostituibile: ALBEDO_TABELLA_FILE (CSV o JSON) con le colonne classe, albedo_basso, albedo_centro, albedo_alto, eps_basso, eps_centro, eps_alto, fonte, nota
(una riga per classe da sostituire; le altre restano predefinite; `fonte` obbligatoria; il file e dichiarato nel report e nel manifest con la sua impronta SHA-256).

Frazioni di classe per zona: dal ritaglio WorldCover già in cache (servizio worldcover di edh_emissivita), senza secondo download: prima si cerca in cache un ritaglio che copra le zone, altrimenti si usa lo stesso
ritaglio della sezione 5e (stessi limiti, stessa chiave) e solo se manca si scarica UNA volta (stessi tasselli COG pubblici, nessuna credenziale). Frazione = pixel della classe / pixel con dato dentro la zona
(centri dei pixel nel poligono). Il costruito NON e scomposto con la frazione impermeabile della catena CLMS/ISPRA: sono due prodotti con definizioni diverse (la densita di impermeabilizzazione conta anche
strade e piazzali fuori dalla classe Built-up e non e una classe), la tabella ha un solo albedo per il costruito con un intervallo già largo e mescolare le fonti darebbe un doppio conteggio;
la f_imp della catena e riportata accanto, come controllo di coerenza.

Albedo di zona α = Σ f_c α_c / Σ f_c (somma sulle classi tabulate) con banda basso-alto (tutte le classi al loro minimo, o al massimo, nello stesso tempo: inviluppo prudente, non un intervallo statistico).
Emissività di zona con la stessa media: INFORMATIVA, non entra nella LST (formula invariata, 0,964 per il costruito) ne da sola nella Tmr (compensazione con la temperatura superficiale non calcolata).

Uso: ALBEDO_FONTE = tabella (albedo di zona dalla tabella), oppure sentinel2 con la tabella come ripiego dichiarato delle zone senza Sentinel-2, prima del modello; confronto sempre per zona
Sentinel-2 / tabella / albedo implicita del modello, e sensibilita della Tmr con la banda basso-alto (edh_albedo.aggiungi_banda).
"""
import hashlib
import json
import math
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import edh_emissivita as EM

CLASSI = ("alberi", "arbusti", "prato_coltivo", "costruito", "suolo_nudo", "acqua")
NOMI = {"alberi": "Alberi", "arbusti": "Arbusti", "prato_coltivo": "Prato e coltivo", "costruito": "Costruito", "suolo_nudo": "Suolo nudo", "acqua": "Acqua"}
CODICI = {"alberi": (10,), "arbusti": (20,), "prato_coltivo": (30, 40, 90), "costruito": (50,), "suolo_nudo": (60,), "acqua": (80,)}
CODICI_NON_TABULATI = {70: "neve e ghiaccio", 95: "mangrovie", 100: "muschi e licheni"}
NOMI_WORLDCOVER = {10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland", 50: "Built-up", 60: "Bare / sparse vegetation", 70: "Snow and ice", 80: "Permanent water bodies",
                   90: "Herbaceous wetland", 95: "Mangroves", 100: "Moss and lichen"}
MIN_FRAC_VALIDA = 0.5      # frazione minima di pixel di classe tabulata dentro la zona per usare la tabella
DATA_LETTURA_FONTI = "12/12/2026"
COLONNE_FILE = ("classe", "albedo_basso", "albedo_centro", "albedo_alto", "eps_basso", "eps_centro", "eps_alto", "fonte", "nota")
EPS_MIN_FISICO, EPS_MAX_FISICO = 0.80, 1.0   # controllo del file dell'utente (non e un limite scientifico)

FONTI = {
    "stewart_oke2012": ("Stewart I.D., Oke T.R. (2012), Local climate zones for urban temperature studies, Bulletin of the American Meteorological Society 93(12), 1879-1900, tabella 4 (albedo di superficie per LCZ)",
                        "https://journals.ametsoc.org/view/journals/bams/93/12/bams-d-11-00019.1.xml"),
    "bretz1992": ("Bretz S., Akbari H., Rosenfeld A., Taha H. (1992), Implementation of solar-reflective surfaces: materials and utility programs, LBL-32467 (tabella con i dati di Martien et al. 1989: aree urbane 0,10-0,27, media 0,15)",
                  "https://www.osti.gov/servlets/purl/10172670"),
    "oke1987": ("Oke T.R. (1987), Boundary Layer Climates, 2a ed., tabella delle proprieta dei materiali (erba: albedo 0,26 ed emissività 0,95), letta nella versione modificata del capitolo di Keogh, Mills e Fealy (Maynooth University)",
                "https://mural.maynoothuniversity.ie/id/eprint/5602/1/RF_energy.pdf"),
    "snyder1998": ("Snyder W.C., Wan Z., Zhang Y., Feng Y.-Z. (1998), Classification-based emissivity for land surface temperature measurement from space, International Journal of Remote Sensing 19(14), 2753-2774; "
                   "tabella 1 (emissività MODIS di banda 31 per classe) letta nel rapporto semestrale di Wan (1997)", "https://modis.gsfc.nasa.gov/MODIS/LAND/REPORTS/wan.1997.4.pdf"),
    "umep": ("UMEP, manuale SOLWEIG, parametri ambientali: suolo albedo 0,15 ed emissività 0,95, pareti albedo 0,20 ed emissività 0,90 (valori predefiniti)", "https://umep-docs.readthedocs.io/en/latest/OtherManuals/SOLWEIG.html"),
    "worldcover": (EM.CITAZIONE + "; licenza CC BY 4.0", "https://doi.org/10.5281/zenodo.7254221"),
}

# Emissività MODIS di banda 31 (10,78-11,28 µm) per classe: (ε31, rms_m_em) dalla tabella 1 del rapporto di Wan (1997), letta il 12/12/2026
MODIS_B31 = {
    "water surface": (0.992, 0.0049),
    "green needle forest": (0.989, 0.0029),
    "green broadleaf forest": (0.987, 0.0035),
    "green grass savanna": (0.987, 0.0034),
    "senescent grass savanna": (0.973, 0.0115),
    "green sparse shrubs": (0.972, 0.0134),
    "senescent sparse shrubs": (0.970, 0.0132),
    "organic bare soils": (0.977, 0.0071),
    "arid bare soil & rocks": (0.965, 0.0148),
    "green urban & built-up": (0.970, 0.0139),
    "senescent urban & built-up": (0.966, 0.0117),
}
EPS_CLASSI_MODIS = {
    "alberi": ("green needle forest", "green broadleaf forest"),
    "arbusti": ("green sparse shrubs", "senescent sparse shrubs"),
    "prato_coltivo": ("green grass savanna", "senescent grass savanna"),
    "suolo_nudo": ("organic bare soils", "arid bare soil & rocks"),
    "acqua": ("water surface",),
}
# Albedo: (basso, centro, alto, fonte, nota)
ALBEDO_CLASSI = {
    "alberi": (0.10, 0.175, 0.25, "Stewart e Oke 2012, tabella 4", "LCZ A alberi fitti 0,10-0,20 e LCZ B alberi radi 0,15-0,25; estremi = unione dei due intervalli; centro = punto medio (scelta di progetto)"),
    "arbusti": (0.15, 0.225, 0.30, "Stewart e Oke 2012, tabella 4", "LCZ C (cespugli, macchia) 0,15-0,30; centro = punto medio (scelta di progetto)"),
    "prato_coltivo": (0.15, 0.205, 0.26, "Stewart e Oke 2012, tabella 4; Oke 1987", "LCZ D piante basse 0,15-0,25 e erba 0,26 (Oke 1987); estremi = unione; centro = punto medio (scelta di progetto); il coltivo nudo o in stoppia può uscire dall'intervallo"),
    "costruito": (0.10, 0.15, 0.27, "Bretz et al. 1992 (dati di Martien et al. 1989)", "aree urbane di città di latitudine media senza neve: intervallo 0,10-0,27, media 0,15; il centro 0,15 è la media pubblicata (scelta di progetto, coincide con il suolo predefinito di UMEP); le LCZ costruite arrivano a 0,35 (LCZ 7, Stewart e Oke 2012); WorldCover ha una sola classe costruito: niente distinzione tra tetti scuri e chiari"),
    "suolo_nudo": (0.15, 0.25, 0.35, "Stewart e Oke 2012, tabella 4", "LCZ E roccia nuda o pavimentato 0,15-0,30 e LCZ F suolo nudo o sabbia 0,20-0,35; estremi = unione; centro = punto medio (scelta di progetto); dipende dal colore e dall'umidità del suolo"),
    "acqua": (0.02, 0.06, 0.10, "Stewart e Oke 2012, tabella 4", "LCZ G acqua 0,02-0,10; centro = punto medio (scelta di progetto); l'albedo dell'acqua dipende dall'altezza del sole e dalla rugosità"),
}
FONTI_ALBEDO_URL = {"alberi": ("stewart_oke2012",), "arbusti": ("stewart_oke2012",), "prato_coltivo": ("stewart_oke2012", "oke1987"), "costruito": ("bretz1992", "stewart_oke2012", "umep"),
                    "suolo_nudo": ("stewart_oke2012",), "acqua": ("stewart_oke2012",)}


class ErroreTabella(ValueError):
    """Tabella dell'utente non valida (messaggio in italiano, pensato per essere mostrato)."""


# ---------------------------------------------------------------- tabella predefinita
def _giu(x):
    return math.floor(x * 1000 + 1e-9) / 1000


def _su(x):
    return math.ceil(x * 1000 - 1e-9) / 1000


def eps_da_modis(nomi):
    """(basso, centro, alto) dalla tabella MODIS di banda 31: centro = media degli ε31 delle classi associate (3 decimali); basso = minimo di ε31 - rms (per difetto); alto = massimo di ε31 + rms (per eccesso)."""
    v = [MODIS_B31[n] for n in nomi]
    return _giu(min(e - r for e, r in v)), round(float(np.mean([e for e, _ in v])), 3), _su(max(e + r for e, r in v))


def _riga_predefinita(c):
    a_lo, a_ce, a_hi, a_fonte, a_nota = ALBEDO_CLASSI[c]
    if c == "costruito":
        e_lo, e_ce, e_hi = EM.EPS_COSTRUITO_MIN, EM.EPS_COSTRUITO, EM.EPS_COSTRUITO_MAX
        e_fonte = "valore di progetto di edh_emissivita (ASTER, banda 10 di Landsat); controllo MODIS: Snyder et al. 1998"
        e_nota = ("0,964 (0,956-0,972) = classe «urbano» ASTER sulla banda 10 di Landsat 8-9, lo stesso valore della LST; controllo indipendente: classi MODIS di banda 31 «urban & built-up» verde 0,970 e secca 0,966 "
                  "(± 0,0139 e 0,0117); un valore di classe, non di materiale (broadband 0,90-0,95 di Oke 1987 non è il valore di banda 10)")
        stato_eps, ip_eps = "valore di progetto verificato su due fonti (ASTER, MODIS)", False
    else:
        e_lo, e_ce, e_hi = eps_da_modis(EPS_CLASSI_MODIS[c])
        cl = " e ".join(f"«{n}» {MODIS_B31[n][0]:.3f} ± {MODIS_B31[n][1]:.4f}".replace(".", ",") for n in EPS_CLASSI_MODIS[c])
        e_fonte = "Snyder et al. 1998 (MODIS banda 31, 10,78-11,28 µm)"
        e_nota = f"classi MODIS associate: {cl}; centro = media, estremi = ε ± rms_m_em (arrotondati verso l'esterno)"
        if c == "acqua":
            stato_eps, ip_eps = "valore letto su fonte (acqua); centro = scelta di progetto", False
        elif c == "alberi":
            stato_eps, ip_eps = "valori letti su fonte (foreste verdi); centro = scelta di progetto", False
        else:
            stato_eps, ip_eps = "valori letti su fonte; corrispondenza tra classi MODIS (IGBP) e WorldCover: ipotesi", True
    stato_alb = "estremi letti su fonte; centro = scelta di progetto"
    return dict(classe=c, nome=NOMI[c], codici=", ".join(str(x) for x in CODICI[c]), alb_basso=a_lo, alb_centro=a_ce, alb_alto=a_hi, alb_fonte=a_fonte, alb_nota=a_nota,
                eps_basso=e_lo, eps_centro=e_ce, eps_alto=e_hi, eps_fonte=e_fonte, eps_nota=e_nota, stato_alb=stato_alb, stato_eps=stato_eps, ipotesi_eps=ip_eps, origine="predefinita")


def tabella_predefinita():
    """DataFrame con una riga per classe (indice `classe`): codici WorldCover, albedo ed emissività (basso, centro, alto), fonti, note, stato di verifica e origine."""
    return pd.DataFrame([_riga_predefinita(c) for c in CLASSI]).set_index("classe", drop=False)


# ---------------------------------------------------------------- tabella dell'utente
def _leggi_righe_file(percorso):
    p = Path(percorso)
    if not p.is_file():
        raise ErroreTabella(f"ALBEDO_TABELLA_FILE: il file {p} non esiste")
    est = p.suffix.lower()
    if est == ".json":
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE: JSON non leggibile ({type(ex).__name__}: {str(ex)[:100]})") from ex
        if isinstance(d, dict) and "classi" in d:
            d = d["classi"]
        if isinstance(d, dict):
            righe = [dict(v, classe=k) if isinstance(v, dict) else v for k, v in d.items()]
        elif isinstance(d, list):
            righe = d
        else:
            raise ErroreTabella("ALBEDO_TABELLA_FILE: il JSON deve essere una lista di righe o un dizionario classe -> valori")
        if not all(isinstance(r, dict) for r in righe):
            raise ErroreTabella("ALBEDO_TABELLA_FILE: ogni riga del JSON deve essere un oggetto con le colonne " + ", ".join(COLONNE_FILE))
        return righe
    if est in (".csv", ".txt"):
        try:
            df = pd.read_csv(p, sep=None, engine="python", dtype=str, skipinitialspace=True)
        except Exception as ex:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE: CSV non leggibile ({type(ex).__name__}: {str(ex)[:100]})") from ex
        df.columns = [str(c).strip().lower() for c in df.columns]
        return [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in df.to_dict(orient="records")]
    raise ErroreTabella(f"ALBEDO_TABELLA_FILE: estensione {est or '(nessuna)'} non supportata (usare .csv o .json)")


def _numero(v, nome, classe):
    if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, float) and np.isnan(v)):
        return None
    try:
        return float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
    except ValueError as ex:
        raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {classe}: {nome} = {v!r} non è un numero") from ex


def _tripla(r, prefisso, classe, lo_lim, hi_lim, nome_grandezza):
    v = [_numero(r.get(f"{prefisso}_{k}"), f"{prefisso}_{k}", classe) for k in ("basso", "centro", "alto")]
    if all(x is None for x in v):
        return None
    if any(x is None for x in v):
        raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {classe}: {nome_grandezza} richiede tutti e tre i valori ({prefisso}_basso, {prefisso}_centro, {prefisso}_alto)")
    if not all(lo_lim <= x <= hi_lim for x in v):
        raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {classe}: {nome_grandezza} deve stare tra {lo_lim} e {hi_lim} (trovato {v})")
    if not (v[0] <= v[1] <= v[2]):
        raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {classe}: {nome_grandezza} deve rispettare basso <= centro <= alto (trovato {v})")
    return tuple(v)


def carica_tabella(percorso=None):
    """(tabella, info). Senza percorso: tabella predefinita. Con un file CSV o JSON: le classi presenti sostituiscono quelle predefinite (albedo, emissività, o entrambe), le altre restano.
    info: origine (predefinita | file), percorso, sha256, classi_sostituite, avvisi. Solleva ErroreTabella per un file non valido (classe sconosciuta, valori fuori intervallo, fonte mancante)."""
    tab = tabella_predefinita()
    info = dict(origine="predefinita", percorso=None, sha256=None, classi_sostituite=[], avvisi=[])
    if percorso is None or str(percorso).strip() == "":
        return tab, info
    righe = _leggi_righe_file(percorso)
    if not righe:
        raise ErroreTabella("ALBEDO_TABELLA_FILE: il file non contiene righe")
    visti = set()
    for r in righe:
        c = str(r.get("classe") or "").strip().lower()
        if c not in CLASSI:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE: classe {r.get('classe')!r} sconosciuta (valide: {', '.join(CLASSI)})")
        if c in visti:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE: classe {c} ripetuta")
        visti.add(c)
        fonte = str(r.get("fonte") or "").strip()
        if not fonte:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {c}: la colonna `fonte` è obbligatoria (da dove vengono i valori)")
        nota = str(r.get("nota") or "").strip()
        alb = _tripla(r, "albedo", c, 0.0, 1.0, "albedo")
        eps = _tripla(r, "eps", c, EPS_MIN_FISICO, EPS_MAX_FISICO, "emissività")
        if alb is None and eps is None:
            raise ErroreTabella(f"ALBEDO_TABELLA_FILE, classe {c}: nessun valore di albedo o di emissività")
        if alb is not None:
            tab.loc[c, ["alb_basso", "alb_centro", "alb_alto"]] = alb
            tab.loc[c, ["alb_fonte", "alb_nota", "stato_alb"]] = [fonte, nota or "valori dell'utente", "valori dell'utente (non verificati qui)"]
        if eps is not None:
            tab.loc[c, ["eps_basso", "eps_centro", "eps_alto"]] = eps
            tab.loc[c, ["eps_fonte", "eps_nota", "stato_eps"]] = [fonte, nota or "valori dell'utente", "valori dell'utente (non verificati qui)"]
            tab.loc[c, "ipotesi_eps"] = False
        tab.loc[c, "origine"] = "file utente"
    p = Path(percorso)
    info.update(origine="file", percorso=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), classi_sostituite=sorted(visti, key=CLASSI.index))
    if "costruito" in visti and tab.loc["costruito", "eps_centro"] != EM.EPS_COSTRUITO:
        info["avvisi"].append("L'emissività del costruito del file è solo informativa nel report: la LST usa sempre 0,964 (EMISSIVITA_COSTRUITO, edh_emissivita), non il valore del file; le emissività delle altre classi del file entrano nella LST con EMISSIVITA_CLASSI = tabella.")
    return tab, info


# ---------------------------------------------------------------- frazioni di classe per zona
def _bounds4326_zone(zones, pad=0.0005):
    z = zones.to_crs(4326) if zones.crs is not None else zones
    x0, y0, x1, y1 = [float(v) for v in z.total_bounds]
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def cerca_in_cache(cache_dir, bounds4326):
    """Ritaglio WorldCover già in cache (servizio worldcover) che copre `bounds4326`: il più piccolo tra quelli che coprono. Ritorna (classi, transform, crs, nome_file) oppure None. Nessuna rete."""
    if not cache_dir:
        return None
    cart = Path(cache_dir) / "servizi" / "worldcover"
    if not cart.is_dir():
        return None
    import rasterio
    x0, y0, x1, y1 = bounds4326
    migliore = None
    for f in sorted(cart.glob("worldcover_v200_2021_*.tif")):
        try:
            with rasterio.open(f) as src:
                b = src.bounds
                if str(src.crs) != "EPSG:4326":
                    continue
                if b.left <= x0 and b.bottom <= y0 and b.right >= x1 and b.top >= y1:
                    area = (b.right - b.left) * (b.top - b.bottom)
                    if migliore is None or area < migliore[0]:
                        migliore = (area, f)
        except Exception:
            continue
    if migliore is None:
        return None
    import rasterio
    with rasterio.open(migliore[1]) as src:
        return src.read(1), src.transform, src.crs, migliore[1].name


def frazioni_zone(classi, tr, crs_classi, zones, min_frac_valida=MIN_FRAC_VALIDA):
    """Conteggi e frazioni di classe per zona dal raster WorldCover `classi` (uint8, 0 = senza dato) con trasformazione affine `tr` nel CRS `crs_classi`.
    Pixel della zona = quelli con il centro nel poligono; zona più piccola di un pixel: pixel più vicino al punto interno (metodo dichiarato).
    Colonne: zone_id, n_pixel, n_dato, frac_dato, f_<classe> (pixel della classe / pixel con dato), f_non_tabulata, frac_tabulata (pixel di classi tabulate / pixel della zona), usata, metodo."""
    import shapely
    z = zones.to_crs(crs_classi) if zones.crs is not None else zones
    h, w = classi.shape
    righe = []
    tab_codici = {k: c for c, ks in CODICI.items() for k in ks}
    for zid, geom in zip(z["zone_id"].astype(str), z.geometry):
        x0, y0, x1, y1 = geom.bounds
        c0 = max(int(math.floor((x0 - tr.c) / tr.a)) - 1, 0)
        c1 = min(int(math.ceil((x1 - tr.c) / tr.a)) + 1, w)
        r0 = max(int(math.floor((y1 - tr.f) / tr.e)) - 1, 0)
        r1 = min(int(math.ceil((y0 - tr.f) / tr.e)) + 1, h)
        valori, metodo = np.array([], dtype="uint8"), "centri dei pixel"
        if c1 > c0 and r1 > r0:
            xs = tr.c + (np.arange(c0, c1) + 0.5) * tr.a
            ys = tr.f + (np.arange(r0, r1) + 0.5) * tr.e
            XX, YY = np.meshgrid(xs, ys)
            m = shapely.contains_xy(geom, XX, YY)
            valori = classi[r0:r1, c0:c1][m]
        if len(valori) == 0:
            p = geom.representative_point()
            cj, rj = int(math.floor((p.x - tr.c) / tr.a)), int(math.floor((p.y - tr.f) / tr.e))
            if 0 <= cj < w and 0 <= rj < h:
                valori, metodo = np.array([classi[rj, cj]], dtype="uint8"), "pixel più vicino (zona più piccola di un pixel)"
        n_pix = int(len(valori))
        cont = np.bincount(valori.astype(int), minlength=256) if n_pix else np.zeros(256, dtype=int)
        n_dato = int(n_pix - cont[0]) if n_pix else 0
        r = dict(zone_id=zid, n_pixel=n_pix, n_dato=n_dato, frac_dato=(n_dato / n_pix if n_pix else 0.0), metodo=metodo)
        n_tab = 0
        for c in CLASSI:
            n = int(sum(cont[k] for k in CODICI[c]))
            n_tab += n
            r[f"f_{c}"] = (n / n_dato) if n_dato else np.nan
        r["f_non_tabulata"] = ((n_dato - n_tab) / n_dato) if n_dato else np.nan
        r["frac_tabulata"] = n_tab / n_pix if n_pix else 0.0
        r["usata"] = bool(n_tab > 0 and n_pix and (n_tab / n_pix) >= min_frac_valida)
        righe.append(r)
    return pd.DataFrame(righe)


def eps_per_codice(tab, quale="centro"):
    """Dict codice WorldCover -> emissività (`quale` = basso | centro | alto) per le classi tabulate NON costruite: serve all'emissività per classe della LST (edh_emissivita.eps_non_costruito).
    Il costruito (50) è escluso: la sua quota viene dalla catena delle fonti e vale sempre 0,964."""
    return {int(k): float(tab.loc[c, f"eps_{quale}"]) for c in CLASSI if c != "costruito" for k in CODICI[c]}


def valori_zone(fr, tab):
    """Aggiunge a `fr` (frazioni_zone) albedo ed emissività di zona: alb_basso, alb_centro, alb_alto, eps_basso, eps_centro, eps_alto = Σ f_c v_c / Σ f_c (classi tabulate); NaN dove la zona non è usata."""
    out = fr.copy()
    f = np.column_stack([np.nan_to_num(out[f"f_{c}"].to_numpy(float), nan=0.0) for c in CLASSI])
    s = f.sum(axis=1)
    ok = out["usata"].to_numpy(bool) & (s > 0)
    for pre, col in (("alb", "alb"), ("eps", "eps")):
        for k in ("basso", "centro", "alto"):
            v = np.array([float(tab.loc[c, f"{col}_{k}"]) for c in CLASSI])
            with np.errstate(all="ignore"):
                out[f"{pre}_{k}"] = np.where(ok, (f @ v) / np.where(s > 0, s, 1.0), np.nan)
    return out


# ---------------------------------------------------------------- oggetto SUPERFICI (sezione 5e)
def prepara(zones, tabella_file=None, cache_dir=None, riscarica=False, bounds4326=None, emissivita=None, min_frac_valida=MIN_FRAC_VALIDA, base_url=EM.BASE_URL, scarica=None):
    """Oggetto SUPERFICI: tabella per classe (predefinita o dell'utente), frazioni di classe e albedo di zona dal ritaglio WorldCover in cache.
    bounds4326: limiti WGS84 del ritaglio della sezione 5e (stessa chiave di cache dell'emissività); None = limiti delle zone. emissivita: oggetto EMISSIVITA (facoltativo, per il controllo con la f_imp della catena).
    scarica: funzione (bounds4326, cache_dir, riscarica, base_url) -> (classi, tr, crs), solo per i test. Mai eccezioni, tranne ErroreTabella per un file dell'utente non valido
    (è un errore di configurazione, non un ripiego). Ritorna dict: stato (ok | parziale | non_disponibile), motivo, avvisi, tabella, info_tabella, frazioni (DataFrame per zona con albedo ed emissività),
    fonte_classi (nome, anno, licenza, citazione, file in cache, da_cache), n_zone, n_zone_usate."""
    tab, info = carica_tabella(tabella_file)
    out = dict(stato="non_disponibile", motivo="", avvisi=list(info["avvisi"]), tabella=tab, info_tabella=info, frazioni=None, n_zone=int(len(zones)) if zones is not None else 0, n_zone_usate=0,
               fonte_classi=dict(nome=EM.VERSIONE_DATO, anno=2021, licenza=EM.LICENZA, citazione=EM.CITAZIONE, file=None, da_cache=None), f_imp=None,
               eps_classi_attiva=bool(emissivita) and EM.classi_attive(emissivita))
    if zones is None or len(zones) == 0:
        out["motivo"] = "nessuna zona"
        return out
    letto = None
    try:
        b_zone = _bounds4326_zone(zones)
        letto = cerca_in_cache(cache_dir, b_zone)
        da_cache = letto is not None
        if letto is None:
            classi, tr, crs = (scarica or EM.scarica_classi)(tuple(bounds4326) if bounds4326 is not None else b_zone, cache_dir, riscarica, base_url)
            letto = (classi, tr, crs, None)
        classi, tr, crs, nome = letto
        fr = frazioni_zone(classi, tr, crs, zones, min_frac_valida)
    except EM.ErroreWorldCover as ex:
        out["motivo"] = f"ritaglio WorldCover non disponibile ({str(ex)[:140]}): niente tabella per classe, restano Sentinel-2 e l'albedo del modello"
        return out
    except Exception as ex:
        out["motivo"] = f"frazioni di classe non calcolabili ({type(ex).__name__}: {str(ex)[:140]}): niente tabella per classe"
        return out
    out["fonte_classi"].update(file=nome, da_cache=bool(da_cache))
    fr = valori_zone(fr, tab)
    em_tab = (emissivita or {}).get("tab") if emissivita else None
    if em_tab is not None and len(em_tab) and "f_imp" in em_tab.columns:
        mp_f = dict(zip(em_tab["zone_id"].astype(str), em_tab["f_imp"]))
        mp_e = dict(zip(em_tab["zone_id"].astype(str), em_tab["eps_nuova"])) if "eps_nuova" in em_tab.columns else {}
        fr["f_imp_catena"] = fr["zone_id"].map(mp_f)
        fr["eps_lst_catena"] = fr["zone_id"].map(mp_e)
        out["f_imp"] = (emissivita or {}).get("nome_fonte")
    out["frazioni"] = fr
    usate = fr[fr["usata"]]
    out["n_zone_usate"] = int(len(usate))
    if len(usate) == len(fr):
        out["stato"] = "ok"
    elif len(usate):
        out["stato"] = "parziale"
        out["motivo"] = f"{len(fr) - len(usate)} zone con meno del {100 * min_frac_valida:.0f} % di pixel di classi tabulate: per quelle niente tabella"
    else:
        out["motivo"] = "nessuna zona ha abbastanza pixel di classi tabulate: niente tabella per classe"
    for _, r in fr.iterrows():
        if r["usata"] and np.isfinite(r["f_non_tabulata"]) and r["f_non_tabulata"] > 0.05:
            out["avvisi"].append(f"Zona {r['zone_id']}: {100 * r['f_non_tabulata']:.0f} % dei pixel è di classi non tabulate (neve e ghiaccio, mangrovie, muschi): esclusi dalla media.")
        if r["usata"] and r["frac_dato"] < 0.9:
            out["avvisi"].append(f"Zona {r['zone_id']}: WorldCover ha dato solo per il {100 * r['frac_dato']:.0f} % dei pixel (mare o fuori copertura).")
    if out["fonte_classi"]["da_cache"] is False and cache_dir is None:
        out["avvisi"].append("Nessuna cartella di cache: il ritaglio WorldCover non è stato salvato.")
    return out


def componi_albedo(alb, sup):
    """Compone l'oggetto ALBEDO (edh_albedo.prepara_zone) con la tabella per classe, in funzione di alb['fonte']:
    tabella = albedo di zona dalla tabella (centro) per le zone usate, altrimenti modello; sentinel2 = Sentinel-2 dove c'e (zona usata), la tabella come ripiego dichiarato per le altre, poi il modello;
    modello = invariato. Aggiunge alb['origine'] (zone_id -> sentinel2 | tabella | modello), alb['banda'] (basso, centro, alto: zone_id -> albedo, per le zone con tabella) e aggiorna zona, fonte_usata, stato, motivo.
    Ritorna alb (modificato sul posto). Senza tabella (sup assente o non disponibile) nulla cambia, salvo il motivo di «tabella» non applicata."""
    if not alb or alb.get("fonte") == "modello":
        return alb
    fonte = alb.get("fonte")
    fr = sup.get("frazioni") if sup else None
    tab_c, banda = {}, {"basso": {}, "centro": {}, "alto": {}}
    if fr is not None:
        for r in fr[fr["usata"]].itertuples():
            z = str(r.zone_id)
            tab_c[z] = float(r.alb_centro)
            banda["basso"][z], banda["centro"][z], banda["alto"][z] = float(r.alb_basso), float(r.alb_centro), float(r.alb_alto)
    alb["banda"] = banda if tab_c else None
    zone_ids = [str(z) for z in (alb["tab"]["zone_id"] if alb.get("tab") is not None else (fr["zone_id"] if fr is not None else []))]
    s2 = dict(alb.get("zona") or {}) if fonte == "sentinel2" else {}
    tutte = list(dict.fromkeys(zone_ids + list(tab_c) + list(s2)))
    origine, zona = {}, {}
    for z in tutte:
        if z in s2:
            origine[z], zona[z] = "sentinel2", s2[z]
        elif z in tab_c:
            origine[z], zona[z] = "tabella", tab_c[z]
        else:
            origine[z] = "modello"
    alb["origine"] = origine
    if not origine:
        if fonte == "tabella":
            alb["motivo"] = "ALBEDO_FONTE = tabella non applicata: " + ((sup or {}).get("motivo") or "tabella per classe non disponibile") + ": resta l'albedo del modello"
        return alb
    n = len(origine)
    conta = {k: sum(1 for v in origine.values() if v == k) for k in ("sentinel2", "tabella", "modello")}
    alb["zona"] = zona
    alb["n_zone"] = max(int(alb.get("n_zone") or 0), n)
    alb["n_zone_usate"] = conta["sentinel2"] + conta["tabella"]
    usate = [k for k in ("sentinel2", "tabella") if conta[k]]
    alb["fonte_usata"] = "misto" if len(usate) > 1 or (usate and conta["modello"]) else (usate[0] if usate else "modello")
    richiesta = "tabella" if fonte == "tabella" else "sentinel2"
    if not usate:
        alb["stato"] = "modello"
        alb["motivo"] = (alb.get("motivo") or "") if fonte == "sentinel2" else "ALBEDO_FONTE = tabella non applicata: " + ((sup or {}).get("motivo") or "nessuna zona con tabella") + ": resta l'albedo del modello"
    elif conta[richiesta] == n:
        alb["stato"] = "ok"
    else:
        alb["stato"] = "parziale"
    if fonte == "sentinel2" and conta["tabella"]:
        extra = f"{conta['tabella']} zone senza Sentinel-2 usano l'albedo della tabella per classe (centro)" + (f"; {conta['modello']} zone senza neppure la tabella restano sull'albedo del modello" if conta["modello"] else "")
        alb["motivo"] = (alb.get("motivo") + "; " if alb.get("motivo") else "") + extra if "tabella per classe" not in (alb.get("motivo") or "") else alb["motivo"]
    elif fonte == "tabella" and alb["stato"] == "parziale":
        alb["motivo"] = f"{conta['modello']} zone senza pixel di classi tabulate: per quelle resta l'albedo del modello"
    elif fonte == "tabella" and alb["stato"] == "ok":
        alb["motivo"] = ""
    return alb


# ---------------------------------------------------------------- confronto, testo, manifest
def _f(x, nd=3):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def confronto_albedo(sup, alb):
    """DataFrame per zona con le tre albedo: Sentinel-2 (se disponibile), tabella (basso, centro, alto), modello (implicita della cella, dal confronto prima/dopo se calcolato) e le differenze.
    None senza tabella."""
    fr = (sup or {}).get("frazioni")
    if fr is None:
        return None
    t = fr[["zone_id", "usata", "alb_basso", "alb_centro", "alb_alto"]].copy()
    t["zone_id"] = t["zone_id"].astype(str)
    s2 = {}
    if alb and alb.get("tab") is not None:
        s2 = {str(r.zone_id): (float(r.albedo_s2) if r.usata else np.nan) for r in alb["tab"].itertuples()}
    t["alb_s2"] = t["zone_id"].map(s2) if s2 else np.nan
    mod = {}
    e = (alb or {}).get("effetto")
    if e is not None and len(e) and "alpha_cella" in e.columns:
        mod = dict(zip(e["zone_id"].astype(str), e["alpha_cella"]))
    t["alb_modello"] = t["zone_id"].map(mod) if mod else np.nan
    t["d_tab_s2"] = t["alb_centro"] - t["alb_s2"]
    t["d_tab_modello"] = t["alb_centro"] - t["alb_modello"]
    t["origine"] = t["zone_id"].map((alb or {}).get("origine") or {})
    return t


def effetto_banda(alb):
    """DataFrame per zona con la sensibilita della Tmr al sole alla banda basso-alto della tabella (da alb['effetto'], colonne tmr_tab_*): tmr basso, centro, alto, ampiezza (alto - basso) e K per 0,1 di albedo.
    None se il confronto prima/dopo non e stato calcolato con la banda."""
    e = (alb or {}).get("effetto")
    if e is None or not len(e) or "tmr_tab_basso" not in e.columns or "tmr_tab_alto" not in e.columns:
        return None
    t = e[[c for c in e.columns if c in ("zone_id", "n_ore", "alpha_tab_basso", "alpha_tab_centro", "alpha_tab_alto", "tmr_tab_basso", "tmr_tab_centro", "tmr_tab_alto", "tmr_modello")]].copy()
    t["ampiezza_k"] = t["tmr_tab_alto"] - t["tmr_tab_basso"]
    with np.errstate(all="ignore"):
        t["k_per_0_1"] = 0.1 * t["ampiezza_k"] / (t["alpha_tab_alto"] - t["alpha_tab_basso"])
    return t


def testo_superfici(sup, alb=None, max_righe=8):
    """Righe di testo per il notebook e il report."""
    if not sup:
        return []
    righe = []
    ti = sup.get("info_tabella") or {}
    if sup.get("stato") == "non_disponibile":
        return [f"Albedo per classe di superficie: non disponibile. {sup.get('motivo') or 'motivo non indicato'}."] + list(sup.get("avvisi") or [])[:3]
    fc = sup["fonte_classi"]
    origine = "predefinita" if ti.get("origine") != "file" else "dell'utente (" + str(ti.get("percorso")) + ")"
    righe.append(f"Albedo per classe di superficie: frazioni di classe di {fc['nome']} ({'ritaglio già in cache' if fc.get('da_cache') else 'ritaglio scaricato e salvato in cache'}); "
                 f"tabella {origine}; zone con tabella: {sup['n_zone_usate']} su {sup['n_zone']}.")
    if sup.get("motivo"):
        righe.append(sup["motivo"] + ".")
    t = confronto_albedo(sup, alb)
    if t is not None and t["usata"].any():
        u = t[t["usata"]]
        righe.append(f"Albedo di zona (media tra le zone): tabella {_f(u['alb_centro'].mean())} (banda {_f(u['alb_basso'].mean())}-{_f(u['alb_alto'].mean())})"
                     + (f", Sentinel-2 {_f(u['alb_s2'].mean())}" if u["alb_s2"].notna().any() else "") + (f", modello {_f(u['alb_modello'].mean())}" if u["alb_modello"].notna().any() else "") + ".")
    b = effetto_banda(alb)
    if b is not None:
        righe.append(f"Tmr al sole con la banda della tabella: ampiezza media {_f(b['ampiezza_k'].mean(), 1)} K (da {_f(b['ampiezza_k'].min(), 1)} a {_f(b['ampiezza_k'].max(), 1)} K), "
                     f"circa {_f(b['k_per_0_1'].mean(), 1)} K per 0,1 di albedo.")
    righe.extend((sup.get("avvisi") or [])[:3])
    return righe[:max_righe]


def tabella_classi_testo(sup=None, tab=None):
    """Tabelle di testo per il report: (valori, fonti). `valori`: Classe, Codici WorldCover, Albedo basso/centro/alto, Emissività basso/centro/alto, Origine;
    `fonti`: Classe, Fonte albedo, Nota albedo, Fonte emissività, Nota emissività, Stato."""
    t = tab if tab is not None else (sup or {}).get("tabella")
    if t is None:
        return None, None
    v, s = [], []
    for c in CLASSI:
        r = t.loc[c]
        v.append([r["nome"], r["codici"], _f(r["alb_basso"], 3), _f(r["alb_centro"], 3), _f(r["alb_alto"], 3), _f(r["eps_basso"], 3), _f(r["eps_centro"], 3), _f(r["eps_alto"], 3), r["origine"]])
        s.append([r["nome"], r["alb_fonte"], r["alb_nota"], r["eps_fonte"], r["eps_nota"], "albedo: " + r["stato_alb"] + "; emissività: " + r["stato_eps"] + (" (ipotesi)" if r["ipotesi_eps"] else "")])
    return (pd.DataFrame(v, columns=["Classe", "Codici WorldCover", "Albedo basso", "Albedo centro", "Albedo alto", "Emissività basso", "Emissività centro", "Emissività alto", "Origine"]),
            pd.DataFrame(s, columns=["Classe", "Fonte albedo", "Nota albedo", "Fonte emissività", "Nota emissività", "Stato"]))


def ipotesi_non_verificate(tab=None):
    """Elenco delle voci che restano ipotesi o scelte di progetto (per il report e per i documenti)."""
    t = tab if tab is not None else tabella_predefinita()
    voci = ["Centro dell'albedo di ogni classe: punto medio dell'intervallo della fonte (0,15 per il costruito, media pubblicata): scelta di progetto, non una misura.",
            "Associazione delle classi WorldCover alle classi LCZ per l'albedo (alberi = LCZ A e B, arbusti = C, prato e coltivo = D, suolo nudo = E e F, acqua = G): ipotesi; il coltivo nudo o in stoppia e il suolo bagnato possono uscire dall'intervallo.",
            "Zone umide erbacee (WorldCover 90) assegnate a «prato e coltivo»: ipotesi."]
    ip = [NOMI[c].lower() for c in CLASSI if bool(t.loc[c, "ipotesi_eps"])]
    if ip:
        voci.append("Emissività per classe: associazione delle classi MODIS (IGBP) alle classi WorldCover (" + ", ".join(ip) + "): ipotesi; i valori MODIS sono di banda 31 (10,78-11,28 µm), vicini ma non uguali alla banda 10 di Landsat.")
    voci.append("Per prato, coltivo e arbusti la tabella media il caso verde e il caso secco (MODIS), senza conoscere la stagione reale della zona.")
    return voci


def info_json(sup, alb=None):
    """Riepilogo serializzabile per il manifest (chiave `superfici`): tabella con fonti, origine e impronta del file dell'utente, fonte delle classi, frazioni e albedo di zona, banda Tmr, avvisi."""
    if not sup:
        return None
    t = sup.get("tabella")
    out = dict(stato=sup.get("stato"), motivo=sup.get("motivo"), n_zone=sup.get("n_zone"), n_zone_usate=sup.get("n_zone_usate"), avvisi=list(sup.get("avvisi") or []),
               info_tabella=dict(sup.get("info_tabella") or {}), fonte_classi=dict(sup.get("fonte_classi") or {}), fonti={k: dict(testo=v[0], url=v[1]) for k, v in FONTI.items()},
               min_frac_valida=MIN_FRAC_VALIDA, costruito_non_scomposto="la f_imp della catena CLMS/ISPRA è solo un controllo (colonna f_imp_catena), non scompone il costruito")
    if t is not None:
        out["tabella"] = json.loads(t.drop(columns=["nome"]).to_json(orient="index", double_precision=4))
    fr = sup.get("frazioni")
    if fr is not None:
        out["zone"] = json.loads(fr.to_json(orient="records", double_precision=4))
    c = confronto_albedo(sup, alb)
    if c is not None:
        out["confronto_albedo"] = json.loads(c.to_json(orient="records", double_precision=4))
    b = effetto_banda(alb)
    if b is not None:
        out["tmr_banda"] = dict(ampiezza_media_k=round(float(b["ampiezza_k"].mean()), 3), k_per_0_1_albedo=round(float(b["k_per_0_1"].mean()), 3), zone=json.loads(b.to_json(orient="records", double_precision=4)))
    out["ipotesi_non_verificate"] = ipotesi_non_verificate(t)
    return out


def aggiungi_al_manifest(outdir, sup, alb=None, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'superfici' (info_json); le altre voci restano. Ritorna il percorso, oppure None se non c'è niente da scrivere."""
    info = info_json(sup, alb)
    if not info or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["superfici"] = MD.sanitize(info)
    return MD.write_json_atomic(p, data)


def strati_zone(sup, zones):
    """Strato per zona «Albedo (tabella per classe)» per la mappa 7b (stesso formato di edh_albedo.strati_zone, chiave albedo_tabella): una lista con un elemento, vuota senza zone con tabella."""
    fr = (sup or {}).get("frazioni")
    if fr is None or zones is None or len(zones) == 0:
        return []
    import matplotlib
    import matplotlib.pyplot as plt
    mp = dict(zip(fr["zone_id"].astype(str), fr["alb_centro"]))
    v = np.array([mp.get(str(z), np.nan) for z in zones["zone_id"]], dtype=float)
    if not np.isfinite(v).any():
        return []
    lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
    if hi <= lo:
        hi = lo + 1e-9
    pal = [matplotlib.colors.to_hex(plt.get_cmap("YlOrBr")(x)) for x in np.linspace(0, 1, 9)]
    return [{"key": "albedo_tabella", "label": "Albedo (tabella per classe)", "unit": "", "values": [float(x) if np.isfinite(x) else None for x in v], "lo": lo, "hi": hi, "pal": pal, "nd": 3}]
