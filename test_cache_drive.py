# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Specchio della cache su Google Drive (CACHE_SU_DRIVE): Drive simulato con cartelle locali e un modulo google.colab finto. Nessuna rete, nessun Drive reale."""
import os
import re
import sys
import types
from pathlib import Path

import numpy as np
import pytest

import edh_cache as C
import edh_cache_drive as D
import edh_cache_indice as IX
import edh_climate as E
import edh_config as CFG
from test_cache_indice import VARS, Rete, area, ext, mk


@pytest.fixture
def colab(monkeypatch, tmp_path):
    """Finto google.colab.drive.mount che crea <montaggio>/MyDrive."""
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
    D.configura(False)
    monkeypatch.setattr(D, "ATTESA_FINE_S", 20.0)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    monkeypatch.setattr(D, "INTERVALLO_SCANSIONE_S", 0.2)
    yield mnt, chiamate
    D.configura(False)
    D.ferma(2)
    D._azzera_stato()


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


def test_spento_di_default_non_fa_nulla(amb):
    rete, cache = amb
    assert D.ATTIVO is False
    ext(cache, mk(1990, 1991), start="1990-01-01", end="1991-12-31")
    assert D.avvia(str(cache))["attivo"] is False
    assert D.salva(str(cache)) is None


def test_fuori_da_colab_messaggio_chiaro_e_si_continua(tmp_path, monkeypatch, capsys):
    for k in [k for k in sys.modules if k.startswith("google")]:
        monkeypatch.delitem(sys.modules, k)
    monkeypatch.setattr(D, "_importabile", lambda n: False)
    D.configura(True)
    try:
        r = D.avvia(str(tmp_path / "c"))
    finally:
        D.configura(False)
    assert r["attivo"] is False and "non siamo in Colab" in r["messaggio"]
    assert "non siamo in Colab" in capsys.readouterr().out


def test_download_copiato_su_drive_poi_riavvio_ripristina_senza_rete(amb, colab):
    rete, cache = amb
    mnt, chiamate = colab
    D.configura(True, "mia_cache")
    r = D.avvia(str(cache), stampa=False)
    assert r["attivo"] and chiamate == [str(mnt)]
    ds = mk(1990, 1992)
    a, _, _ = ext(cache, ds, start="1990-01-01", end="1992-12-31")
    drive_dir = mnt / "MyDrive" / "mia_cache"
    nc = sorted(drive_dir.rglob("*.nc"))
    locali = sorted((cache / "anni").rglob("*.nc"))
    assert len(nc) == len(locali) == 4                                    # 3 anni + statiche
    assert [f.stat().st_size for f in nc] == [f.stat().st_size for f in locali]
    assert not list(drive_dir.rglob(".*tmp*")) and not list(drive_dir.rglob("indice_cache.json"))
    assert not list(drive_dir.rglob("_viste*")) and not list(drive_dir.rglob("*.json"))
    # riavvio del runtime: disco locale vuoto, Drive pieno
    import shutil
    shutil.rmtree(cache)
    IX._INDICI.clear()
    rete.reset()
    r2 = D.avvia(str(cache), stampa=False)
    assert r2["attivo"] and r2["copiati"] == 4
    b, _, _ = ext(cache, ds, start="1990-01-01", end="1992-12-31")
    assert rete.chiamate == []                                           # nessun download da EDH
    for v in VARS:
        assert np.array_equal(a[v].values, b[v].values)


def test_copia_idempotente_e_solo_file_nuovi(amb, colab, capsys):
    rete, cache = amb
    mnt, _ = colab
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    ds = mk(1990, 1991)
    ext(cache, ds, start="1990-01-01", end="1990-12-31")
    capsys.readouterr()
    es = D.salva(str(cache))
    assert es["copiati"] == 0 and es["gia_presenti"] == 2                 # niente da ricopiare
    E.extract("historical", area(), variables=VARS, start="1990-01-01", end="1991-12-31", mode="timeseries", cache_dir=str(cache), ds=ds)
    out = capsys.readouterr().out
    righe = re.findall(r"\[drive\] copiati (\d+) file, ([\d.]+) MB su Drive in \d+ s; errori 0", out)
    assert righe and int(righe[-1][0]) == 1 and "Drive" in out            # una riga di riepilogo per fase (la salva() dell'inizio ha chiuso quella del primo anno), nessuna riga per file
    assert len(righe) <= 2 and "in sfondo" not in out


def test_errore_di_drive_non_ferma_la_pipeline(amb, colab, monkeypatch, capsys):
    rete, cache = amb
    D.configura(True)
    D.avvia(str(cache), stampa=False)

    def rotto(*a, **k):
        raise OSError("Drive non risponde")
    monkeypatch.setattr(D.shutil, "copyfile", rotto)
    r, _, _ = ext(cache, mk(1990, 1990), start="1990-01-01", end="1990-12-31")
    assert r.sizes["time"] == 8784 or r.sizes["time"] == 8760
    out = capsys.readouterr().out
    assert "errori" in out or "non riuscita" in out or out == ""


def test_rinomina_atomica_fallisce_su_fuse_si_ripiega_su_move(tmp_path, monkeypatch):
    src, dst = tmp_path / "a.nc", tmp_path / "d" / "a.nc"
    src.write_bytes(b"x" * 1000)

    def sbagliato(a, b):
        raise OSError("operazione non supportata")
    monkeypatch.setattr(D.os, "replace", sbagliato)
    assert D._copia(src, dst) is True
    assert dst.read_bytes() == src.read_bytes()
    assert not list(dst.parent.glob(".*"))


def test_copia_con_dimensione_diversa_viene_scartata(tmp_path, monkeypatch):
    src, dst = tmp_path / "a.nc", tmp_path / "d" / "a.nc"
    src.write_bytes(b"x" * 1000)
    orig = D.shutil.copyfile

    def troncata(a, b):
        orig(a, b)
        Path(b).write_bytes(b"x" * 10)
    monkeypatch.setattr(D.shutil, "copyfile", troncata)
    assert D._copia(src, dst) is False and not dst.exists()


def test_non_copia_quarantena_viste_e_temporanei(tmp_path):
    loc, dr = tmp_path / "loc", tmp_path / "dr"
    for rel in ("anni/historical_fine/1990_a.nc", "anni/historical_fine/.1991_a.nc.tmp1", "_quarantena/x.nc", "_viste/abc/1990.nc", "anni/_quarantena/y.nc", "altro/z.nc"):
        f = loc / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"1234")
    es = D.sincronizza_cartelle(loc, dr, stampa=False)
    assert es["copiati"] == 2 and (dr / "anni/historical_fine/1990_a.nc").exists()      # anche i .nc fuori da anni/ (serie per punto)
    assert sorted(p.name for p in dr.rglob("*.*")) == ["1990_a.nc", "z.nc"]


def test_dichiara_mb_su_disco_e_su_drive(amb, colab):
    rete, cache = amb
    D.configura(True)
    D.avvia(str(cache), stampa=False)
    ext(cache, mk(1990, 1990), start="1990-01-01", end="1990-12-31")
    msg = D.dichiara(str(cache), stampa=False)
    assert "cache locale" in msg and "Drive" in msg and "MB" in msg and "libero" in msg


def test_parametri_della_sezione_2_e_validazione():
    ns = {n: v for n, v, _, _ in [p for p in CFG.SEZIONI["2"]["parametri"] if not isinstance(p, str)]}
    assert ns["CACHE_SU_DRIVE"] is False and ns["CACHE_DRIVE_CARTELLA"] == "edh_cache_clima"
    assert CFG.controlla(ns, "2") == []
    assert any("CACHE_SU_DRIVE" in e for e in CFG.controlla(dict(ns, CACHE_SU_DRIVE="si"), "2"))
    for brutto in ("", "a/b", "..", "x\\y"):
        assert any("CACHE_DRIVE_CARTELLA" in e for e in CFG.controlla(dict(ns, CACHE_DRIVE_CARTELLA=brutto), "2")), brutto


def test_derivati_della_sezione_2_configurano_il_modulo():
    ns = {n: v for n, v, _, _ in [p for p in CFG.SEZIONI["2"]["parametri"] if not isinstance(p, str)]}
    ns.update(CACHE_SU_DRIVE=True, CACHE_DRIVE_CARTELLA="prova")
    try:
        CFG.deriva(ns, "2")
        assert D.ATTIVO is True and D.CARTELLA == "prova"
    finally:
        D.configura(False, "edh_cache_clima")
        CFG.deriva({**ns, "CACHE_SU_DRIVE": False, "CACHE_DRIVE_CARTELLA": "edh_cache_clima"}, "2")
    assert D.ATTIVO is False
