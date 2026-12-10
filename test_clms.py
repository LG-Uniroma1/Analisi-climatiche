# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_clms con risposte simulate: token, ricerca, richiesta, attesa, scadenza del token, errore con ripiego ISPRA, cache senza riscarico.
Nessuna rete e nessuna credenziale reale: la chiave RSA e generata qui e serve solo ai test."""
import base64
import io
import json
import zipfile

import numpy as np
import pytest

import edh_clms as C

pytest.importorskip("cryptography")
rasterio = pytest.importorskip("rasterio")

UID = "uid-imd-2024"
ID10, ID100 = "id-10m", "id-100m"
TOKEN1, TOKEN2 = "tok-" + "a" * 40, "tok-" + "b" * 40
BBOX = (7.60, 45.00, 7.75, 45.12)    # ovest, sud, est, nord


def _chiave(tmp=None):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    pk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    return pk.public_key(), {"client_id": "client-segreto-123456", "key_id": "key-segreta-654321", "user_id": "utente-riservato-99", "title": "k",
                              "private_key": pem, "token_uri": "https://land.copernicus.eu/@@oauth2-token", "issued": "2026-01-01", "ip_range": ""}


PUB, CHIAVE = _chiave()
CHIAVE_JSON = json.dumps(CHIAVE)


def _tif_bytes(bbox=BBOX, valori=None):
    w, s, e, n = bbox
    a = np.full((12, 15), 50, dtype="uint8") if valori is None else valori
    tr = rasterio.transform.from_bounds(w, s, e, n, a.shape[1], a.shape[0])
    mem = io.BytesIO()
    with rasterio.MemoryFile() as mf:
        with mf.open(driver="GTiff", height=a.shape[0], width=a.shape[1], count=1, dtype="uint8", crs="EPSG:4326", transform=tr) as d:
            d.write(a, 1)
        mem.write(mf.read())
    return mem.getvalue()


def _zip_bytes(tif):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Results/IMD_2024_010m.tif", tif)
    return b.getvalue()


class Risp:
    def __init__(self, codice=200, corpo=None, testo=None, contenuto=b""):
        self.status_code, self._c, self.text, self.contenuto = codice, corpo, (testo if testo is not None else json.dumps(corpo)), contenuto

    def json(self):
        if self._c is None:
            raise ValueError("no json")
        return self._c

    def iter_content(self, n):
        yield self.contenuto


class Sessione:
    """Server CLMS simulato. `attese` = numero di risposte In_progress prima di Finished_ok."""

    def __init__(self, attese=2, tif=None, scaduto_alla_prima=False, items=None, post_errore=None, fallisce_token=False):
        self.chiamate, self.attese, self.zip = [], attese, _zip_bytes(tif or _tif_bytes())
        self.scaduto = scaduto_alla_prima
        self.token_n = 0
        self.items = items
        self.post_errore = post_errore
        self.fallisce_token = fallisce_token
        self.polls = 0
        self.post_corpi = []

    def _dataset(self, uid, titolo, anno_in_titolo=True):
        return {"UID": uid, "title": titolo, "dataset_download_information": {"items": [
            {"@id": ID10, "collection": "10m", "full_format": "Geotiff", "name": "RASTER"},
            {"@id": ID100, "collection": "100m", "full_format": "Geotiff", "name": "RASTER"},
            {"@id": "x", "collection": "10m", "full_format": "Geotiff", "name": "VECTOR"}]}}

    def post(self, url, headers=None, data=None, timeout=None):
        assert "Authorization" not in (headers or {}), "il token endpoint non deve ricevere Authorization"
        assert headers["Content-Type"] == "application/x-www-form-urlencoded"
        assert data["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
        self.chiamate.append(("TOKEN", url, data["assertion"]))
        if self.fallisce_token:
            return Risp(400, None, testo="invalid_grant assertion=" + data["assertion"])
        self.token_n += 1
        return Risp(200, {"access_token": TOKEN1 if self.token_n == 1 else TOKEN2, "expires_in": 3600, "token_type": "Bearer"})

    def request(self, metodo, url, headers=None, json=None, timeout=None, **kw):
        self.chiamate.append((metodo, url, headers.get("Authorization")))
        if self.scaduto:
            self.scaduto = False
            return Risp(401, {"message": "Access token expired"})
        if "@search?" in url and "portal_type=DataSet" in url:
            if "&b_start=" not in url:
                return Risp(200, {"items": self.items or [self._dataset("altro", "Imperviousness Density 2018 (raster 10 m and 100 m)"),
                                                           self._dataset("alt2", "Imperviousness Density Change 2018-2021")],
                                  "batching": {"next": "https://land.copernicus.eu/api/@search?portal_type=DataSet&b_start=100"}})
            return Risp(200, {"items": [self._dataset(UID, "Imperviousness Density 2024 (raster 10 m and 100 m), Europe")]})
        if url.endswith("@datarequest_post"):
            self.post_corpi.append(json)
            if self.post_errore:
                return Risp(201, {"ErrorTaskIds": [{"x": self.post_errore}], "TaskIds": []})
            return Risp(201, {"ErrorTaskIds": [], "TaskIds": [{"TaskID": "84198091046"}]})
        if "@datarequest_search?status=Finished_ok" in url:
            self.polls += 1
            if self.polls > self.attese:
                return Risp(200, {"84198091046": {"Status": "Finished_ok", "DownloadURL": "https://copernicus-fme.eea.europa.eu/clmsdatadownload/results/4050.zip"}})
            return Risp(200, {})
        if "@datarequest_search?status=In_progress" in url:
            return Risp(200, {"84198091046": {"Status": "In_progress"}})
        raise AssertionError(url)

    def get(self, url, stream=False, timeout=None, headers=None):
        assert "Authorization" not in (headers or {})
        self.chiamate.append(("GET-FILE", url, None))
        return Risp(200, None, contenuto=self.zip)


def _zone():
    import geopandas as gpd
    from shapely.geometry import box
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(7.62, 45.02, 7.68, 45.08), box(7.68, 45.02, 7.72, 45.08)], crs=4326)


def _vai(tmp_path, ses, **kw):
    kw.setdefault("sleep", lambda s: None)
    return C.ottieni_impermeabilizzazione(_zone(), tmp_path, CHIAVE_JSON, sessione=ses, **kw)


# ---------------------------------------------------------------- chiave, JWT, token
def test_jwt_rs256_firmato_con_claim_attesi():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    j = C.crea_jwt(CHIAVE, ora=1_800_000_000)
    h, p, s = j.split(".")
    dec = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
    assert json.loads(dec(h)) == {"typ": "JWT", "alg": "RS256"}
    c = json.loads(dec(p))
    assert c == {"iss": CHIAVE["client_id"], "sub": CHIAVE["user_id"], "aud": CHIAVE["token_uri"], "iat": 1_800_000_000, "exp": 1_800_003_600}
    PUB.verify(dec(s), f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())    # solleva se la firma non e valida
    assert json.loads(dec(C.crea_jwt(CHIAVE, ora=10, durata_s=99999).split(".")[1]))["exp"] == 10 + 3600     # al massimo 1 ora


def test_chiave_non_valida_non_espone_il_contenuto():
    for brutto in ("", "   ", "non json " + CHIAVE["private_key"][:60], "[1, 2]", json.dumps({"client_id": "c"})):
        with pytest.raises(C.ErroreCLMS) as e:
            C.leggi_chiave(brutto)
        assert CHIAVE["private_key"][:30] not in str(e.value) and "BEGIN" not in str(e.value)
    with pytest.raises(C.ErroreCLMS) as e:
        C.crea_jwt(dict(CHIAVE, private_key="-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----"))
    assert "BEGIN" not in str(e.value) and "AAAA" not in str(e.value)


def test_pulisci_toglie_chiave_identificativi_jwt_e_token():
    jwt = C.crea_jwt(CHIAVE)
    t = f"errore {CHIAVE['client_id']} {CHIAVE['key_id']} {jwt} Bearer {TOKEN1} assertion={jwt} {CHIAVE['private_key']}"
    out = C.pulisci(t, CHIAVE, extra=(TOKEN1,))
    for segreto in (CHIAVE["client_id"], CHIAVE["key_id"], jwt, TOKEN1, "BEGIN PRIVATE KEY", CHIAVE["private_key"].split("\n")[1]):
        assert segreto not in out


# ---------------------------------------------------------------- flusso completo
def test_flusso_completo_copernicus_e_cache_senza_riscarico(tmp_path):
    ses = Sessione(attese=2)
    r = _vai(tmp_path, ses)
    assert r["stato"] == "copernicus" and r["da_cache"] is False and r["risoluzione"] == "10m" and r["task_id"] == "84198091046"
    assert r["path"].endswith(".tif") and "Imperviousness Density 2024" in r["fonte"]
    # token: una sola richiesta, senza Authorization; poi Authorization Bearer su ogni chiamata API; file senza Authorization
    assert [c[0] for c in ses.chiamate].count("TOKEN") == 1
    assert all(c[2] == f"Bearer {TOKEN1}" for c in ses.chiamate if c[0] in ("GET", "POST") and "land.copernicus.eu/api" in c[1])
    # ricerca a gruppi (batching.next), poi richiesta con DatasetID, id dell'elemento 10m, BoundingBox, GeoTIFF
    assert sum("@search?" in c[1] for c in ses.chiamate) == 2
    corpo = ses.post_corpi[0]["Datasets"][0]
    assert corpo["DatasetID"] == UID and corpo["DatasetDownloadInformationID"] == ID10 and corpo["OutputFormat"] == "Geotiff" and corpo["OutputGCS"] == "EPSG:4326"
    w, s, e, n = C.bbox_zone(_zone())
    assert corpo["BoundingBox"] == [w, n, e, s]
    assert ses.polls == 3
    # indice
    idx = C.leggi_indice(tmp_path)
    assert len(idx) == 1 and list(idx.values())[0]["stato"] == "scaricato" and list(idx.values())[0]["copertura_area"] >= 0.5
    # secondo avvio: nessuna chiamata, nemmeno il token
    ses2 = Sessione()
    r2 = _vai(tmp_path, ses2)
    assert r2["stato"] == "copernicus" and r2["da_cache"] is True and r2["path"] == r["path"] and ses2.chiamate == []


def test_risoluzione_100m_usa_l_altro_elemento(tmp_path):
    ses = Sessione(attese=0)
    r = _vai(tmp_path, ses, risoluzione="100m")
    assert r["stato"] == "copernicus" and r["risoluzione"] == "100m"
    assert ses.post_corpi[0]["Datasets"][0]["DatasetDownloadInformationID"] == ID100
    r = _vai(tmp_path / "b", Sessione(), risoluzione="30m")
    assert r["stato"] == "ispra" and "10m o 100m" in r["dettaglio"]


def test_ordine_bbox_e_scelta_dataset():
    assert C.bbox_api((1, 2, 3, 4), "WNES") == [1, 4, 3, 2] and C.bbox_api((1, 2, 3, 4), "NESW") == [4, 3, 2, 1]
    with pytest.raises(C.ErroreCLMS):
        C.bbox_api((1, 2, 3, 4), "XXXX")
    el = [{"UID": "a", "title": "Imperviousness Density 2024"}, {"UID": "b", "title": "Imperviousness Density Change 2021-2024"},
          {"UID": "c", "title": "Imperviousness Built-up 2024"}, {"UID": "d", "title": "Imperviousness Density 2021"}]
    assert C.trova_dataset(None, elementi=el)["UID"] == "a"
    assert C.trova_dataset(None, uid="d", elementi=el)["UID"] == "d"
    with pytest.raises(C.ErroreCLMS):
        C.trova_dataset(None, anno=2030, elementi=el)
    with pytest.raises(C.ErroreCLMS):
        C.trova_dataset(None, elementi=el + [{"UID": "e", "title": "High Resolution Layer Imperviousness Density 2024"}])
    with pytest.raises(C.ErroreCLMS):
        C.scegli_elemento({"dataset_download_information": {"items": [{"@id": "q", "collection": "10m", "full_format": "Shapefile", "name": "RASTER"}]}}, "10m")


# ---------------------------------------------------------------- scadenza del token
def test_token_scaduto_si_rigenera_e_la_richiesta_si_ripete(tmp_path):
    ses = Sessione(attese=0, scaduto_alla_prima=True)
    r = _vai(tmp_path, ses)
    assert r["stato"] == "copernicus"
    assert [c[0] for c in ses.chiamate].count("TOKEN") == 2
    api = [c for c in ses.chiamate if c[0] == "GET" and "@search?" in c[1]]
    assert api[0][2] == f"Bearer {TOKEN1}" and api[1][2] == f"Bearer {TOKEN2}"      # stessa richiesta, nuovo token


def test_token_rinnovato_prima_della_scadenza_per_orologio(tmp_path):
    ora = [1000.0]
    ses = Sessione(attese=0)
    cl = C.ClientCLMS(CHIAVE_JSON, sessione=ses, orologio=lambda: ora[0])
    cl.json("GET", "@datarequest_search?status=In_progress")
    ora[0] += 4000
    cl.json("GET", "@datarequest_search?status=In_progress")
    assert cl.n_token == 2


# ---------------------------------------------------------------- attesa e scadenza
def test_timeout_dichiarato_ripiega_su_ispra_e_poi_riprende_senza_nuova_richiesta(tmp_path):
    ses = Sessione(attese=10 ** 6)
    t = [0.0]
    r = _vai(tmp_path, ses, timeout_min=1, intervallo_s=20, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
    assert r["stato"] == "ispra" and r["motivo"] == "timeout" and "timeout dichiarato di 1 minuti" in r["dettaglio"] and "84198091046" in r["dettaglio"]
    assert len(ses.post_corpi) == 1
    idx = list(C.leggi_indice(tmp_path).values())[0]
    assert idx["stato"] == "richiesto" and idx["task_id"] == "84198091046"
    # nuovo avvio: il task e pronto, nessun secondo POST
    ses2 = Sessione(attese=0)
    r2 = _vai(tmp_path, ses2)
    assert r2["stato"] == "copernicus" and ses2.post_corpi == []


def test_richiesta_sparita_lato_clms_e_errore_non_attesa_infinita(tmp_path):
    ses = Sessione(attese=0)
    ses.request_orig = ses.request

    def req(metodo, url, **kw):
        if "@datarequest_search" in url:
            ses.chiamate.append((metodo, url, kw["headers"].get("Authorization")))
            return Risp(200, {})
        return ses.request_orig(metodo, url, **kw)
    ses.request = req
    r = _vai(tmp_path, ses)
    assert r["stato"] == "ispra" and "errore o annullata" in r["dettaglio"]


# ---------------------------------------------------------------- errori e ripiego
def test_errore_clms_ripiega_su_ispra_senza_segreti(tmp_path):
    for ses in (Sessione(post_errore="dataset non disponibile " + CHIAVE["client_id"]), Sessione(fallisce_token=True)):
        r = _vai(tmp_path, ses)
        assert r["stato"] == "ispra" and r["path"] is None and "ISPRA" in r["fonte"]
        testo = json.dumps(r)
        for segreto in (CHIAVE["client_id"], CHIAVE["key_id"], CHIAVE["user_id"], "BEGIN PRIVATE KEY", "eyJ", TOKEN1):
            assert segreto not in testo
    assert C.leggi_indice(tmp_path) == {} or all(v.get("stato") != "scaricato" for v in C.leggi_indice(tmp_path).values())


def test_eccezione_di_rete_con_chiave_nel_messaggio_e_ripulita(tmp_path):
    class Rotta(Sessione):
        def post(self, *a, **k):
            raise ConnectionError("fallito con " + CHIAVE["private_key"] + CHIAVE["client_id"])
    r = _vai(tmp_path, Rotta())
    assert r["stato"] == "ispra" and r["dettaglio"]
    assert CHIAVE["client_id"] not in r["dettaglio"] and "PRIVATE KEY" not in r["dettaglio"]


def test_secret_assente_o_non_json_ripiega_su_ispra(tmp_path):
    for k in (None, "", "{non json"):
        r = C.ottieni_impermeabilizzazione(_zone(), tmp_path, k, sessione=Sessione())
        assert r["stato"] == "ispra" and C.NOME_SECRET in r["dettaglio"]
    assert "non e un JSON valido" in C.ottieni_impermeabilizzazione(_zone(), tmp_path, "{non json")["dettaglio"]


def test_raster_che_non_copre_l_area_o_non_e_imperviousness_ripiega(tmp_path):
    lontano = _tif_bytes(bbox=(12.0, 41.0, 12.2, 41.2))
    r = _vai(tmp_path / "a", Sessione(attese=0, tif=lontano))
    assert r["stato"] == "ispra" and "ordine delle coordinate" in r["dettaglio"]
    brutto = _tif_bytes(valori=np.full((12, 15), 7, dtype="uint8") + 150)   # 157: fuori dai codici attesi
    r = _vai(tmp_path / "b", Sessione(attese=0, tif=brutto))
    assert r["stato"] == "ispra" and "fuori dai codici" in r["dettaglio"]


def test_download_con_zip_non_valido(tmp_path):
    ses = Sessione(attese=0)
    ses.zip = b"non uno zip"
    r = _vai(tmp_path, ses)
    assert r["stato"] == "ispra" and "zip" in r["dettaglio"]
    assert not list((tmp_path / "clms").glob("*.part"))


# ---------------------------------------------------------------- ritaglio e media zonale 0-100
def test_media_zonale_0_100_con_codici_non_validi_esclusi(tmp_path):
    import xarray as xr
    import edh_socio as SO
    a = np.full((12, 15), 40, dtype="uint8")
    a[:, 10:] = 80          # est: 80
    a[5, 2:5] = 254         # pixel non classificabili dentro la zona A
    a[6, 6:8] = 255         # pixel fuori area dentro la zona A
    r = _vai(tmp_path, Sessione(attese=0, tif=_tif_bytes(valori=a)))
    assert r["stato"] == "copernicus"
    with rasterio.open(r["path"]) as d:
        arr = d.read(1).astype(float)
        tr = d.transform
        xs = tr.c + tr.a * (np.arange(d.width) + 0.5)
        ys = tr.f + tr.e * (np.arange(d.height) + 0.5)
    da = xr.DataArray(arr, dims=("y", "x"), coords={"y": ys, "x": xs})
    z = _zone()
    m = SO.raster_zonal_mean(da, z, 4326, valid_range=(0, 100), min_valid=0.5)
    assert m["media"].between(0, 100).all() and m.loc["A", "media"] == pytest.approx(40, abs=1e-6)     # 254 e 255 non entrano nella media
    assert m.loc["B", "media"] > m.loc["A", "media"]                   # la zona a est contiene i pixel a 80
    assert m.loc["A", "valid_frac"] < 1.0                               # i codici 254 e 255 sono stati scartati


# ---------------------------------------------------------------- stato nel report
def test_registra_stato_e_riga_per_il_notebook():
    z = _zone()
    e = C._esito("ispra", dettaglio="errore di prova")
    C.registra_stato(z, e)
    assert z.attrs["impermeabilizzazione_stato"]["stato"] == "ispra"
    assert "ripiego ISPRA" in C.riga_stato(e) and "errore di prova" in C.riga_stato(e)
    ok = C._esito("copernicus", risoluzione="10m", dettaglio="scaricato")
    assert "Copernicus HRL Imperviousness Density 2024 a 10m" in C.riga_stato(ok)
