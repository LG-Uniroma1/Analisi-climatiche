#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Benchmark SINTETICO della copia su Drive: un file per file contro archivi tar, su una cartella locale che simula Drive con una latenza per operazione.

Cosa misura: il tempo di edh_cache_drive per copiare N file da 1 MB (due sezioni di DATI_DIR) e per ripristinarli su un disco locale vuoto, con SOGLIA_PICCOLI_MB = 0
(un file per file, come nella versione del 17/12/2026) e con i file raggruppati in archivi tar. La latenza e il throughput sono ASSUNZIONI (parametri), non misure di Drive:
in Colab reale il benchmark non si puo eseguire qui; vedi docs/CACHE.md. Uso: python3 tools/bench_drive_piccoli.py [--file 120] [--mb 1] [--latenza 0.03] [--banda 20]."""
import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import edh_cache_drive as D  # noqa: E402


class Latenza:
    """Aggiunge una latenza fissa a ogni operazione sui percorsi sotto `radice` (Drive simulato) e un tempo proporzionale ai byte copiati (banda in MB/s)."""

    def __init__(self, radice, latenza_s, banda_mbs):
        self.radice, self.lat, self.banda = str(radice), latenza_s, banda_mbs
        self.n = 0
        self._orig = {}

    def _su(self, p):
        try:
            return str(os.fspath(p)).startswith(self.radice)
        except TypeError:
            return False

    def _avvolgi(self, mod, nome, indici=(0,), dati=False):
        orig = getattr(mod, nome)
        self._orig[(mod, nome)] = orig
        me = self

        def f(*a, **k):
            if any(i < len(a) and me._su(a[i]) for i in indici):
                me.n += 1
                time.sleep(me.lat)
                if dati:
                    try:
                        time.sleep(os.path.getsize(a[0]) / 1e6 / me.banda)
                    except OSError:
                        pass
            return orig(*a, **k)
        setattr(mod, nome, f)

    def __enter__(self):
        for nome in ("stat", "replace", "utime", "mkdir", "listdir", "scandir", "unlink"):
            self._avvolgi(os, nome)
        self._avvolgi(os, "replace", indici=(0, 1))
        self._avvolgi(shutil, "copyfile", indici=(0, 1), dati=True)
        return self

    def __exit__(self, *e):
        for (mod, nome), orig in self._orig.items():
            setattr(mod, nome, orig)
        self._orig.clear()


def _prepara(base, n, mb):
    dati = base / "dati"
    blob = os.urandom(int(mb * 1e6))
    for i in range(n):
        f = dati / ("osm" if i % 2 else "istat") / f"tessera_{i:04d}.bin"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(blob[: len(blob) - i % 7])                   # dimensioni leggermente diverse
        os.utime(f, (time.time() - 100, time.time() - 100))
    return dati


def esegui(modo, n=120, mb=1.0, latenza=0.03, banda=20.0):
    """modo 'singoli' (SOGLIA_PICCOLI_MB = 0) o 'archivi'. Ritorna dict(copia_s, ripristino_s, op_copia, op_ripristino, file_su_drive)."""
    base = Path(tempfile.mkdtemp(prefix="bench_drive_"))
    aveva_colab = "google.colab" in sys.modules
    config = (D.CON_DATI, D.DATI_DIR, D.CARTELLA, D.DATI_MAX_FILE_MB)
    salvato = (D.MONTAGGIO, D.SOGLIA_PICCOLI_MB, D.ETA_MIN_S, D.INTERVALLO_SCANSIONE_S, D.ATTESA_FINE_S, D.LAVORATORI, D.DATI_MAX_TOT_MB)
    try:
        mnt = base / "mnt"
        (mnt / "MyDrive").mkdir(parents=True)
        D.MONTAGGIO, D.ETA_MIN_S, D.INTERVALLO_SCANSIONE_S, D.ATTESA_FINE_S, D.DATI_MAX_TOT_MB = str(mnt), 0.0, 3600.0, 3600.0, 1e9
        D.SOGLIA_PICCOLI_MB = 0.0 if modo == "singoli" else 16.0
        dati = _prepara(base / "a", n, mb)
        cache = base / "a" / "cache"
        cache.mkdir(parents=True)
        sys.modules.setdefault("google.colab", type(sys)("google.colab"))
        D.configura(True, "bench", True, str(dati))
        with Latenza(mnt, latenza, banda) as L:
            t = time.perf_counter()
            D.avvia(str(cache), stampa=False)
            D.salva(str(cache), stampa=False, attesa_s=3600)
            copia = time.perf_counter() - t
            op_c = L.n
        D.configura(False)
        drive = mnt / "MyDrive" / "bench" / "dati"
        n_file = sum(1 for f in drive.rglob("*") if f.is_file())
        # runtime nuovo: disco locale vuoto
        dati2 = base / "b" / "dati"
        cache2 = base / "b" / "cache"
        cache2.mkdir(parents=True)
        D.configura(True, "bench", True, str(dati2))
        with Latenza(mnt, latenza, banda) as L:
            t = time.perf_counter()
            D.avvia(str(cache2), stampa=False)
            rip = time.perf_counter() - t
            op_r = L.n
        ok = sum(1 for f in dati2.rglob("*.bin")) == n
        D.configura(False)
        return dict(modo=modo, copia_s=round(copia, 1), ripristino_s=round(rip, 1), op_copia=op_c, op_ripristino=op_r, file_su_drive=n_file, ripristino_completo=ok)
    finally:
        D.configura(False)
        D.ferma(2)
        D._azzera_stato()
        D.CON_DATI, D.DATI_DIR, D.CARTELLA, D.DATI_MAX_FILE_MB = config   # non lasciare la configurazione del banco (cartella «bench», DATI_DIR temporanea)
        if not aveva_colab:
            sys.modules.pop("google.colab", None)                   # non lasciare il finto modulo (falserebbe il rilevamento di Colab)
        D.MONTAGGIO, D.SOGLIA_PICCOLI_MB, D.ETA_MIN_S, D.INTERVALLO_SCANSIONE_S, D.ATTESA_FINE_S, D.LAVORATORI, D.DATI_MAX_TOT_MB = salvato
        shutil.rmtree(base, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", type=int, default=120)
    ap.add_argument("--mb", type=float, default=1.0)
    ap.add_argument("--latenza", type=float, default=0.03, help="secondi per operazione sul Drive simulato (assunzione)")
    ap.add_argument("--banda", type=float, default=20.0, help="MB/s di copia verso e da Drive (assunzione)")
    a = ap.parse_args(argv)
    righe = [esegui(m, a.file, a.mb, a.latenza, a.banda) for m in ("singoli", "archivi")]
    print(f"{a.file} file da {a.mb} MB, latenza {a.latenza * 1000:.0f} ms per operazione, banda {a.banda:.0f} MB/s (assunzioni, Drive simulato)")
    print(f"{'modo':<10}{'copia (s)':>11}{'ripristino (s)':>16}{'operazioni copia':>18}{'operazioni ripr.':>18}{'file su Drive':>15}")
    for r in righe:
        print(f"{r['modo']:<10}{r['copia_s']:>11}{r['ripristino_s']:>16}{r['op_copia']:>18}{r['op_ripristino']:>18}{r['file_su_drive']:>15}")
    return righe


if __name__ == "__main__":
    main()
