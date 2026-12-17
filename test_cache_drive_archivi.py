# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Copia su Drive dei file piccoli (archivi tar), messaggi rari, attesa a fine fase e ripristino con una sola lettura delle cartelle. Drive simulato (cartelle locali)."""
import io
import os
import re
import shutil
import sys
import tarfile
import threading
import time
import types
from pathlib import Path

import pytest

import edh_cache_drive as D
from test_cache_drive_incrementale import _drive, _scrivi, _su_drive, colab  # noqa: F401  (fixture colab: Drive simulato con google.colab finto)


@pytest.fixture(autouse=True)
def _salva_costanti(monkeypatch):
    for nome in ("SOGLIA_PICCOLI_MB", "ARCHIVIO_INTERVALLO_S", "ARCHIVI_MAX", "INTERVALLO_MSG_S", "ATTESA_CELLA_S", "DATI_MAX_TOT_MB", "DATI_MAX_FILE_MB"):
        monkeypatch.setattr(D, nome, getattr(D, nome))
    yield


def _tanti(dati, n=120, dim=2000):
    for i in range(n):
        _scrivi(dati / ("osm" if i % 2 else "istat") / f"tessera_{i:04d}.bin", dim + i, bytes([i % 251]))
    return n


def _avvia(colab_mnt, tmp_path, n=0):
    cache, dati = tmp_path / "loc", tmp_path / "dati"
    D.configura(True, "c", True, str(dati))
    return cache, dati


# ------------------------------------------------------------------ messaggi
def test_nessuna_riga_per_file_e_un_solo_riepilogo_a_fine_fase(colab, tmp_path, monkeypatch, capsys):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    _tanti(dati, 60)
    D.avvia(str(cache), stampa=False)
    capsys.readouterr()
    D.salva(str(cache))
    out = capsys.readouterr().out
    assert len(re.findall(r"\[drive\] copiati 60 file, [\d.]+ MB su Drive in \d+ s; errori 0", out)) == 1
    assert "in sfondo" not in out                                           # nessuna riga di avanzamento per file
    assert len([r for r in out.splitlines() if r.startswith("[drive] copiati")]) == 1
    assert "attendo il completamento della copia su Drive (" in out or "copiati 60 file" in out


def test_riga_di_avanzamento_al_massimo_una_ogni_intervallo(colab, tmp_path, monkeypatch, capsys):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    D.avvia(str(cache), stampa=False)
    orig = D._copia_esito
    monkeypatch.setattr(D, "_copia_esito", lambda s, d: (time.sleep(0.05), orig(s, d))[1])
    monkeypatch.setattr(D, "INTERVALLO_MSG_S", 0.5)
    monkeypatch.setattr(D, "SOGLIA_PICCOLI_MB", 0.0)                        # un file per file: e il caso con piu copie
    capsys.readouterr()
    t0 = time.monotonic()
    for i in range(40):                                                     # 40 file da 0,05 s con 2 thread = circa 1 s
        D.notifica(_scrivi(dati / "osm" / f"t{i}.bin", 100 + i))
    assert D.attendi(30) == 0
    durata = time.monotonic() - t0
    righe = [r for r in capsys.readouterr().out.splitlines() if "in sfondo" in r]
    assert len(righe) <= int(durata / 0.5) + 1
    assert len(righe) < 40 // 4                                             # molto meno di una riga ogni 2-3 file
    for a, b in zip(righe, righe[1:]):
        assert a != b


def test_l_errore_non_inonda_il_log(colab, tmp_path, monkeypatch, capsys):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    D.avvia(str(cache), stampa=False)
    monkeypatch.setattr(D, "_copia_esito", lambda s, d: "errore")
    monkeypatch.setattr(D, "SOGLIA_PICCOLI_MB", 0.0)
    monkeypatch.setattr(D, "ERRORI_MAX_DI_FILA", 100)
    capsys.readouterr()
    for i in range(30):
        D.notifica(_scrivi(dati / "osm" / f"t{i}.bin", 100))
    D.attendi(10)
    righe = [r for r in capsys.readouterr().out.splitlines() if r.startswith("[drive]")]
    assert len(righe) <= 6                                                  # al massimo 5 avvisi per file + niente righe di avanzamento


# ------------------------------------------------------------------ archivi
def test_120_piccoli_diventano_un_archivio_per_sezione_e_si_ripristinano(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    n = _tanti(dati, 120)
    attesi = {str(p.relative_to(dati)): p.read_bytes() for p in dati.rglob("*.bin")}
    D.avvia(str(cache), stampa=False)
    es = D.salva(str(cache), stampa=False)
    assert es["errori"] == 0 and es["in_coda"] == 0 and D.stato()["archivi"] == 2
    dd = _drive(mnt, "c") / "dati"
    singoli = [f for f in dd.rglob("*") if f.is_file() and f.parent.name != D.ARCHIVI_DIR]
    assert singoli == [] and sorted(f.name for f in (dd / "_archivi").iterdir()) == ["istat.000001.tar", "osm.000001.tar"]
    assert len(_su_drive(dd)) == n
    assert not list(dd.rglob(".*tmp*")) and not list((cache / ".drive_tmp").glob("*"))      # nessun temporaneo, ne su Drive ne in locale
    # runtime nuovo
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(dati)
    D.configura(True, "c", True, str(dati))
    r = D.avvia(str(cache), stampa=False)
    assert r["ripristinati"] == n and r["errori"] == 0
    assert {str(p.relative_to(dati)): p.read_bytes() for p in dati.rglob("*.bin")} == attesi
    es = D.salva(str(cache), stampa=False)
    assert es["copiati"] == 0 and D.stato()["archivi"] == 0                 # ripristinati = gia su Drive: nessuna nuova copia


def test_aggiornamento_aggiunge_un_archivio_e_il_ripristino_prende_il_piu_nuovo(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    q = _scrivi(dati / "servizi" / "cdse" / "quota.json", 40, b"1")
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    q.write_bytes(b"2" * 44)
    os.utime(q, (time.time() + 60, time.time() + 60))
    D.notifica(q)
    D.salva(str(cache), stampa=False)
    assert sorted(f.name for f in (_drive(mnt, "c") / "dati" / "_archivi").iterdir()) == ["servizi.000001.tar", "servizi.000002.tar"]
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(dati)
    D.configura(True, "c", True, str(dati))
    D.avvia(str(cache), stampa=False)
    assert q.read_bytes() == b"2" * 44


def test_compattazione_riunisce_gli_archivi_e_toglie_i_vecchi_dopo_il_nuovo(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    monkeypatch.setattr(D, "ARCHIVI_MAX", 3)
    D.avvia(str(cache), stampa=False)
    for i in range(6):
        D.notifica(_scrivi(dati / "osm" / f"t{i}.bin", 300 + i, bytes([i + 1])))
        D.salva(str(cache), stampa=False)
    arch = sorted(f.name for f in (_drive(mnt, "c") / "dati" / "_archivi").iterdir())
    assert 1 <= len(arch) <= 3 and not [a for a in arch if a.startswith(".")]
    assert sorted(_su_drive(_drive(mnt, "c") / "dati")) == [f"osm/t{i}.bin" for i in range(6)]
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(dati)
    D.configura(True, "c", True, str(dati))
    D.avvia(str(cache), stampa=False)
    assert all((dati / "osm" / f"t{i}.bin").read_bytes() == bytes([i + 1]) * (300 + i) for i in range(6))


def test_il_ripristino_non_sovrascrive_il_locale_e_rifiuta_nomi_pericolosi(colab, tmp_path):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    arch = _drive(mnt, "c") / "dati" / D.ARCHIVI_DIR
    arch.mkdir(parents=True)
    with tarfile.open(arch / "osm.000001.tar", "w") as tf:
        for nome, dato in (("osm/ok.bin", b"d"), ("osm/locale.bin", b"vecchio"), ("../fuori.bin", b"x"), ("/assoluto.bin", b"x"), ("osm/.nascosto", b"x")):
            ti = tarfile.TarInfo(nome)
            ti.size = len(dato)
            tf.addfile(ti, io.BytesIO(dato))
    _scrivi(dati / "osm" / "locale.bin", 3, b"n")
    r = D.avvia(str(cache), stampa=False)
    assert (dati / "osm" / "ok.bin").read_bytes() == b"d" and (dati / "osm" / "locale.bin").read_bytes() == b"nnn"
    assert not (tmp_path / "fuori.bin").exists() and not Path("/assoluto.bin").exists() and not (dati / "osm" / ".nascosto").exists()
    assert r["ripristinati"] == 1


def test_archivio_non_riuscito_non_lascia_file_parziali_e_si_riprova(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    _tanti(dati, 10)
    orig = D._copia_esito
    stato = {"n": 0}

    def a_meta(s, d):                                                       # interruzione a meta: il primo tentativo scrive un temporaneo troncato e fallisce
        if str(d).endswith(".tar") and stato["n"] < 100:
            stato["n"] += 1
            Path(d).parent.mkdir(parents=True, exist_ok=True)
            (Path(d).parent / f".{Path(d).name}.1.abc.tmp").write_bytes(b"xx")
            return "errore"
        return orig(s, d)
    monkeypatch.setattr(D, "_copia_esito", a_meta)
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    assert [f for f in (_drive(mnt, "c") / "dati").rglob("*.tar")] == []        # niente archivi parziali
    assert D.stato()["errori"] == 10 and not (dati / ".drive_tmp").exists()
    stato["n"] = -10**9
    monkeypatch.setattr(D, "_copia_esito", orig)
    es = D.salva(str(cache), stampa=False)                                  # i file sono rimasti in attesa: il secondo tentativo riesce
    assert es["errori"] == 0 and len(_su_drive(_drive(mnt, "c") / "dati")) == 10
    assert not list((cache / ".drive_tmp").glob("*"))


def test_file_modificato_durante_la_lettura_non_finisce_nell_archivio_ma_si_riprova(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    f = _scrivi(dati / "osm" / "a.bin", 100)
    D.avvia(str(cache), stampa=False)
    D.ferma(2)
    D._flush_piccoli(forza=True)
    k = "arch|dati|osm"
    tipo, loc, drv, sez, voci = D._ARCH_JOBS[k]
    orig_open = open
    stato = {"n": 0}

    def toccato(*a, **kw):                                                  # il file cambia mentre lo si legge
        if str(a[0]) == str(f) and stato["n"] == 0 and threading.current_thread() is threading.main_thread():
            stato["n"] += 1
            f.write_bytes(b"y" * 150)
        return orig_open(*a, **kw)
    monkeypatch.setattr("builtins.open", toccato)
    esito, aggiunti, rimandati = D._scrivi_archivio(tipo, drv, "osm", voci)
    monkeypatch.undo()
    assert esito == "vuoto" and aggiunti == {} and str(f) in rimandati


# ------------------------------------------------------------------ attesa a fine fase e a fine cella
def test_salva_dichiara_l_attesa_e_alla_scadenza_la_copia_prosegue_senza_perdere_file(colab, tmp_path, monkeypatch, capsys):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    monkeypatch.setattr(D, "SOGLIA_PICCOLI_MB", 0.0)
    orig = D._copia_esito
    monkeypatch.setattr(D, "_copia_esito", lambda s, d: (time.sleep(0.3), orig(s, d))[1])
    D.avvia(str(cache), stampa=False)
    for i in range(8):
        _scrivi(dati / "osm" / f"t{i}.bin", 100)
    capsys.readouterr()
    es = D.salva(str(cache), attesa_s=0.4)
    out = capsys.readouterr().out
    assert re.search(r"attendo il completamento della copia su Drive \(8 file", out)
    assert es["in_coda"] > 0 and "mancano ancora" in out and "nulla va perso" in out
    assert D.attendi(30) == 0                                               # la copia e proseguita in sfondo
    assert len(_su_drive(_drive(mnt, "c") / "dati")) == 8


def test_gancio_di_fine_cella_in_ipython(colab, tmp_path, monkeypatch, capsys):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    reg = []

    class Eventi:
        def register(self, nome, fn):
            reg.append((nome, fn))

        def unregister(self, nome, fn):
            reg.remove((nome, fn))
    ipy = types.SimpleNamespace(events=Eventi())
    monkeypatch.setitem(sys.modules, "IPython", types.SimpleNamespace(get_ipython=lambda: ipy))
    D.avvia(str(cache), stampa=False)
    assert [n for n, _ in reg] == ["post_run_cell"]
    D.avvia(str(cache), stampa=False)
    assert len(reg) == 1                                                    # un solo gancio anche con piu avvii
    _scrivi(dati / "osm" / "nuovo.bin", 50)                                 # scritto nella cella, nessun gancio di scrittura
    capsys.readouterr()
    reg[0][1]()                                                             # fine cella
    assert "osm/nuovo.bin" in _su_drive(_drive(mnt, "c") / "dati")
    assert "attendo il completamento della copia su Drive (1 file" in capsys.readouterr().out
    D.configura(False)
    assert reg == []


def test_gancio_assente_fuori_da_ipython(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setitem(sys.modules, "IPython", types.SimpleNamespace(get_ipython=lambda: None))
    assert D.avvia(str(cache), stampa=False)["attivo"] and D._GANCIO["fn"] is None


# ------------------------------------------------------------------ ripristino: elenco una volta, nessuna chiamata per file
def _conta_stat(monkeypatch, radice):
    chiamate = []
    orig = os.stat

    def stat(p, *a, **k):
        if str(p).startswith(str(radice)):
            chiamate.append(str(p))
        return orig(p, *a, **k)
    monkeypatch.setattr(os, "stat", stat)
    return chiamate


def test_ripristino_con_molti_file_gia_presenti_non_chiama_drive_per_file(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "SOGLIA_PICCOLI_MB", 0.0)                        # layout della versione precedente: un file per file su Drive
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    n = _tanti(dati, 300, 100)
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    D.configura(False)
    D.ferma(2)
    D.configura(True, "c", True, str(dati))                                 # stesso runtime, tutto gia presente in locale
    monkeypatch.setattr(D, "SOGLIA_PICCOLI_MB", 16.0)
    chiamate = _conta_stat(monkeypatch, mnt)
    t0 = time.monotonic()
    r = D.avvia(str(cache), stampa=False)
    assert r["ripristinati"] == 0 and r["errori"] == 0
    assert time.monotonic() - t0 < 30
    assert len(chiamate) < 80, len(chiamate)                            # prima del cambio: una stat per ogni file su Drive


def test_ripristino_da_archivi_chiama_drive_poche_volte(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    n = _tanti(dati, 300, 100)
    D.avvia(str(cache), stampa=False)
    D.salva(str(cache), stampa=False)
    D.configura(False)
    D.ferma(2)
    shutil.rmtree(dati)
    D.configura(True, "c", True, str(dati))
    chiamate = _conta_stat(monkeypatch, mnt)
    r = D.avvia(str(cache), stampa=False)
    assert r["ripristinati"] == n
    assert len(chiamate) < 40, len(chiamate)                                # indipendente dal numero di file (300)


# ------------------------------------------------------------------ non rallenta l'elaborazione (GIL)
def _lavoro_cpu():
    t = time.perf_counter()
    s = 0
    for i in range(1_500_000):
        s += i * i % 7
    return time.perf_counter() - t


def test_la_copia_in_sfondo_non_rallenta_il_calcolo_in_modo_apprezzabile(colab, tmp_path, monkeypatch):
    mnt, _ = colab
    cache, dati = _avvia(mnt, tmp_path)
    monkeypatch.setattr(D, "ETA_MIN_S", 0.0)
    D.avvia(str(cache), stampa=False)
    senza = min(_lavoro_cpu() for _ in range(3))
    for i in range(40):                                                     # 40 MB in 40 file piccoli: archivio + copia mentre si calcola
        _scrivi(dati / "osm" / f"t{i}.bin", 1_000_000, bytes([i + 1]))
    fermo = threading.Event()
    misure = []

    def calcolo():
        while not fermo.is_set():
            misure.append(_lavoro_cpu())
    th = threading.Thread(target=calcolo)
    th.start()
    D.salva(str(cache), stampa=False)
    fermo.set()
    th.join()
    assert len(_su_drive(_drive(mnt, "c") / "dati")) == 40
    assert misure and min(misure) < senza * 1.6, (min(misure), senza)       # il thread di copia passa il tempo in operazioni di I/O che rilasciano il GIL; nessun hash


def test_nessun_hash_nel_modulo():
    src = (Path(__file__).parent / "edh_cache_drive.py").read_text(encoding="utf-8")
    assert "hashlib" not in src and "md5" not in src and "sha1" not in src and "sha256" not in src and "crc32" not in src


# ------------------------------------------------------------------ benchmark sintetico (strumento)
def test_benchmark_sintetico_archivi_piu_veloci_dei_file_singoli(monkeypatch):
    sys.path.insert(0, str(Path(__file__).parent / "tools"))
    import bench_drive_piccoli as B
    sing = B.esegui("singoli", n=16, mb=0.05, latenza=0.01, banda=50.0)
    arch = B.esegui("archivi", n=16, mb=0.05, latenza=0.01, banda=50.0)
    assert sing["ripristino_completo"] and arch["ripristino_completo"]
    assert arch["file_su_drive"] == 2 and sing["file_su_drive"] == 16
    assert arch["op_copia"] < sing["op_copia"] / 3 and arch["op_ripristino"] < sing["op_ripristino"] / 3
