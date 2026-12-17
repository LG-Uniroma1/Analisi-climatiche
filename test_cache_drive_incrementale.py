# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Copia incrementale su Drive durante il lavoro (CACHE_SU_DRIVE): thread di sfondo, interruzione a meta (processo ucciso), ripristino prima del piano,
radiazione standard, DATI_DIR e servizi a quota, errori e montaggio fallito. Drive simulato con cartelle locali e un modulo google.colab finto."""
import os
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest

import edh_cache as C
import edh_cache_drive as D
import edh_cache_indice as IX
import edh_climate as E
from test_cache_indice import VARS, Rete, area, ext, mk, mk_std


@pytest.fixture
def colab(monkeypatch, tmp_path):
    mnt = tmp_path / "mnt"
    chiamate = []

    def mount(path, **k):
        chiamate.append(path)
        (Path(path) / "MyDrive").mkdir(parents=True, exist_ok=True)
    drive = types.SimpleNamespace(mount=mount)
    gc = types.ModuleType("google.colab")
    gc.drive = drive
    g = types.ModuleType("google")
    g.colab = gc
    monkeypatch.setitem(sys.modules, "google", g)
    monkeypatch.setitem(sys.modules, "google.colab", gc)
    monkeypatch.setitem(sys.modules, "google.colab.drive", drive)
    monkeypatch.setattr(D, "MONTAGGIO", str(mnt))
    monkeypatch.setattr(D, "ATTESA_FINE_S", 20.0)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    monkeypatch.setattr(D, "INTERVALLO_SCANSIONE_S", 0.2)
    salvato = (D.CON_DATI, D.DATI_DIR, D.CARTELLA, D.DATI_MAX_FILE_MB, D.DATI_MAX_TOT_MB)
    D.configura(False)
    yield mnt, chiamate
    D.configura(False)
    D.ferma(2)
    D._azzera_stato()
    D.CON_DATI, D.DATI_DIR, D.CARTELLA, D.DATI_MAX_FILE_MB, D.DATI_MAX_TOT_MB = salvato


@pytest.fixture
def amb(monkeypatch, tmp_path):
    C.apply()
    C.reset_stats()
    monkeypatch.setattr(C, "_sleep", lambda s: None)
    monkeypatch.setattr(C, "RISCARICA", False)
    IX._INDICI.clear()
    yield Rete(monkeypatch), tmp_path / "cache"
    C.restore()
    IX._INDICI.clear()


def _su_drive(radice):
    """{percorso relativo: byte} di quanto c'e su Drive sotto `radice`: file singoli e membri degli archivi tar (cartelle _archivi), senza temporanei."""
    import tarfile
    out = {}
    radice = Path(radice)
    for f in radice.rglob("*"):
        if not f.is_file() or f.name.startswith("."):
            continue
        if f.parent.name == D.ARCHIVI_DIR and f.suffix == ".tar":
            base = f.parent.parent
            with tarfile.open(f) as tf:
                for m in tf:
                    out[str((base / m.name).relative_to(radice))] = m.size
        else:
            out[str(f.relative_to(radice))] = f.stat().st_size
    return out


def _scrivi(p, n=1000, byte=b"x"):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(byte * n)
    return p


def _drive(mnt, nome="edh_cache_clima"):
    return mnt / "MyDrive" / nome


# ------------------------------------------------------------------ non rallenta e copia dopo ogni file
def test_notifica_non_aspetta_e_la_copia_avviene_in_sfondo(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache = tmp_path / "loc"
    D.configura(True, "c")
    D.avvia(str(cache), stampa=False)
    orig = shutil.copyfile
    monkeypatch.setattr(D.shutil, "copyfile", lambda a, b: (time.sleep(0.15), orig(a, b))[1])
    files = [_scrivi(cache / "anni" / "historical_fine" / f"{y}.nc", 500 + y) for y in range(1990, 1996)]
    t0 = time.monotonic()
    assert all(D.notifica(f) for f in files)
    assert time.monotonic() - t0 < 0.3                                    # 6 file x 0.15 s = 0.9 s di copia: la richiesta non li aspetta
    assert D.attendi(20) == 0
    nc = sorted((_drive(mnt, "c") / "anni" / "historical_fine").glob("*.nc"))
    assert [f.stat().st_size for f in nc] == [500 + y for y in range(1990, 1996)]
    assert D.stato()["copiati"] == 6 and not list(_drive(mnt, "c").rglob(".*tmp*"))


def test_estrazione_copia_ogni_anno_appena_scritto(amb, colab, monkeypatch):
    rete, cache = amb
    mnt, _ = colab
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    visti = []
    orig = D.notifica
    monkeypatch.setattr(D, "notifica", lambda p: (visti.append(Path(p).name), orig(p))[1])
    ext(cache, mk(1990, 1993), start="1990-01-01", end="1993-12-31")
    assert len([n for n in visti if re.match(r"199\d_", n)]) == 4         # un avviso per anno, poi la statica
    assert any(n.startswith("static_") for n in visti)
    assert len(list(_drive(mnt).rglob("*.nc"))) == 5


# ------------------------------------------------------------------ mai due copie dello stesso file
def test_mai_due_copie_contemporanee_dello_stesso_file(colab, tmp_path, monkeypatch):
    src, dst = _scrivi(tmp_path / "a.nc", 100), tmp_path / "d" / "a.nc"
    attive, massimo, lock = [0], [0], threading.Lock()
    orig = shutil.copyfile

    def lenta(a, b):
        with lock:
            attive[0] += 1
            massimo[0] = max(massimo[0], attive[0])
        time.sleep(0.3)
        orig(a, b)
        with lock:
            attive[0] -= 1
    monkeypatch.setattr(D.shutil, "copyfile", lenta)
    esiti = []
    ts = [threading.Thread(target=lambda: esiti.append(D._copia_esito(src, dst))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(esiti) == ["occupato"] * 3 + ["ok"] and massimo[0] == 1 and dst.read_bytes() == src.read_bytes()


def test_notifica_dello_stesso_file_due_volte_mette_in_coda_una_volta(colab, tmp_path, monkeypatch):
    cache = tmp_path / "loc"
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    orig = shutil.copyfile
    monkeypatch.setattr(D.shutil, "copyfile", lambda a, b: (time.sleep(0.3), orig(a, b))[1])
    f = _scrivi(cache / "anni" / "x" / "1990.nc")
    assert D.notifica(f) is True and D.notifica(f) is False
    D.attendi(10)
    assert D.stato()["copiati"] == 1


# ------------------------------------------------------------------ interruzione a meta: processo ucciso durante la copia
SCRIPT = textwrap.dedent('''
    import sys, time, types, shutil
    from pathlib import Path
    sys.path.insert(0, sys.argv[1])
    mnt, loc, marker = sys.argv[2], sys.argv[3], sys.argv[4]
    import edh_cache_drive as D
    def mount(path, **k):
        (Path(path) / "MyDrive").mkdir(parents=True, exist_ok=True)
    gc = types.ModuleType("google.colab"); gc.drive = types.SimpleNamespace(mount=mount)
    g = types.ModuleType("google"); g.colab = gc
    sys.modules["google"] = g; sys.modules["google.colab"] = gc
    D.MONTAGGIO = mnt; D.ETA_MIN_S = 0.0; D.LAVORATORI = 1
    D.configura(True, "c")
    D.avvia(loc, stampa=False)
    orig = shutil.copyfile
    def a_meta(a, b):
        if str(a).endswith("1991.nc"):                    # il secondo file: scrive meta' e poi il runtime si ferma
            data = Path(a).read_bytes()
            Path(b).write_bytes(data[: len(data) // 2])
            Path(marker).write_text("meta")
            time.sleep(60)
        return orig(a, b)
    shutil.copyfile = a_meta
    for y in (1990, 1991, 1992):
        f = Path(loc) / "anni" / "h" / f"{y}.nc"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(bytes([y % 256]) * 2000)
        D.notifica(f)
        time.sleep(0.3)
    time.sleep(60)
''')


def test_runtime_fermato_a_meta_copia_i_file_completi_vanno_in_drive_il_parziale_no(colab, tmp_path):
    mnt, _ = colab
    marker = tmp_path / "marker"
    loc = tmp_path / "loc_vecchio"
    p = subprocess.Popen([sys.executable, "-c", SCRIPT, str(Path(__file__).parent), str(mnt), str(loc), str(marker)])
    try:
        for _ in range(200):
            if marker.exists():
                break
            time.sleep(0.1)
        assert marker.exists(), "il processo di prova non e arrivato a meta copia"
        p.kill()                                                           # SIGKILL: nessun finally, nessun pulizia (come un runtime ricreato)
        p.wait(timeout=10)
    finally:
        if p.poll() is None:
            p.kill()
    dd = _drive(mnt, "c")
    assert (dd / "anni" / "h" / "1990.nc").stat().st_size == 2000          # completato prima dell'interruzione
    assert not (dd / "anni" / "h" / "1991.nc").exists()                    # il parziale ha solo un nome temporaneo
    assert list(dd.rglob(".1991.nc.*.tmp"))
    # runtime nuovo: disco locale vuoto, stesso Drive
    nuovo = tmp_path / "loc_nuovo"
    D.configura(True, "c")
    D.TMP_ORFANI_ETA_S = 0.0
    try:
        r = D.avvia(str(nuovo), stampa=False)
    finally:
        D.TMP_ORFANI_ETA_S = 600.0
    assert r["attivo"] and r["ripristinati"] == 1
    assert [f.name for f in (nuovo / "anni" / "h").glob("*.nc")] == ["1990.nc"]
    assert not list(dd.rglob(".*tmp*"))                                     # il residuo si toglie
    # il lavoro riprende: gli anni mancanti si copiano di nuovo
    for y in (1991, 1992):
        D.notifica(_scrivi(nuovo / "anni" / "h" / f"{y}.nc", 2000))
    assert D.attendi(10) == 0 and sorted(f.name for f in (dd / "anni" / "h").glob("*.nc")) == ["1990.nc", "1991.nc", "1992.nc"]


def test_origine_cambiata_durante_la_copia_non_lascia_una_copia_incoerente(tmp_path, monkeypatch):
    src, dst = _scrivi(tmp_path / "a.nc", 1000), tmp_path / "d" / "a.nc"
    orig = shutil.copyfile

    def cambia(a, b):
        orig(a, b)
        Path(a).write_bytes(b"y" * 1500)                                    # l'origine cresce mentre si copia
    monkeypatch.setattr(D.shutil, "copyfile", cambia)
    assert D._copia_esito(src, dst) == "errore" and not dst.exists() and not list(dst.parent.glob(".*"))


# ------------------------------------------------------------------ ripristino PRIMA del piano, con messaggio
def test_ripristino_prima_del_piano_senza_rete_e_con_messaggio(amb, colab, capsys):
    rete, cache = amb
    mnt, _ = colab
    ds = mk(1990, 1992)
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    a, _, _ = ext(cache, ds, start="1990-01-01", end="1992-12-31")
    D.salva(str(cache), stampa=False)
    # runtime nuovo: disco vuoto, stato del modulo vuoto, la cella 2 NON e stata rieseguita (nessun avvia): ci pensa il piano
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(cache)
    IX._INDICI.clear()
    rete.reset()
    D.configura(True)
    capsys.readouterr()
    b, _, _ = E.extract("historical", area(), variables=VARS, start="1990-01-01", end="1992-12-31", mode="timeseries", cache_dir=str(cache), ds=ds)
    out = capsys.readouterr().out
    m = re.search(r"ripristinati (\d+) file da Drive", out)
    assert m and int(m.group(1)) == 4
    assert out.index("ripristinati") < out.index("da cache")               # prima del piano della cache
    assert rete.chiamate == []
    for v in VARS:
        assert np.array_equal(a[v].values, b[v].values)


def test_piano_di_sola_lettura_ripristina_prima_di_leggere_l_indice(amb, colab):
    rete, cache = amb
    ds = mk(1990, 1991)
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    ext(cache, ds, start="1990-01-01", end="1991-12-31")
    D.salva(str(cache), stampa=False)
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(cache)
    IX._INDICI.clear()
    D.configura(True)
    p = C.piano("historical", area(), VARS, "1990-01-01", "1991-12-31", "timeseries", str(cache))
    assert p["anni_da_scaricare"] == 0 and p["anni_cache"] == 2


# ------------------------------------------------------------------ radiazione standard, ERA5 per la radiazione, serie per punto, quota_serie
def test_radiazione_standard_e_cartelle_storiche_si_specchiano_e_si_ripristinano(amb, colab):
    rete, cache = amb
    mnt, _ = colab
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    g = area(10.15, 40.15, 10.35, 40.35)
    E.extract("historical", g, variables=["ssrd", "strd"], start="1990-01-01", end="1991-12-31", mode="standard", cache_dir=str(cache / "std"), ds=mk_std(), stampa=False)
    E.extract("historical", g, variables=["ssrd"], start="1990-01-01", end="1990-12-31", mode="standard", cache_dir=str(cache / "era5rad"), ds=mk_std(), stampa=False)
    _scrivi(cache / "std" / "anni" / "historical_standard" / "1985_a.nc")                  # struttura storica con std/ separata
    _scrivi(cache / "era5rad" / "anni" / "ERA5_era5" / "1985_b.nc")
    _scrivi(cache / "chiave_punti" / "1990.nc")
    _scrivi(cache / "quota_serie" / "abc" / "1990.json", 50)
    _scrivi(cache / "indice_cache.json", 50)
    _scrivi(cache / "_viste" / "v" / "1990.nc")
    _scrivi(cache / "_quarantena" / "q.nc")
    D.salva(str(cache), stampa=False)
    dd = _drive(mnt)
    rel = sorted(_su_drive(dd))
    assert any(r.startswith("anni/historical_standard") or "standard" in r for r in rel)
    assert "std/anni/historical_standard/1985_a.nc" in rel and "era5rad/anni/ERA5_era5/1985_b.nc" in rel
    assert "chiave_punti/1990.nc" in rel and "quota_serie/abc/1990.json" in rel
    assert not [r for r in rel if "indice_cache" in r or "_viste" in r or "_quarantena" in r]
    assert [f.name for f in (dd / "_archivi").glob("*.tar")] == ["quota_serie.000001.tar"]      # i JSON piccoli di quota_serie: un archivio, non un file per coppia
    shutil.rmtree(cache)
    IX._INDICI.clear()
    rete.reset()
    D.avvia(str(cache), stampa=False)
    assert (cache / "std" / "anni" / "historical_standard" / "1985_a.nc").exists() and (cache / "era5rad" / "anni" / "ERA5_era5" / "1985_b.nc").exists()
    assert (cache / "chiave_punti" / "1990.nc").exists() and (cache / "quota_serie" / "abc" / "1990.json").exists()
    E.extract("historical", g, variables=["ssrd", "strd"], start="1990-01-01", end="1991-12-31", mode="standard", cache_dir=str(cache / "std"), ds=mk_std(), stampa=False)
    assert rete.chiamate == []                                              # la radiazione standard torna da Drive, nessun download


# ------------------------------------------------------------------ DATI_DIR e servizi a quota
def test_dati_dir_servizi_a_quota_si_specchiano_con_limiti_e_senza_temporanei(colab, tmp_path):
    mnt, _ = colab
    cache, dati = tmp_path / "loc", tmp_path / "dati_aperti"
    D.configura(True, "c", True, str(dati))
    for rel, n in (("servizi/cdse/quota_2026-12.json", 80), ("servizi/sentinel/serie_1.json", 300), ("servizi/cams/punto_1.nc", 4000), ("osm/tessera_1.parquet", 700),
                   ("servizi/cdse/.quota.1.abc.tmp", 10), ("osm/.x.9.part", 10), ("servizi/_quarantena/q.bin", 10), ("grande.tif", 3_000_000)):
        _scrivi(dati / rel, n)
    D.DATI_MAX_FILE_MB = 1.0
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    assert D.attendi(20) == 0
    dd = _drive(mnt, "c") / "dati"
    rel = sorted(_su_drive(dd))
    assert rel == ["osm/tessera_1.parquet", "servizi/cams/punto_1.nc", "servizi/cdse/quota_2026-12.json", "servizi/sentinel/serie_1.json"]
    assert sorted(f.name for f in dd.rglob("*.tar")) == ["osm.000001.tar", "servizi.000001.tar"]       # i piccoli in un archivio per sezione
    assert D.stato()["saltati"] == 1 and "non copiati" in D.dichiara(str(cache), stampa=False)


def test_limite_totale_dei_dati(colab, tmp_path):
    mnt, _ = colab
    cache, dati = tmp_path / "loc", tmp_path / "dati"
    D.configura(True, "c", True, str(dati))
    for i in range(5):
        _scrivi(dati / "osm" / f"t{i}.bin", 400_000)
    D.DATI_MAX_TOT_MB = 1.0
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    n = len([r for r in _su_drive(_drive(mnt, "c") / "dati") if r.endswith(".bin")])
    assert n == 2 and D.stato()["saltati"] == 3


def test_contatore_di_quota_si_riaggiorna_e_si_ripristina_in_un_runtime_nuovo(colab, tmp_path):
    mnt, _ = colab
    cache, dati = tmp_path / "loc", tmp_path / "dati"
    D.configura(True, "c", True, str(dati))
    q = _scrivi(dati / "servizi" / "cdse" / "quota_2026-12.json", 40, b"1")
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    q.write_bytes(b"2" * 44)                                               # il contatore di PU cresce
    os.utime(q, (time.time() + 30, time.time() + 30))
    D.salva(str(cache), stampa=False)
    assert _su_drive(_drive(mnt, "c") / "dati")["servizi/cdse/quota_2026-12.json"] == 44
    # runtime nuovo
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(dati)
    D.configura(True, "c", True, str(dati))
    D.avvia(str(cache), stampa=False)
    assert q.read_bytes() == b"2" * 44
    q.write_bytes(b"3" * 10)                                               # il locale e vivo: un nuovo avvio non lo sovrascrive con il vecchio di Drive
    D.avvia(str(cache), stampa=False)
    assert q.read_bytes() == b"3" * 10


def test_dati_spenti_con_cache_drive_dati_false(colab, tmp_path):
    mnt, _ = colab
    cache, dati = tmp_path / "loc", tmp_path / "dati"
    _scrivi(dati / "servizi" / "cams" / "p.nc")
    _scrivi(cache / "anni" / "h" / "1990.nc")
    D.configura(True, "c", False, str(dati))
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    assert not (_drive(mnt, "c") / "dati").exists() and (_drive(mnt, "c") / "anni" / "h" / "1990.nc").exists()


def test_dati_dir_dentro_la_cache_o_su_drive_non_si_copia_due_volte(colab, tmp_path):
    cache = tmp_path / "loc"
    D.configura(True, "c", True, str(cache / "dati"))
    D.avvia(str(cache), stampa=False)
    assert [t for t, _, _ in D._radici()] == ["edh"]
    D.configura(True, "c", True, str(Path(D.MONTAGGIO) / "MyDrive" / "mio_dati"))
    D.avvia(str(cache), stampa=False)
    assert [t for t, _, _ in D._radici()] == ["edh"]


# ------------------------------------------------------------------ scansione di sfondo (servizi senza ganci)
def test_scansione_copia_file_senza_gancio_ma_non_quelli_in_scrittura(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = tmp_path / "loc", tmp_path / "dati"
    D.configura(True, "c", True, str(dati))
    D.avvia(str(cache), stampa=False)
    monkeypatch.setattr(D, "ETA_MIN_S", 1.0)
    monkeypatch.setattr(D, "ARCHIVIO_INTERVALLO_S", 0.1)
    vecchio = _scrivi(dati / "servizi" / "cams" / "vecchio.nc")
    os.utime(vecchio, (time.time() - 100, time.time() - 100))
    _scrivi(dati / "servizi" / "cams" / "nuovo.nc")                         # appena scritto: forse ancora in scrittura
    dd = _drive(mnt, "c") / "dati"
    for _ in range(40):
        time.sleep(0.1)
        if "servizi/cams/vecchio.nc" in _su_drive(dd):
            break
    su = _su_drive(dd)
    assert "servizi/cams/vecchio.nc" in su and "servizi/cams/nuovo.nc" not in su
    for _ in range(60):                                                     # dopo ETA_MIN_S anche il nuovo
        time.sleep(0.1)
        if "servizi/cams/nuovo.nc" in _su_drive(dd):
            break
    assert "servizi/cams/nuovo.nc" in _su_drive(dd)


# ------------------------------------------------------------------ errori, sospensione, montaggio
def test_errori_ripetuti_sospendono_la_copia_senza_fermare_la_pipeline(amb, colab, monkeypatch, capsys):
    rete, cache = amb
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    monkeypatch.setattr(D, "ERRORI_MAX_DI_FILA", 3)

    def rotto(*a, **k):
        raise OSError("quota di Drive esaurita")
    monkeypatch.setattr(D.shutil, "copyfile", rotto)
    r, _, _ = ext(cache, mk(1990, 1995), start="1990-01-01", end="1995-12-31")
    D.attendi(10)
    assert r.sizes["time"] > 8000                                           # risultato intatto
    out = capsys.readouterr().out
    assert "SOSPESA" in out and "la cache locale e intatta" in out
    assert D.stato()["sospeso"] is True and "SOSPESA" in D.dichiara(str(cache), stampa=False)
    assert len(list((cache / "anni").rglob("*.nc"))) == 7


def test_montaggio_fallito_non_ferma_la_pipeline_e_non_si_riprova(amb, colab, monkeypatch, capsys):
    rete, cache = amb
    mnt, chiamate = colab
    n = []

    def mount_rotto(path, **k):
        n.append(path)
        raise ValueError("autorizzazione negata")
    monkeypatch.setattr(sys.modules["google.colab"].drive, "mount", mount_rotto)
    D.configura(True)
    r = D.avvia(str(cache))
    assert r["attivo"] is False and "Drive non montato" in r["messaggio"]
    a, _, _ = ext(cache, mk(1990, 1991), start="1990-01-01", end="1991-12-31")        # piano, download, salvataggio: tutto con la cache locale
    b, _, _ = ext(cache, mk(1990, 1991), start="1990-01-01", end="1991-12-31")
    assert len(n) == 1 and a.sizes == b.sizes and rete.anni == [1990, 1991]
    assert "Drive non montato" in capsys.readouterr().out
    assert D.salva(str(cache)) is None and D.notifica(cache / "anni" / "x.nc") is False


def test_interruzione_manuale_durante_il_montaggio_non_si_nasconde(colab, monkeypatch, tmp_path):
    def mount(path, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(sys.modules["google.colab"].drive, "mount", mount)
    D.configura(True)
    with pytest.raises(KeyboardInterrupt):
        D.avvia(str(tmp_path / "c"), stampa=False)


def test_runtime_nuovo_con_drive_vuoto_e_poi_con_drive_pieno(amb, colab, capsys):
    rete, cache = amb
    mnt, chiamate = colab
    D.configura(True, "nuova")
    capsys.readouterr()
    r = D.avvia(str(cache))
    out = capsys.readouterr().out
    assert r["attivo"] and chiamate == [str(mnt)] and "ripristinati 0 file da Drive" in out and _drive(mnt, "nuova").is_dir()
    ext(cache, mk(1990, 1990), start="1990-01-01", end="1990-12-31")
    assert len(list(_drive(mnt, "nuova").rglob("*.nc"))) == 2


def test_formato_dei_messaggi_non_interattivi(amb, colab, capsys):
    rete, cache = amb
    D.configura(True)
    D.avvia(str(cache))
    ext(cache, mk(1990, 1991), start="1990-01-01", end="1991-12-31")
    out = capsys.readouterr().out
    assert re.search(r"\[drive\] ripristinati \d+ file da Drive \(\d+(\.\d+)? MB, \d+ su Drive\)", out)
    assert re.search(r"\[drive\] cache locale [\d.]+ MB in ", out)


# ------------------------------------------------------------------ cella 2 del notebook con un runtime nuovo
@pytest.fixture
def cella2(monkeypatch, tmp_path):
    """Esegue il codice reale della cella 2 del notebook (/content/edh_cache sostituito da una cartella di prova) e ripristina i moduli toccati."""
    import json
    import edh_cache_servizi as CS
    import edh_open_data as O
    import edh_osm_guard as OG
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    codice = "".join(next(c for c in nb["cells"] if c["id"] == "c02e00001")["source"]).replace("/content/edh_cache", str(tmp_path / "locale"))
    salvato = (CS.CACHE_DIR, CS.RISCARICA, dict(CS.SCADENZE_GIORNI), dict(OG.CONFIG), O.osm_fetch, C.PARALLELO_DOWNLOAD, C.RISCARICA, dict(OG._ORIGINAL))

    def esegui(**par):
        g = {"_richiede": lambda *n: None, "DATI_DIR": str(tmp_path / "dati"), "OSM_MAX_AREA_KM2": 50.0, "OSM_MAX_TESSERE": 40, "RUN_CMCC": False, "NOMI_IN_CHIARO": False,
             "SCALA_COLORI": False, "PARALLELO_DOWNLOAD": 2, "SCADENZE_SERVIZI_GIORNI": {}, "CACHE_SU_DRIVE": True, "CACHE_DRIVE_CARTELLA": "edh_cache_clima", "CACHE_DRIVE_DATI": True}
        g.update(par)
        exec(compile(codice, "cella2", "exec"), g)
        return g
    yield esegui, tmp_path / "locale"
    CS.CACHE_DIR, CS.RISCARICA = salvato[0], salvato[1]
    CS.SCADENZE_GIORNI.clear()
    CS.SCADENZE_GIORNI.update(salvato[2])
    OG.CONFIG.clear()
    OG.CONFIG.update(salvato[3])
    O.osm_fetch = salvato[4]
    OG._ORIGINAL.clear()
    OG._ORIGINAL.update(salvato[7])
    C.PARALLELO_DOWNLOAD, C.RISCARICA = salvato[5], salvato[6]
    C.restore()


def test_cella_2_runtime_nuovo_ripristina_da_drive_dopo_il_montaggio(colab, cella2, capsys, monkeypatch):
    mnt, chiamate = colab
    esegui, locale = cella2

    def mount(path, **k):                                        # il contenuto di Drive compare solo dopo il montaggio (runtime nuovo)
        chiamate.append(path)
        _scrivi(_drive(mnt) / "anni" / "historical_fine" / "2013_01-01_12-31_aaaa_bbbb.nc", 5000)     # cache di un runtime precedente
        _scrivi(_drive(mnt) / "anni" / "historical_fine" / "2014_01-01_12-31_aaaa_bbbb.nc", 5000)
    monkeypatch.setattr(sys.modules["google.colab"].drive, "mount", mount)
    g = esegui()
    out = capsys.readouterr().out
    assert chiamate == [str(mnt)]                                # Drive montato nella cella 2, una volta sola
    assert "ripristinati 2 file da Drive" in out and "cache su Drive: si" in out
    assert sorted(p.name[:4] for p in (locale / "anni" / "historical_fine").glob("*.nc")) == ["2013", "2014"]
    assert E.extract is C.extract                                # i ganci della cache sono attivi dopo il ripristino


def test_cella_2_con_montaggio_fallito_non_ferma_la_cella_ne_la_pipeline(colab, cella2, monkeypatch, capsys):
    mnt, chiamate = colab

    def rotto(path, **k):
        raise ValueError("autorizzazione negata")
    monkeypatch.setattr(sys.modules["google.colab"].drive, "mount", rotto)
    esegui, locale = cella2
    g = esegui()                                                 # nessuna eccezione: la cella arriva alla fine
    out = capsys.readouterr().out
    assert "Drive non montato" in out and "Cache EDH per anno" in out
    assert E.extract is C.extract
    a, _, _ = ext(locale, mk(1990, 1990), start="1990-01-01", end="1990-12-31")      # la pipeline lavora con la sola cache locale
    assert a.sizes["time"] > 0


def test_cella_2_con_cache_su_drive_falso_non_monta_nulla(colab, cella2):
    mnt, chiamate = colab
    esegui, _ = cella2
    esegui(CACHE_SU_DRIVE=False)
    assert chiamate == []
