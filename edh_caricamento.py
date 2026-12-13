# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Caricamento dei file d'ingresso del notebook: area di studio (zone), altre aree e file facoltativi (raster, CSV, GTFS, PNG, JSON).

Area di studio (AOI_MODE = "file", chiedi_zone): si chiede SEMPRE il caricamento, senza cercare o riusare file nelle cartelle locali:
in Colab la finestra files.upload(), altrove la domanda del percorso da terminale; il file e salvato in una cartella di sessione dedicata
(cartella_sessione) con una sottocartella univoca per caricamento (cartella_caricamento). Solo l'opzione esplicita AOI_FILE_SENZA_CARICAMENTO
(Avanzate 4, vuota per default) salta la richiesta, per le esecuzioni riproducibili fuori da Colab.

Altri ingressi: chiedi_file(descrizione, estensioni, obbligatorio) e l'unico punto d'ingresso:
- se il percorso indicato nella configurazione esiste lo usa senza chiedere (e lo dice);
- in Colab apre la finestra di caricamento (google.colab.files.upload) e salva i file in una cartella di input;
- fuori da Colab (Jupyter, terminale) chiede il percorso con input() e lo controlla (esistenza ed estensione, fino a 3 tentativi);
- senza nessuna delle due possibilita (esecuzione automatica, test) non chiede nulla: ritorna None o, se obbligatorio, FileNotFoundError.

leggi_vettoriale(percorso) legge GeoPackage (scelta del layer), GeoJSON, Shapefile sciolto (.shp con .dbf/.shx/.prj) e ZIP con dentro gpkg,
geojson/json o shapefile (anche in sottocartelle e con piu file: si sceglie, o si prende l'unico valido), senza estrarre voci con percorsi
pericolosi (path traversal). Riproietta in EPSG:4326, ripara le geometrie (make_valid) e, per le zone, tiene solo i poligoni e controlla che
l'area non sia nulla. leggi_zone aggiunge il riconoscimento delle colonne di identificativo e nome.

Provato in sandbox con file sintetici e con Colab e terminale simulati; non provato nel Colab reale.
"""
import os
import re
import sys
import shutil
import time
import uuid
import warnings
import zipfile
from pathlib import Path

ESTENSIONI_VETTORIALI = (".zip", ".gpkg", ".geojson", ".json", ".shp")
ESTENSIONI_SHP = (".shp", ".shx", ".dbf", ".prj", ".cpg", ".qix", ".sbn", ".sbx", ".shp.xml")
ESTENSIONI_SHP_CARICAMENTO = ESTENSIONI_VETTORIALI + (".shx", ".dbf", ".prj", ".cpg")
CRS_PREDEFINITO = 4326
SESSIONE = time.strftime("%Y%m%d-%H%M%S") + "_" + uuid.uuid4().hex[:6]   # una per processo (sessione di Colab o kernel)


# ---------------------------------------------------------------- ambiente
def in_colab():
    """True se google.colab.files e importabile (notebook in Colab, o simulato nei test)."""
    try:
        from google.colab import files  # noqa: F401
        return True
    except Exception:
        return False


def interattivo():
    """True se si puo chiedere all'utente con input(): kernel IPython (Jupyter, Colab) o terminale. EDH_CARICAMENTO=no lo spegne."""
    if os.environ.get("EDH_CARICAMENTO", "").strip().lower() in ("no", "0", "off", "false"):
        return False
    try:
        ip = sys.modules.get("IPython")
        if ip is not None and ip.get_ipython() is not None and getattr(ip.get_ipython(), "kernel", None) is not None:
            return True
    except Exception:
        pass
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def modalita_predefinita():
    """«colab» (finestra di caricamento), «terminale» (input()) o «nessuna» (nessuna domanda: esecuzione automatica)."""
    if os.environ.get("EDH_CARICAMENTO", "").strip().lower() in ("no", "0", "off", "false"):
        return "nessuna"
    if in_colab():
        return "colab"
    return "terminale" if interattivo() else "nessuna"


def cartella_input_predefinita():
    """/content/ingressi in Colab, altrimenti ./ingressi."""
    return Path("/content/ingressi") if Path("/content").is_dir() else Path("ingressi")


def cartella_sessione(base=None):
    """Cartella dedicata alla sessione corrente: <base>/sessione_<data-ora>_<codice> (base predefinita: cartella_input_predefinita())."""
    return Path(base if base is not None else cartella_input_predefinita()) / f"sessione_{SESSIONE}"


def cartella_caricamento(cosa="aoi", base=None):
    """Nuova sottocartella univoca della sessione per un caricamento (<cosa>_<ora>_<codice>): i file caricati non si confondono con altri."""
    d = cartella_sessione(base) / f"{cosa}_{time.strftime('%H%M%S')}_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True, exist_ok=False)
    return d


# ---------------------------------------------------------------- utilita
def _est(p):
    n = Path(p).name.lower()
    return ".shp.xml" if n.endswith(".shp.xml") else Path(n).suffix


def _norm_estensioni(estensioni):
    if estensioni is None:
        return None
    if isinstance(estensioni, str):
        estensioni = (estensioni,)
    return tuple(e.lower() if e.startswith(".") else "." + e.lower() for e in estensioni)


def _testo_estensioni(estensioni):
    return ", ".join(estensioni) if estensioni else "qualsiasi"


def _vuoto(x):
    return x is None or (isinstance(x, str) and not x.strip())


def _pulisci_percorso(t):
    t = str(t).strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1].strip()
    return os.path.expanduser(t)


def _nome_sicuro(nome):
    """Solo il nome del file (niente cartelle), caratteri prudenti."""
    n = Path(str(nome).replace("\\", "/")).name
    n = re.sub(r"[^\w.\- ()]+", "_", n).strip() or "file"
    return n


def _principale(percorsi, estensioni):
    """Tra i file caricati insieme sceglie quello da usare: il primo con estensione principale nell'ordine di `estensioni`."""
    for e in (estensioni or ()):
        if e in (".shx", ".dbf", ".prj", ".cpg"):
            continue
        for p in percorsi:
            if _est(p) == e:
                return p
    return percorsi[0] if percorsi else None


# ---------------------------------------------------------------- richiesta del file
def chiedi_file(descrizione, estensioni=None, obbligatorio=False, percorso=None, cartella=None, modalita=None, tentativi=3, stampa=print):
    """Percorso del file d'ingresso «descrizione» con una delle `estensioni` (per esempio (".gpkg", ".zip")).

    percorso: valore della configurazione; se esiste si usa senza chiedere. Altrimenti, secondo `modalita` (predefinita: modalita_predefinita()):
    «colab» apre la finestra di caricamento di Colab e salva i file in `cartella` (predefinita cartella_input_predefinita()); «terminale» chiede
    il percorso con input(); «nessuna» non chiede. Ritorna il Path oppure None (nessun file); se obbligatorio e non si ottiene un file valido: FileNotFoundError."""
    est = _norm_estensioni(estensioni)
    if not _vuoto(percorso):
        p = Path(_pulisci_percorso(percorso))
        if p.exists():
            if est and p.is_file() and _est(p) not in est:
                stampa(f"{descrizione}: il file indicato nella configurazione ({p}) ha estensione {_est(p) or 'assente'}, attese {_testo_estensioni(est)}.")
            else:
                stampa(f"{descrizione}: uso il file indicato nella configurazione, {p}.")
                return p
        else:
            stampa(f"{descrizione}: il file indicato nella configurazione non esiste ({p}).")
    mod = modalita or modalita_predefinita()
    risultato = None
    if mod == "colab":
        risultato = _carica_colab(descrizione, est, cartella, stampa)
    elif mod == "terminale":
        risultato = _chiedi_terminale(descrizione, est, tentativi, stampa)
    else:
        stampa(f"{descrizione}: nessun file e nessuna possibilita di chiederlo (esecuzione non interattiva).")
    if risultato is None and obbligatorio:
        raise FileNotFoundError(f"{descrizione}: file obbligatorio non fornito (estensioni ammesse: {_testo_estensioni(est)}).")
    return risultato


def _carica_colab(descrizione, est, cartella, stampa):
    from google.colab import files
    shp = est and ".shp" in est
    stampa(f"{descrizione}: scegli il file da caricare nella finestra qui sotto (estensioni ammesse: {_testo_estensioni(est)})."
           + (" Per uno Shapefile seleziona insieme .shp, .dbf, .shx e .prj, oppure carica uno .zip." if shp else ""))
    caricati = files.upload() or {}
    if not caricati:
        stampa(f"{descrizione}: nessun file caricato.")
        return None
    od = Path(cartella) if cartella is not None else cartella_input_predefinita()
    od.mkdir(parents=True, exist_ok=True)
    salvati = []
    for nome, dati in caricati.items():
        q = od / _nome_sicuro(nome)
        if isinstance(dati, (bytes, bytearray)):
            q.write_bytes(bytes(dati))
        elif Path(str(nome)).exists():                          # alcune versioni di Colab scrivono gia il file nella cartella corrente
            shutil.copyfile(str(nome), q)
        salvati.append(q)
    ammessi = [q for q in salvati if not est or _est(q) in est or (shp and _est(q) in ESTENSIONI_SHP)]
    p = _principale(ammessi, est) if ammessi else None
    if p is None or (est and _est(p) not in est):
        stampa(f"{descrizione}: i file caricati ({', '.join(q.name for q in salvati)}) non hanno un'estensione ammessa ({_testo_estensioni(est)}).")
        return None
    stampa(f"{descrizione}: caricato {p.name}, salvato in {p}.")
    return p


def _chiedi_terminale(descrizione, est, tentativi, stampa):
    for k in range(int(tentativi)):
        try:
            t = input(f"{descrizione} - percorso del file ({_testo_estensioni(est)}; invio per annullare): ")
        except EOFError:
            stampa(f"{descrizione}: nessun input disponibile.")
            return None
        if _vuoto(t):
            stampa(f"{descrizione}: nessun file indicato.")
            return None
        p = Path(_pulisci_percorso(t))
        if not p.exists():
            stampa(f"Il percorso {p} non esiste." + (" Riprova." if k + 1 < tentativi else ""))
            continue
        if est and p.is_file() and _est(p) not in est:
            stampa(f"Estensione {_est(p) or 'assente'} non ammessa per {descrizione} (attese {_testo_estensioni(est)})." + (" Riprova." if k + 1 < tentativi else ""))
            continue
        stampa(f"{descrizione}: uso {p}.")
        return p
    stampa(f"{descrizione}: nessun percorso valido dopo {tentativi} tentativi.")
    return None


def percorso_se_attivo(valore, descrizione, estensioni, cartella=None, modalita=None, stampa=print):
    """Per gli ingressi facoltativi: valore vuoto/None = opzione non attiva, ritorna None senza chiedere; percorso esistente = lo usa;
    percorso indicato ma inesistente = chiede il file (chiedi_file). Ritorna str (come i percorsi della configurazione) o None."""
    if _vuoto(valore):
        return None
    p = chiedi_file(descrizione, estensioni, obbligatorio=False, percorso=valore, cartella=cartella, modalita=modalita, stampa=stampa)
    if p is None:
        stampa(f"{descrizione}: si prosegue senza il file.")
    return str(p) if p is not None else None


# ---------------------------------------------------------------- ZIP
def voci_sicure(zf):
    """Voci dello ZIP che si possono estrarre: niente percorsi assoluti, unita, «..», collegamenti; ignorate __MACOSX e i file nascosti.
    Ritorna (voci, scartate)."""
    ok, no = [], []
    for info in zf.infolist():
        n = info.filename.replace("\\", "/")
        parti = [x for x in n.split("/") if x]
        if info.is_dir() or not parti:
            continue
        if parti[0] == "__MACOSX" or parti[-1].startswith("._") or parti[-1].startswith("."):
            continue
        simbolico = (info.external_attr >> 16) & 0o170000 == 0o120000
        if n.startswith("/") or re.match(r"^[A-Za-z]:", n) or ".." in parti or simbolico:
            no.append(info.filename)
            continue
        ok.append(info)
    return ok, no


def candidati_zip(percorso):
    """Nomi (interni) dei file vettoriali leggibili nello ZIP: .gpkg, .geojson, .json, .shp (anche in sottocartelle)."""
    with zipfile.ZipFile(percorso) as zf:
        ok, _no = voci_sicure(zf)
    return [i.filename for i in ok if _est(i.filename) in (".gpkg", ".geojson", ".json", ".shp")]


def _scegli(elenco, cosa, scegli, stampa, modalita):
    """Elemento di `elenco` da `scegli` (nome, nome finale o indice); con piu possibilita e niente scelta: domanda (se interattivo) o errore."""
    if scegli is not None:
        if isinstance(scegli, int):
            return elenco[scegli]
        s = str(scegli).replace("\\", "/")
        per_nome = [x for x in elenco if x == s or x.endswith("/" + s) or Path(x).name == s]
        if len(per_nome) == 1:
            return per_nome[0]
        raise ValueError(f"{cosa}: «{scegli}» non trovato tra {elenco}")
    if len(elenco) == 1:
        return elenco[0]
    mod = modalita or modalita_predefinita()
    if mod in ("colab", "terminale"):
        stampa(f"{cosa}: ci sono {len(elenco)} possibilita:")
        for i, x in enumerate(elenco):
            stampa(f"  {i}: {x}")
        for _k in range(3):
            try:
                t = input(f"Numero di {cosa} da usare: ").strip()
            except EOFError:
                break
            if t.isdigit() and int(t) < len(elenco):
                return elenco[int(t)]
            per_nome = [x for x in elenco if x == t or Path(x).name == t]
            if len(per_nome) == 1:
                return per_nome[0]
            stampa("Scelta non valida.")
    raise ValueError(f"{cosa}: piu possibilita {elenco}; indica quale usare (parametro scegli/layer)")


def estrai_vettoriale(percorso, scegli=None, cartella=None, stampa=print, modalita=None):
    """Estrae dallo ZIP il file vettoriale scelto (con i file compagni dello Shapefile) in `cartella` (predefinita: accanto allo ZIP,
    <nome>_estratto). Ritorna il percorso del file estratto. Le voci con percorsi pericolosi non si estraggono mai."""
    percorso = Path(percorso)
    with zipfile.ZipFile(percorso) as zf:
        ok, no = voci_sicure(zf)
        if no:
            stampa(f"{percorso.name}: ignorate {len(no)} voci con percorsi non sicuri ({', '.join(no[:3])}).")
        cand = [i.filename for i in ok if _est(i.filename) in (".gpkg", ".geojson", ".json", ".shp")]
        if not cand:
            raise ValueError(f"{percorso.name}: nessun GeoPackage, GeoJSON o Shapefile nello ZIP (contenuto: {[i.filename for i in ok][:10]})")
        scelto = _scegli(cand, f"file nello ZIP {percorso.name}", scegli, stampa, modalita)
        if len(cand) > 1 and scegli is None:
            stampa(f"{percorso.name}: uso {scelto}.")
        base = scelto[: -len(".shp")] if scelto.lower().endswith(".shp") else None
        da_estrarre = [i for i in ok if i.filename == scelto or (base is not None and _est(i.filename) in ESTENSIONI_SHP
                                                                  and i.filename[: len(i.filename) - len(_est(i.filename))].lower() == base.lower())]
        od = Path(cartella) if cartella is not None else percorso.parent / (percorso.stem + "_estratto")
        od = od.resolve()
        od.mkdir(parents=True, exist_ok=True)
        out = None
        for info in da_estrarre:
            dest = (od / info.filename.replace("\\", "/")).resolve()
            if od not in dest.parents:                       # seconda difesa contro il path traversal
                raise ValueError(f"voce ZIP non sicura: {info.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if info.filename == scelto:
                out = dest
    return out


# ---------------------------------------------------------------- lettura vettoriale
def layer_gpkg(percorso):
    """[(nome, tipo di geometria)] dei layer del GeoPackage."""
    import pyogrio
    return [(str(r[0]), str(r[1])) for r in pyogrio.list_layers(str(percorso))]


def _poligonale(tipo):
    return "polygon" in str(tipo).lower()


def _solo_poligoni(g, avvisi):
    from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
    out = []
    for geom in g.geometry.values:
        if geom is None or geom.is_empty:
            out.append(None)
            continue
        if isinstance(geom, (Polygon, MultiPolygon)):
            out.append(geom)
            continue
        if isinstance(geom, GeometryCollection):
            parti = [x for x in geom.geoms if isinstance(x, (Polygon, MultiPolygon))]
            pol = [q for x in parti for q in (x.geoms if isinstance(x, MultiPolygon) else [x])]
            out.append(MultiPolygon(pol) if len(pol) > 1 else (pol[0] if pol else None))
            continue
        out.append(None)
    g = g.copy()
    g["geometry"] = out
    n_tolte = int(g.geometry.isna().sum())
    if n_tolte:
        avvisi.append(f"{n_tolte} geometrie non poligonali (punti o linee) escluse: le zone devono essere poligoni")
    return g[g.geometry.notna()]


def _leggi(gpd, percorso, kw, config):
    """gpd.read_file con eventuali opzioni di configurazione GDAL temporanee (SHAPE_RESTORE_SHX)."""
    if not config:
        return gpd.read_file(percorso, **kw)
    import pyogrio
    prima = {k: pyogrio.get_gdal_config_option(k) for k in config}
    pyogrio.set_gdal_config_options(config)
    try:
        return gpd.read_file(percorso, **kw)
    finally:
        pyogrio.set_gdal_config_options(prima)


def leggi_vettoriale(percorso, layer=None, scegli=None, solo_poligoni=False, crs_se_manca=CRS_PREDEFINITO, cartella_estrazione=None, stampa=print, modalita=None):
    """GeoDataFrame EPSG:4326 da GeoPackage, GeoJSON, Shapefile o ZIP (vedi il modulo).

    layer: layer del GeoPackage (con piu layer e nessun layer: domanda se interattivo, altrimenti l'unico poligonale se solo_poligoni, altrimenti errore);
    scegli: file da usare dentro lo ZIP se ce n'e piu di uno; crs_se_manca: sistema di riferimento ipotizzato se manca (.prj assente), dichiarato
    negli avvisi. solo_poligoni=True tiene solo i poligoni e controlla che l'area totale sia maggiore di zero.
    In g.attrs["caricamento"]: file, file_letto, layer, crs_originale, avvisi."""
    import geopandas as gpd
    from shapely.validation import make_valid
    p = Path(_pulisci_percorso(percorso))
    if not p.exists():
        raise FileNotFoundError(f"file non trovato: {p}")
    avvisi = []
    letto = p
    if _est(p) == ".zip":
        letto = estrai_vettoriale(p, scegli=scegli, cartella=cartella_estrazione, stampa=stampa, modalita=modalita)
        avvisi.append(f"letto {letto.name} dallo ZIP {p.name}")
    e = _est(letto)
    if e not in (".gpkg", ".geojson", ".json", ".shp"):
        raise ValueError(f"{letto.name}: formato non riconosciuto (ammessi GeoPackage, GeoJSON, Shapefile o ZIP che li contiene)")
    kw = {}
    if e == ".gpkg":
        lys = layer_gpkg(letto)
        if not lys:
            raise ValueError(f"{letto.name}: GeoPackage senza layer")
        nomi = [n for n, _t in lys]
        if layer is not None:
            if layer not in nomi:
                raise ValueError(f"{letto.name}: layer «{layer}» assente (layer presenti: {nomi})")
            kw["layer"] = layer
        elif len(nomi) > 1:
            pol = [n for n, t in lys if _poligonale(t)]
            mod = modalita or modalita_predefinita()
            if mod in ("colab", "terminale"):
                kw["layer"] = _scegli(nomi, f"layer del GeoPackage {letto.name}", None, stampa, mod)
            elif solo_poligoni and len(pol) == 1:
                kw["layer"] = pol[0]
                avvisi.append(f"GeoPackage con {len(nomi)} layer: uso l'unico poligonale, «{pol[0]}»")
            else:
                raise ValueError(f"{letto.name}: piu layer {nomi}; indica quale usare (parametro layer)")
        else:
            kw["layer"] = nomi[0]
    config = {}
    if e == ".shp":
        compagni = {x.suffix.lower(): x for x in letto.parent.glob(letto.stem + ".*")}
        if ".dbf" not in compagni:
            raise ValueError(f"{letto.name}: manca il file .dbf degli attributi (carica insieme .shp, .dbf, .shx e .prj, oppure uno ZIP)")
        if ".shx" not in compagni:
            avvisi.append("manca il file .shx: indice ricostruito da GDAL (SHAPE_RESTORE_SHX)")
            config["SHAPE_RESTORE_SHX"] = "YES"
        if ".prj" not in compagni:
            avvisi.append(f"manca il file .prj: sistema di riferimento non dichiarato, ipotizzato EPSG:{crs_se_manca}")
    g = _leggi(gpd, letto, kw, config)
    crs0 = g.crs
    if g.crs is None:
        if e != ".shp":
            avvisi.append(f"sistema di riferimento non dichiarato, ipotizzato EPSG:{crs_se_manca}")
        g = g.set_crs(crs_se_manca)
        b = g.total_bounds
        if int(str(crs_se_manca).split(":")[-1]) == 4326 and len(g) and not (-180 <= b[0] <= 180 and -180 <= b[2] <= 180 and -90 <= b[1] <= 90 and -90 <= b[3] <= 90):
            raise ValueError(f"{letto.name}: coordinate fuori dall'intervallo dei gradi e sistema di riferimento assente: aggiungi il .prj o indica crs_se_manca")
    g = g.to_crs(4326)
    g = g[g.geometry.notna()]
    nv = ~g.geometry.is_valid
    if nv.any():
        g = g.copy()
        g.loc[nv, "geometry"] = [make_valid(x) for x in g.geometry[nv]]
        avvisi.append(f"{int(nv.sum())} geometrie non valide riparate (make_valid)")
    g = g[~g.geometry.is_empty]
    if solo_poligoni:
        g = _solo_poligoni(g, avvisi)
        if not len(g):
            raise ValueError(f"{letto.name}: nessun poligono (le zone devono essere poligoni)")
        area = float(g.to_crs(g.estimate_utm_crs()).geometry.area.sum())
        if not area > 0:
            raise ValueError(f"{letto.name}: area totale nulla")
    elif not len(g):
        raise ValueError(f"{letto.name}: nessuna geometria")
    g = g.reset_index(drop=True)
    g.attrs["caricamento"] = {"file": str(p), "file_letto": str(letto), "layer": kw.get("layer"), "crs_originale": str(crs0) if crs0 is not None else None,
                              "avvisi": avvisi}
    for a in avvisi:
        stampa(f"{p.name}: {a}.")
    return g


def colonna_id(g, id_col=None):
    """Colonna da usare come identificativo della zona: la stessa regola di edh_climate.zones_from_file
    (edh_climate._colonna_id_zone: id_col se valida, altrimenti la prima di edh_climate.ID_COL_CANDIDATE, senza distinzione
    di maiuscole, con valori univoci e non vuoti). None se nessuna (allora Z01, Z02, ...)."""
    import edh_climate as E
    return E._colonna_id_zone(g, id_col)


def leggi_zone(percorso, id_col=None, layer=None, scegli=None, stampa=print, modalita=None, **kw):
    """Zone dell'area di studio da file (leggi_vettoriale con solo poligoni) con colonna «name» per edh_contract.ensure_zone_id:
    la colonna d'identificativo riconosciuta (colonna_id) oppure Z01, Z02, ... Le altre colonne (attributi E/V) restano.
    Se il file ha gia «zone_id» resta quella."""
    import edh_climate as E
    g = leggi_vettoriale(percorso, layer=layer, scegli=scegli, solo_poligoni=True, stampa=stampa, modalita=modalita, **kw)
    info = g.attrs.get("caricamento", {})
    c = colonna_id(g, id_col)
    g = g.copy()
    if "zone_id" in g.columns and g["zone_id"].astype(str).is_unique and not g["zone_id"].isna().any():
        g["zone_id"] = g["zone_id"].astype(str)
        info["colonna_id"] = "zone_id"
    elif c is not None:
        g["name"] = g[c].astype(str)
        info["colonna_id"] = c
    else:
        g["name"] = [f"Z{i + 1:02d}" for i in range(len(g))]
        info["colonna_id"] = None
        stampa(f"{Path(str(percorso)).name}: nessuna colonna d'identificativo riconosciuta ({', '.join(E.ID_COL_CANDIDATE)}): zone numerate Z01, Z02, ...")
    g.attrs["caricamento"] = info
    stampa(f"Zone lette: {len(g)} poligoni" + (f", identificativo dalla colonna «{info['colonna_id']}»" if info.get("colonna_id") else "") + ".")
    return g


OPZIONE_SENZA_CARICAMENTO = "AOI_FILE_SENZA_CARICAMENTO"
DESCRIZIONE_ZONE = "Zone dell'area di studio (GeoPackage, GeoJSON, Shapefile o ZIP)"


def _copia_in(p, dest):
    """Copia il file indicato da terminale nella cartella del caricamento (Shapefile: anche i file compagni con lo stesso nome)."""
    p = Path(p)
    if p.is_dir():
        q = dest / _nome_sicuro(p.name)
        shutil.copytree(p, q)
        return q
    if _est(p) == ".shp":
        for f in p.parent.iterdir():
            if f.is_file() and f.name.lower().startswith(p.stem.lower() + ".") and _est(f) in ESTENSIONI_SHP:
                shutil.copyfile(f, dest / _nome_sicuro(f.name))
        return dest / _nome_sicuro(p.name)
    q = dest / _nome_sicuro(p.name)
    shutil.copyfile(p, q)
    return q


def carica_zone_file(descrizione=DESCRIZIONE_ZONE, cartella=None, modalita=None, tentativi=3, stampa=print):
    """Chiede SEMPRE il file delle zone (nessuna ricerca nelle cartelle locali): Colab = finestra di caricamento, terminale = domanda del
    percorso (poi il file e copiato), «nessuna» = FileNotFoundError. Il file finisce in una sottocartella univoca della sessione
    (cartella_caricamento, base `cartella`). Ritorna (Path del file salvato, origine)."""
    est = ESTENSIONI_SHP_CARICAMENTO
    mod = modalita or modalita_predefinita()
    if mod == "colab":
        dest = cartella_caricamento("aoi", cartella)
        p = _carica_colab(descrizione, est, dest, stampa)
        origine = "finestra di caricamento di Colab"
    elif mod == "terminale":
        q = _chiedi_terminale(descrizione, est, tentativi, stampa)
        p = None
        if q is not None:
            dest = cartella_caricamento("aoi", cartella)
            p = _copia_in(q, dest)
            stampa(f"{descrizione}: copiato in {p} (cartella di questo caricamento).")
        origine = "percorso indicato da terminale"
    else:
        stampa(f"{descrizione}: nessuna possibilita di chiedere il file (esecuzione non interattiva).")
        p, origine = None, None
    if p is None:
        raise FileNotFoundError(f"{descrizione}: file non caricato (estensioni ammesse: {_testo_estensioni(est)}). In un'esecuzione non interattiva "
                                f"indica il file in {OPZIONE_SENZA_CARICAMENTO} (Avanzate – sezione 4).")
    return p, origine


def chiedi_zone(senza_caricamento=None, descrizione=DESCRIZIONE_ZONE, id_col=None, layer=None, cartella=None, modalita=None, stampa=print):
    """Flusso dell'AOI da file (AOI_MODE = "file"). Con senza_caricamento vuoto (predefinito) chiede sempre il caricamento (carica_zone_file),
    senza cercare file nelle cartelle locali; con un percorso (opzione AOI_FILE_SENZA_CARICAMENTO, Avanzate 4) salta la richiesta e usa quel
    file, che deve esistere. Poi leggi_zone (ZIP, GeoPackage con scelta del layer, GeoJSON, Shapefile; colonna id). Ritorna (GeoDataFrame, percorso)."""
    if not _vuoto(senza_caricamento):
        p = Path(_pulisci_percorso(senza_caricamento))
        if not p.exists():
            raise FileNotFoundError(f"{OPZIONE_SENZA_CARICAMENTO}: il file {p} non esiste (svuota l'opzione per caricare il file).")
        if p.is_file() and _est(p) not in ESTENSIONI_SHP_CARICAMENTO:
            raise FileNotFoundError(f"{OPZIONE_SENZA_CARICAMENTO}: estensione {_est(p) or 'assente'} non ammessa ({_testo_estensioni(ESTENSIONI_SHP_CARICAMENTO)}).")
        stampa(f"{descrizione}: {OPZIONE_SENZA_CARICAMENTO} indicato, salto la richiesta di caricamento e uso {p}.")
        origine = f"file indicato in {OPZIONE_SENZA_CARICAMENTO}"
    else:
        p, origine = carica_zone_file(descrizione, cartella=cartella, modalita=modalita, stampa=stampa)
    g = leggi_zone(p, id_col=id_col, layer=layer, stampa=stampa, modalita=modalita)
    g.attrs["caricamento"] = {**g.attrs.get("caricamento", {}), "origine": origine, "file": str(p)}
    return g, p


def vettoriale_per_modulo(percorso, stampa=print, modalita=None):
    """Percorso leggibile direttamente da geopandas: per uno ZIP il file vettoriale estratto (gpkg, geojson o shp), altrimenti il percorso."""
    if percorso is None:
        return None
    p = Path(percorso)
    if _est(p) == ".zip":
        return str(estrai_vettoriale(p, stampa=stampa, modalita=modalita))
    return str(p)


# ---------------------------------------------------------------- altri ingressi a file del notebook
INGRESSI = {   # nome del parametro: (descrizione, estensioni); le zone (AOI) non sono qui: chiedi_zone chiede sempre il caricamento
    "IMPERVIOUS_TIF_PATH": ("Raster dell'impermeabilizzazione (GeoTIFF Copernicus HRL Imperviousness)", (".tif", ".tiff")),
    "BUILDINGS_PATH": ("Edifici con altezza (GeoPackage, GeoJSON, Shapefile o ZIP)", ESTENSIONI_SHP_CARICAMENTO),
    "HEIGHT_RASTER_PATH": ("Raster delle altezze degli edifici (GeoTIFF)", (".tif", ".tiff")),
    "MOBILITA_PUN_CSV": ("Punti di ricarica PUN (CSV)", (".csv", ".txt")),
    "MOBILITA_GTFS_ZIP": ("Orari del trasporto pubblico GTFS (ZIP)", (".zip",)),
    "OFFICIAL_SOURCES": ("Elenco ufficiale di funzioni sensibili (CSV o foglio di calcolo)", (".csv", ".txt", ".xls", ".xlsx", ".ods")),
    "FRAME_PNG_PATH": ("Schermata GIS dell'inquadramento (PNG)", (".png", ".jpg", ".jpeg")),
    "VALIDAZIONE_PERCORSO": ("Rapporto di validazione ERA5 (validazione.json)", (".json",)),
}


def risolvi_sezione(ns, sezione, modalita=None, cartella=None, stampa=print):
    """Ingressi a file delle sezioni avanzate (chiamata da edh_config.applica dopo i controlli): se l'opzione e attiva e il file manca
    si chiede il file (chiedi_file). Modifica ns sul posto e ritorna l'elenco dei parametri aggiornati.
    5b: ogni voce di OFFICIAL_SOURCES con path inesistente; 5c: con SHADE_SOURCE = file, edifici o raster delle altezze; 5d: MOBILITA_PUN_CSV
    e MOBILITA_GTFS_ZIP indicati ma inesistenti; 11: FRAME_PNG_PATH e VALIDAZIONE_PERCORSO (file .json) indicati ma inesistenti."""
    cambiati = []
    kw = dict(cartella=cartella, modalita=modalita, stampa=stampa)
    if sezione == "5b":
        fonti = list(ns.get("OFFICIAL_SOURCES") or [])
        for i, sp in enumerate(fonti):
            if isinstance(sp, dict) and not _vuoto(sp.get("path")) and not Path(_pulisci_percorso(sp["path"])).exists():
                d, e = INGRESSI["OFFICIAL_SOURCES"]
                q = chiedi_file(f"{d}: {sp.get('nome') or sp.get('categoria') or i}", e, obbligatorio=False, percorso=sp["path"], **kw)
                if q is None:
                    raise FileNotFoundError(f"OFFICIAL_SOURCES[{i}]: file {sp['path']} non trovato e non caricato (toglilo dall'elenco o correggi il percorso)")
                fonti[i] = {**sp, "path": str(q)}
                cambiati.append(f"OFFICIAL_SOURCES[{i}]")
        if cambiati:
            ns["OFFICIAL_SOURCES"] = fonti
    elif sezione == "5c" and ns.get("SHADE_SOURCE") == "file":
        b, h = ns.get("BUILDINGS_PATH"), ns.get("HEIGHT_RASTER_PATH")
        b_ok = not _vuoto(b) and Path(_pulisci_percorso(b)).exists()
        h_ok = not _vuoto(h) and Path(_pulisci_percorso(h)).exists()
        if b_ok:
            q = vettoriale_per_modulo(_pulisci_percorso(b), stampa=stampa, modalita=modalita)
            if q != b:
                ns["BUILDINGS_PATH"] = q
                cambiati.append("BUILDINGS_PATH")
        elif not h_ok:
            if not _vuoto(h):
                q = chiedi_file(*INGRESSI["HEIGHT_RASTER_PATH"], obbligatorio=False, percorso=h, **kw)
                if q is not None:
                    ns["HEIGHT_RASTER_PATH"] = ns["HEIGHT_RASTER"] = str(q)
                    return cambiati + ["HEIGHT_RASTER_PATH"]
            d, e = INGRESSI["BUILDINGS_PATH"]
            q = chiedi_file(d + " oppure raster delle altezze (GeoTIFF)", e + (".tif", ".tiff"), obbligatorio=False, percorso=b, **kw)
            if q is None:
                raise FileNotFoundError("SHADE_SOURCE = file: indica BUILDINGS_PATH oppure HEIGHT_RASTER_PATH (file non trovato e non caricato)")
            if _est(q) in (".tif", ".tiff"):
                ns["HEIGHT_RASTER_PATH"] = ns["HEIGHT_RASTER"] = str(q)
                cambiati.append("HEIGHT_RASTER_PATH")
            else:
                ns["BUILDINGS_PATH"] = vettoriale_per_modulo(q, stampa=stampa, modalita=modalita)
                cambiati.append("BUILDINGS_PATH")
    elif sezione == "5d":
        for n in ("MOBILITA_PUN_CSV", "MOBILITA_GTFS_ZIP"):
            v = ns.get(n)
            if not _vuoto(v) and not Path(_pulisci_percorso(v)).exists():
                ns[n] = percorso_se_attivo(v, *INGRESSI[n], **kw)
                cambiati.append(n)
    elif sezione == "11":
        v = ns.get("FRAME_PNG_PATH")
        if not _vuoto(v) and not Path(_pulisci_percorso(v)).exists():
            ns["FRAME_PNG_PATH"] = percorso_se_attivo(v, *INGRESSI["FRAME_PNG_PATH"], **kw) or ""
            ns["FRAME_PNG"] = ns["FRAME_PNG_PATH"] or None
            cambiati.append("FRAME_PNG_PATH")
        v = ns.get("VALIDAZIONE_PERCORSO")
        if not _vuoto(v) and not Path(_pulisci_percorso(v)).exists() and str(v).strip().lower().endswith(".json"):
            ns["VALIDAZIONE_PERCORSO"] = percorso_se_attivo(v, *INGRESSI["VALIDAZIONE_PERCORSO"], **kw) or ""
            cambiati.append("VALIDAZIONE_PERCORSO")
    return cambiati
