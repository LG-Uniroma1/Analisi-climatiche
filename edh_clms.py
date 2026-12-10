# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Impermeabilizzazione Copernicus HRL Imperviousness Density 2024 tramite l'API di download CLMS (Copernicus Land Monitoring Service).

Flusso (documentazione ufficiale, sezioni «Authentication» e «Download» di https://eea.github.io/clms-api-docs/ e guida M2M
https://land.copernicus.eu/en/how-to-guides/how-to-download-spatial-data/how-to-download-m2m):
1. chiave di servizio EU Login (JSON intero nel Secret Colab CLMS_SERVICE_KEY) -> JWT RS256 (iss=client_id, sub=user_id, aud=token_uri, iat, exp = iat + 1 h);
2. POST su token_uri (application/x-www-form-urlencoded, grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer) -> access token (1 h), senza header Authorization;
   alla scadenza («Access token expired», HTTP 401) il JWT si rigenera, si chiede un nuovo token e si ripete la richiesta fallita;
3. GET @search (portal_type=DataSet) -> UID del dataset «Imperviousness Density 2024» e id dell'elemento (collezione 10m o 100m, GeoTIFF);
4. POST @datarequest_post con BoundingBox, OutputFormat Geotiff, OutputGCS EPSG:4326 -> TaskID;
5. polling di GET @datarequest_search?status=Finished_ok / In_progress fino al DownloadURL, con timeout dichiarato;
6. download dello zip (disponibile 72 ore), estrazione del GeoTIFF, cache locale con indice: mai riscaricare (neanche la stessa richiesta, se il file c'e).

Il risultato e un percorso GeoTIFF per `edh_autodata.fetch_all(impervious=...)` / `IMPERVIOUS_TIF`: ritaglio e media zonale 0-100 le fa il flusso
esistente (edh_open_data.load_raster + edh_socio.raster_zonal_mean; 254 = non classificabile e 255 = fuori area sono esclusi dal campo 0-100).
`ottieni_impermeabilizzazione` non solleva eccezioni: in caso di errore, chiave assente, scadenza o risposta inattesa torna stato «ispra»
(fallback: consumo di suolo ISPRA 2024 come proxy), dichiarato nel report; con successo torna stato «copernicus».

Sicurezza: il contenuto della chiave non e mai stampato; ogni messaggio di errore e ripulito da chiave privata, client_id, key_id, JWT e token.

Provato solo con risposte simulate (test_clms.py); non provato con il servizio CLMS reale (nessuna credenziale in sviluppo; il servizio era in
manutenzione al momento della scrittura), ne in Colab. Da verificare sul servizio reale: titolo esatto del dataset 2024 e ordine delle coordinate di BoundingBox
(la documentazione descrive [N, E, S, W] ma il suo esempio numerico e [W, N, E, S]): l'ordine e un parametro e il raster scaricato e controllato contro l'area chiesta.
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import edh_margini as MG

API_BASE = "https://land.copernicus.eu/api/"
URL_TOKEN_PREDEFINITO = "https://land.copernicus.eu/@@oauth2-token"
NOME_SECRET = "CLMS_SERVICE_KEY"
CAMPI_CHIAVE = ("client_id", "user_id", "private_key", "token_uri")
FONTI = ("https://eea.github.io/clms-api-docs/authentication.html",
         "https://eea.github.io/clms-api-docs/download.html",
         "https://land.copernicus.eu/en/how-to-guides/how-to-download-spatial-data/how-to-download-m2m")
DATASET_PAROLE = ("imperviousness", "density")
DATASET_ESCLUSE = ("change", "classified", "built-up", "built up", "status layer", "ibu", "ibua")
ANNO = 2024
RISOLUZIONI = ("10m", "100m")
ORDINI_BBOX = ("WNES", "NESW")
ORDINE_BBOX_PREDEFINITO = "WNES"      # come nell'esempio numerico della documentazione (lon_min, lat_max, lon_max, lat_min)
TIMEOUT_MIN_PREDEFINITO = 30
INTERVALLO_S = 20
CODICI_NON_VALIDI = (254, 255)         # 254 = non classificabile, 255 = fuori area (HRL Imperviousness Density)
INDICE = "clms_indice.json"
SOTTOCARTELLA = "clms"
STATI = ("copernicus", "ispra")


class ErroreCLMS(RuntimeError):
    """Errore del flusso CLMS: il messaggio e gia ripulito dai segreti."""


class TimeoutCLMS(ErroreCLMS):
    """La richiesta non e stata completata entro il timeout dichiarato."""


# ---------------------------------------------------------------- chiave e pulizia dei messaggi
def _segreti(chiave):
    s = []
    if isinstance(chiave, dict):
        for k in ("private_key", "client_id", "key_id", "user_id"):
            v = chiave.get(k)
            if isinstance(v, str) and len(v) >= 4:
                s.append(v)
                if k == "private_key":
                    s.extend(r.strip() for r in v.replace("\\n", "\n").split("\n") if len(r.strip()) >= 16 and not r.startswith("-----"))
    return s


def pulisci(testo, chiave=None, extra=()):
    """Toglie da un testo la chiave privata, gli identificativi della chiave, i JWT e i token."""
    t = str(testo)
    for s in sorted(set(_segreti(chiave)) | {str(x) for x in extra if x and len(str(x)) >= 8}, key=len, reverse=True):
        t = t.replace(s, "***")
    t = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", "***chiave***", t, flags=re.S)
    t = re.sub(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*", "***jwt***", t)
    t = re.sub(r"(?i)(bearer|assertion=|access_token\"?\s*[:=]\s*\"?)\s*[A-Za-z0-9_\-\.]{16,}", r"\1 ***", t)
    return t


def leggi_chiave(testo):
    """Interpreta il contenuto del Secret (JSON intero o dict). Solleva ErroreCLMS senza mai includere il contenuto."""
    if isinstance(testo, dict):
        k = dict(testo)
    else:
        if not testo or not str(testo).strip():
            raise ErroreCLMS(f"Secret {NOME_SECRET} assente o vuoto")
        try:
            k = json.loads(str(testo))
        except ValueError:
            raise ErroreCLMS(f"Secret {NOME_SECRET} non e un JSON valido (incollare il file della chiave di servizio EU Login per intero)") from None
    if not isinstance(k, dict):
        raise ErroreCLMS(f"Secret {NOME_SECRET}: il JSON deve essere un oggetto")
    mancanti = [c for c in CAMPI_CHIAVE if not k.get(c)]
    if mancanti:
        raise ErroreCLMS(f"Secret {NOME_SECRET}: mancano i campi {', '.join(mancanti)}")
    return k


# ---------------------------------------------------------------- JWT RS256 e token
def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def crea_jwt(chiave, ora=None, durata_s=3600):
    """JWT RS256 con claim iss, sub, aud, iat, exp (exp al massimo 1 ora dopo iat). Usa `cryptography` (nessuna dipendenza da PyJWT)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    iat = int(time.time() if ora is None else ora)
    claims = {"iss": chiave["client_id"], "sub": chiave["user_id"], "aud": chiave["token_uri"], "iat": iat, "exp": iat + min(int(durata_s), 3600)}
    h = _b64(json.dumps({"typ": "JWT", "alg": "RS256"}, separators=(",", ":")).encode())
    p = _b64(json.dumps(claims, separators=(",", ":")).encode())
    try:
        pk = serialization.load_pem_private_key(str(chiave["private_key"]).replace("\\n", "\n").encode("utf-8"), password=None)
        firma = pk.sign(f"{h}.{p}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    except Exception as ex:
        raise ErroreCLMS(f"chiave privata non utilizzabile ({type(ex).__name__})") from None
    return f"{h}.{p}.{_b64(firma)}"


class ClientCLMS:
    """Sessione autenticata verso l'API CLMS con rinnovo del token alla scadenza. `sessione` = requests.Session (o un doppio nei test)."""

    def __init__(self, chiave, sessione=None, base=API_BASE, orologio=time.time, timeout_http=60):
        self.chiave = leggi_chiave(chiave)
        if sessione is None:
            import requests
            sessione = requests.Session()
        self.s, self.base, self.orologio, self.timeout_http = sessione, base, orologio, timeout_http
        self.token = None
        self.token_scade = 0.0
        self.n_token = 0

    def _pulisci(self, t):
        return pulisci(t, self.chiave, extra=(self.token,))

    def nuovo_token(self):
        """POST sul token_uri senza header Authorization."""
        grant = crea_jwt(self.chiave, ora=self.orologio())
        try:
            r = self.s.post(self.chiave["token_uri"], headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
                            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": grant}, timeout=self.timeout_http)
        except Exception as ex:
            raise ErroreCLMS(self._pulisci(f"token non ottenuto: {type(ex).__name__}: {ex}")) from None
        if r.status_code != 200:
            raise ErroreCLMS(self._pulisci(f"token non ottenuto: HTTP {r.status_code} {str(getattr(r, 'text', ''))[:200]}"))
        try:
            d = r.json()
            tok = d["access_token"]
        except Exception:
            raise ErroreCLMS("token non ottenuto: risposta senza access_token") from None
        self.token, self.n_token = tok, self.n_token + 1
        self.token_scade = self.orologio() + float(d.get("expires_in", 3600)) - 60
        return tok

    @staticmethod
    def _scaduto(r):
        """Con HTTP 401 («Access token expired» o token non piu valido) si rinnova il token una sola volta."""
        return r.status_code == 401

    def richiesta(self, metodo, percorso, **kw):
        """Richiesta autenticata. Con 401 rigenera il token e ripete una sola volta la stessa richiesta."""
        url = percorso if str(percorso).startswith("http") else self.base + str(percorso).lstrip("/")
        if self.token is None or self.orologio() >= self.token_scade:
            self.nuovo_token()
        for tentativo in (0, 1):
            h = {"Accept": "application/json", "Authorization": f"Bearer {self.token}"}
            h.update(kw.get("headers") or {})
            k2 = dict(kw); k2["headers"] = h; k2.setdefault("timeout", self.timeout_http)
            try:
                r = self.s.request(metodo, url, **k2)
            except Exception as ex:
                raise ErroreCLMS(self._pulisci(f"{metodo} {percorso}: {type(ex).__name__}: {ex}")) from None
            if tentativo == 0 and self._scaduto(r):
                self.nuovo_token()
                continue
            return r
        return r

    def json(self, metodo, percorso, atteso=(200,), **kw):
        r = self.richiesta(metodo, percorso, **kw)
        if r.status_code not in atteso:
            raise ErroreCLMS(self._pulisci(f"{metodo} {str(percorso)[:80]}: HTTP {r.status_code} {str(getattr(r, 'text', ''))[:200]}"))
        try:
            return r.json()
        except Exception:
            raise ErroreCLMS(f"{metodo} {str(percorso)[:80]}: risposta non JSON") from None


# ---------------------------------------------------------------- ricerca del dataset
def elenca_dataset(client, max_pagine=40):
    """Tutti i DataSet con UID, formato e informazioni di download (risultati a gruppi, batching.next)."""
    url = "@search?portal_type=DataSet&metadata_fields=UID&metadata_fields=dataset_full_format&metadata_fields=dataset_download_information&b_size=100"
    out, n = [], 0
    while url and n < max_pagine:
        d = client.json("GET", url)
        out.extend(d.get("items") or [])
        url = (d.get("batching") or {}).get("next")
        n += 1
    return out


def _titolo_ok(titolo, anno):
    t = str(titolo or "").lower()
    return all(p in t for p in DATASET_PAROLE) and str(anno) in t and not any(e in t for e in DATASET_ESCLUSE)


def trova_dataset(client, anno=ANNO, uid=None, elementi=None):
    """Dataset HRL Imperviousness Density dell'anno richiesto. Con `uid` indicato dall'utente lo cerca per UID; altrimenti per titolo (ambiguita = errore)."""
    el = elementi if elementi is not None else elenca_dataset(client)
    if uid:
        t = [x for x in el if x.get("UID") == uid]
        if not t:
            raise ErroreCLMS("nessun dataset con l'UID indicato nel catalogo CLMS")
        return t[0]
    t = [x for x in el if _titolo_ok(x.get("title"), anno)]
    if not t:
        raise ErroreCLMS(f"dataset «Imperviousness Density {anno}» non trovato nel catalogo CLMS (indicare l'UID in Avanzate)")
    if len(t) > 1:
        raise ErroreCLMS(f"{len(t)} dataset corrispondono a «Imperviousness Density {anno}»: indicare l'UID in Avanzate ({'; '.join(str(x.get('title'))[:60] for x in t[:3])})")
    return t[0]


def scegli_elemento(dataset, risoluzione="10m"):
    """Elemento di download GeoTIFF della collezione richiesta (10m o 100m): ritorna il suo id."""
    if risoluzione not in RISOLUZIONI:
        raise ErroreCLMS(f"risoluzione {risoluzione!r} non valida: usare 10m o 100m")
    items = (dataset.get("dataset_download_information") or {}).get("items") or []
    for x in items:
        coll = re.sub(r"\s+", "", str(x.get("collection") or "")).lower()
        fmt = str(x.get("full_format") or "").lower()
        if coll == risoluzione and "tif" in fmt and (not x.get("name") or "raster" in str(x.get("name")).lower()):
            return x.get("@id")
    raise ErroreCLMS(f"nessun elemento GeoTIFF a {risoluzione} nel dataset ({len(items)} elementi)")


# ---------------------------------------------------------------- richiesta, attesa, download
def bbox_zone(zones, margin_km=None):
    """(ovest, sud, est, nord) in EPSG:4326 delle zone, con margine in km (None: MARGINE_RICERCA_KM, edh_margini)."""
    return MG.bbox_wsen(zones, margin_km)


def bbox_api(bbox, ordine=ORDINE_BBOX_PREDEFINITO):
    """Coordinate nell'ordine richiesto: WNES = [lon_min, lat_max, lon_max, lat_min] (esempio della documentazione); NESW = [lat_max, lon_max, lat_min, lon_min] (testo della documentazione)."""
    w, s, e, n = bbox
    if ordine == "WNES":
        return [w, n, e, s]
    if ordine == "NESW":
        return [n, e, s, w]
    raise ErroreCLMS(f"ordine delle coordinate {ordine!r} non valido")


def richiedi_download(client, uid, id_elemento, bbox, ordine=ORDINE_BBOX_PREDEFINITO, gcs="EPSG:4326"):
    corpo = {"Datasets": [{"DatasetID": uid, "DatasetDownloadInformationID": id_elemento, "BoundingBox": bbox_api(bbox, ordine),
                           "OutputFormat": "Geotiff", "OutputGCS": gcs}]}
    d = client.json("POST", "@datarequest_post", atteso=(200, 201), json=corpo, headers={"Content-Type": "application/json"})
    if d.get("ErrorTaskIds"):
        raise ErroreCLMS(f"richiesta di download rifiutata: {str(d.get('ErrorTaskIds'))[:200]}")
    ids = d.get("TaskIds") or []
    if not ids or not ids[0].get("TaskID"):
        raise ErroreCLMS("richiesta di download senza TaskID nella risposta")
    return str(ids[0]["TaskID"])


def stato_task(client, task_id):
    """(stato, voce): 'finito' con DownloadURL, 'in_corso' o 'assente' (ne in corso ne concluso con successo)."""
    f = client.json("GET", "@datarequest_search?status=Finished_ok")
    v = f.get(str(task_id)) if isinstance(f, dict) else None
    if isinstance(v, dict):
        if v.get("DownloadURL"):
            return "finito", v
        return "finito_senza_url", v
    p = client.json("GET", "@datarequest_search?status=In_progress")
    v = p.get(str(task_id)) if isinstance(p, dict) else None
    if isinstance(v, dict):
        return "in_corso", v
    return "assente", None


def attendi(client, task_id, timeout_s=TIMEOUT_MIN_PREDEFINITO * 60, intervallo_s=INTERVALLO_S, sleep=time.sleep, clock=time.monotonic, assenze_max=3):
    """Polling di @datarequest_search fino al DownloadURL. Timeout dichiarato: TimeoutCLMS (il TaskID resta nell'indice per riprendere)."""
    t0, assenze = clock(), 0
    while True:
        st, v = stato_task(client, task_id)
        if st == "finito":
            return v["DownloadURL"]
        if st == "finito_senza_url":
            raise ErroreCLMS(f"richiesta {task_id} conclusa senza DownloadURL")
        assenze = assenze + 1 if st == "assente" else 0
        if assenze >= assenze_max:
            raise ErroreCLMS(f"richiesta {task_id} non piu in corso ne conclusa con successo (errore o annullata lato CLMS)")
        if clock() - t0 + intervallo_s > timeout_s:
            raise TimeoutCLMS(f"richiesta {task_id} non completata entro il timeout dichiarato di {timeout_s / 60:g} minuti")
        sleep(intervallo_s)


def scarica_file(client, url, destinazione, chunk=1 << 20):
    """Scarica il file senza inviare l'header Authorization a un altro server (il link del risultato e pubblico per 72 ore)."""
    destinazione = Path(destinazione)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    tmp = destinazione.with_suffix(destinazione.suffix + ".part")
    try:
        r = client.s.get(url, stream=True, timeout=client.timeout_http * 5)
        if r.status_code != 200:
            raise ErroreCLMS(f"download del risultato: HTTP {r.status_code}")
        with open(tmp, "wb") as f:
            for b in r.iter_content(chunk):
                if b:
                    f.write(b)
        os.replace(tmp, destinazione)
    except ErroreCLMS:
        raise
    except Exception as ex:
        raise ErroreCLMS(client._pulisci(f"download del risultato: {type(ex).__name__}: {ex}")) from None
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return destinazione


def estrai_tif(zip_path, cartella):
    """Estrae i GeoTIFF dello zip; con piu file li unisce in un mosaico (rasterio). Ritorna il percorso del tif."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as z:
            nomi = [n for n in z.namelist() if n.lower().endswith((".tif", ".tiff")) and not n.endswith("/")]
            if not nomi:
                raise ErroreCLMS("lo zip scaricato non contiene GeoTIFF")
            fuori = []
            for n in nomi:
                dest = cartella / Path(n).name
                with z.open(n) as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                fuori.append(dest)
    except zipfile.BadZipFile:
        raise ErroreCLMS("il file scaricato non e uno zip valido") from None
    if len(fuori) == 1:
        return fuori[0]
    import rasterio
    from rasterio.merge import merge
    srcs = [rasterio.open(p) for p in fuori]
    try:
        arr, tr = merge(srcs)
        prof = srcs[0].profile.copy()
        prof.update(height=arr.shape[1], width=arr.shape[2], transform=tr)
        out = cartella / (fuori[0].stem + "_mosaico.tif")
        with rasterio.open(out, "w", **prof) as d:
            d.write(arr)
    finally:
        for s in srcs:
            s.close()
    return out


def controlla_raster(path, bbox, attesa_min_sovrapposizione=0.5):
    """Il raster deve coprire l'area chiesta (controllo dell'ordine delle coordinate) e avere valori 0-100 / 254 / 255. Ritorna (frazione coperta, frazione valida 0-100)."""
    import numpy as np
    import rasterio
    from rasterio.warp import transform_bounds
    with rasterio.open(path) as r:
        b = transform_bounds(r.crs, "EPSG:4326", *r.bounds) if r.crs else tuple(r.bounds)
        w, s, e, n = bbox
        iw, is_, ie, in_ = max(w, b[0]), max(s, b[1]), min(e, b[2]), min(n, b[3])
        area = max(0.0, ie - iw) * max(0.0, in_ - is_)
        cop = area / max((e - w) * (n - s), 1e-12)
        a = r.read(1, masked=True)
        v = np.ma.filled(a.astype("float64"), np.nan)
    ok = np.isfinite(v) & (v >= 0) & (v <= 100)
    nonval = np.isfinite(v) & ~ok & ~np.isin(v, CODICI_NON_VALIDI)
    if cop < attesa_min_sovrapposizione:
        raise ErroreCLMS(f"il raster scaricato copre solo il {cop:.0%} dell'area chiesta: ordine delle coordinate di BoundingBox sbagliato o area fuori copertura")
    if v.size and nonval.mean() > 0.01:
        raise ErroreCLMS("il raster scaricato ha valori fuori dai codici attesi (0-100, 254, 255): non e Imperviousness Density")
    return float(cop), float(ok.mean()) if v.size else 0.0


# ---------------------------------------------------------------- cache locale con indice
def _cartella(dati_dir):
    return Path(dati_dir) / SOTTOCARTELLA


def leggi_indice(dati_dir):
    p = _cartella(dati_dir) / INDICE
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _scrivi_indice(dati_dir, idx):
    c = _cartella(dati_dir)
    c.mkdir(parents=True, exist_ok=True)
    tmp = c / (INDICE + ".tmp")
    tmp.write_text(json.dumps(idx, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, c / INDICE)


def chiave_cache(anno, risoluzione, bbox, uid=None):
    b = ",".join(f"{x:.4f}" for x in bbox)
    return hashlib.sha1(f"{anno}|{risoluzione}|{b}|{uid or ''}".encode()).hexdigest()[:16]


def cerca_in_cache_contenuta(idx, cartella, anno, risoluzione, uid, bb):
    """(chiave, voce) di un file gia scaricato dello stesso anno, risoluzione e dataset il cui riquadro contiene bb (nessun nuovo download se si cambia il margine
    di ricerca in piu piccolo); (None, None) se non c'e. Le voci senza anno (scritte prima del 10/12/2026) non sono riutilizzate."""
    migliore = (None, None, None)
    for k, v in idx.items():
        if not isinstance(v, dict) or v.get("stato") != "scaricato" or not v.get("file") or v.get("risoluzione") != risoluzione:
            continue
        if v.get("anno") != anno or (v.get("uid") or "") != (uid or ""):
            continue
        b = v.get("bbox_wsen")
        if not (isinstance(b, (list, tuple)) and len(b) == 4 and MG.bbox_contiene(b, bb)) or not (Path(cartella) / v["file"]).exists():
            continue
        area = (b[2] - b[0]) * (b[3] - b[1])
        if migliore[0] is None or area < migliore[2]:
            migliore = (k, v, area)
    return migliore[0], migliore[1]


# ---------------------------------------------------------------- funzione principale
def _esito(stato, **kw):
    d = {"stato": stato, "path": None, "fonte": None, "risoluzione": None, "task_id": None, "dettaglio": "", "da_cache": False, "fonti_api": list(FONTI)}
    d.update(kw)
    if stato == "ispra":
        d["fonte"] = "consumo di suolo permanente 2024 (SNPA/ISPRA), non HRL Imperviousness"
    return d


def ottieni_impermeabilizzazione(zones, dati_dir, chiave_json, risoluzione="10m", timeout_min=TIMEOUT_MIN_PREDEFINITO, anno=ANNO, uid_dataset=None,
                                 ordine_bbox=ORDINE_BBOX_PREDEFINITO, intervallo_s=INTERVALLO_S, sessione=None, sleep=time.sleep, clock=time.monotonic,
                                 orologio=time.time, riscarica=False, bbox=None, base=API_BASE, margin_km=None):
    """HRL Imperviousness Density `anno` per le zone: stato 'copernicus' con `path` del GeoTIFF, oppure 'ispra' (fallback, con `dettaglio` ripulito).
    Non solleva eccezioni. Con il file gia in cache non fa nessuna richiesta (nemmeno il token); `riscarica` esiste solo per i test e per scelta esplicita."""
    chiave = None
    try:
        if risoluzione not in RISOLUZIONI:
            raise ErroreCLMS(f"risoluzione {risoluzione!r} non valida: usare 10m o 100m")
        if zones is None and bbox is None:
            raise ErroreCLMS("zone assenti")
        bb = tuple(bbox) if bbox is not None else bbox_zone(zones, margin_km)
        chiave_c = chiave_cache(anno, risoluzione, bb, uid_dataset)
        idx = leggi_indice(dati_dir)
        voce = idx.get(chiave_c) or {}
        f = voce.get("file")
        if f and not riscarica and (_cartella(dati_dir) / f).exists():
            return _esito("copernicus", path=str(_cartella(dati_dir) / f), risoluzione=risoluzione, task_id=voce.get("task_id"), da_cache=True,
                          fonte=voce.get("fonte"), dettaglio="file gia in cache locale: nessun nuovo download")
        if not riscarica:
            k2, v2 = cerca_in_cache_contenuta(idx, _cartella(dati_dir), anno, risoluzione, uid_dataset, bb)
            if v2 is not None:
                return _esito("copernicus", path=str(_cartella(dati_dir) / v2["file"]), risoluzione=risoluzione, task_id=v2.get("task_id"), da_cache=True,
                              fonte=v2.get("fonte"), dettaglio="file gia in cache locale che contiene l'area richiesta (margine di ricerca piu piccolo): nessun nuovo download")
        chiave = leggi_chiave(chiave_json)
        client = ClientCLMS(chiave, sessione=sessione, base=base, orologio=orologio)
        task = voce.get("task_id") if (voce.get("stato") == "richiesto" and not riscarica) else None
        titolo = voce.get("titolo")
        if not task:
            ds = trova_dataset(client, anno=anno, uid=uid_dataset)
            titolo = str(ds.get("title"))
            item = scegli_elemento(ds, risoluzione)
            task = richiedi_download(client, ds["UID"], item, bb, ordine=ordine_bbox)
            idx[chiave_c] = {"stato": "richiesto", "task_id": task, "titolo": titolo, "risoluzione": risoluzione, "anno": anno, "uid": uid_dataset or "", "bbox_wsen": list(bb), "ordine_bbox": ordine_bbox,
                             "richiesto_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            _scrivi_indice(dati_dir, idx)
        url = attendi(client, task, timeout_s=float(timeout_min) * 60, intervallo_s=intervallo_s, sleep=sleep, clock=clock)
        cart = _cartella(dati_dir)
        zp = scarica_file(client, url, cart / f"imd_{anno}_{risoluzione}_{chiave_c}.zip")
        tif = estrai_tif(zp, cart / f"imd_{anno}_{risoluzione}_{chiave_c}")
        cop, valida = controlla_raster(tif, bb)
        fonte = f"Copernicus Land Monitoring Service, {titolo or 'HRL Imperviousness Density ' + str(anno)} ({risoluzione}), via API di download CLMS"
        idx[chiave_c] = dict(idx.get(chiave_c) or {}, stato="scaricato", file=str(tif.relative_to(cart)), fonte=fonte, task_id=task, risoluzione=risoluzione,
                             copertura_area=round(cop, 3), frazione_valida=round(valida, 3), scaricato_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        _scrivi_indice(dati_dir, idx)
        try:
            zp.unlink()
        except OSError:
            pass
        return _esito("copernicus", path=str(tif), risoluzione=risoluzione, task_id=task, fonte=fonte, dettaglio=f"scaricato; copertura dell'area {cop:.0%}, pixel validi 0-100 {valida:.0%}")
    except TimeoutCLMS as ex:
        return _esito("ispra", dettaglio=pulisci(f"{ex}; la richiesta resta nell'indice e al prossimo avvio si riprende senza nuova richiesta", chiave), risoluzione=risoluzione, motivo="timeout")
    except ErroreCLMS as ex:
        return _esito("ispra", dettaglio=pulisci(ex, chiave), risoluzione=risoluzione, motivo="errore")
    except Exception as ex:
        return _esito("ispra", dettaglio=pulisci(f"{type(ex).__name__}: {ex}", chiave), risoluzione=risoluzione, motivo="errore")


def esito_file(path):
    """Esito per un GeoTIFF indicato dall'utente (IMPERVIOUS_TIF_PATH): nessun download."""
    return _esito("file", path=str(path), fonte=f"file indicato dall'utente: {path}", dettaglio="raster indicato in IMPERVIOUS_TIF_PATH")


def registra_stato(zones, esito):
    """Riporta lo stato in zones.attrs['impermeabilizzazione_stato'] (letto dal report: provenienza e limiti). Ritorna zones."""
    if zones is not None and hasattr(zones, "attrs"):
        zones.attrs["impermeabilizzazione_stato"] = {k: esito.get(k) for k in ("stato", "fonte", "risoluzione", "dettaglio", "task_id", "da_cache")}
    return zones


def riga_stato(esito):
    """Testo breve per il notebook (nessun segreto)."""
    if esito["stato"] == "file":
        return f"Impermeabilizzazione: {esito['fonte']}."
    if esito["stato"] == "copernicus":
        return f"Impermeabilizzazione: Copernicus HRL Imperviousness Density {ANNO} a {esito['risoluzione']} ({esito['dettaglio']})."
    return f"Impermeabilizzazione: ripiego ISPRA (consumo di suolo 2024, proxy). Motivo: {esito['dettaglio']}"
