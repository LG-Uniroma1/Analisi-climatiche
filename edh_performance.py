# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Profilazione della pipeline: ExecutionRecorder registra durata, stato e cache hit/miss per fase e scrive performance.json associato al run_id.

Non e un gancio permanente: si passa un recorder (o lo crea run_pipeline) e le funzioni lo usano solo se presente. Le fasi sono nidificabili e ogni fase conserva
la durata, l'esito ('ok' o 'errore' con il solo tipo e un messaggio ripulito), le variazioni dei contatori di edh_cache (anni letti da disco = hit, scaricati = miss)
e le informazioni semplici passate dal chiamante (anni, celle). Il messaggio d'errore e i parametri non contengono token: chiavi sospette sono scartate, le
query degli URL e le coppie chiave=valore di tipo token/password sono sostituite da <omesso>. Nessun tempo e un benchmark: sono misure di una singola esecuzione.
"""
import contextlib
import re
import time
from pathlib import Path
from datetime import datetime, timezone

import edh_cronometri as CR
import edh_metadata as MD

SCHEMA_VERSION = 1
_SEGRETO = re.compile(r"(?i)\b(token|secret|password|passwd|api[_-]?key|apikey|authorization|bearer)\b\s*[=:]?\s*\S+")
_QUERY = re.compile(r"\?[^\s\"']+")


def pulisci(testo, max_len=200):
    """Rimuove da un messaggio coppie chiave=valore sospette e le query degli URL; tronca a max_len caratteri."""
    t = _QUERY.sub("?<omesso>", str(testo))
    t = _SEGRETO.sub(lambda m: m.group(1) + "=<omesso>", t)
    return t[:max_len]


def _cache_stats():
    try:
        import edh_cache
        return edh_cache.stats()
    except Exception:
        return None


def _monitore():
    try:
        import edh_memoria
        return edh_memoria.MonitorePicco(0.05)
    except Exception:
        return None


class ExecutionRecorder:
    """Registra le fasi di un'esecuzione. Uso: with rec.fase('estrazione', anni=40): ...; rec.salva(cartella)."""

    def __init__(self, run_id=None, clock=time.perf_counter, memoria=True, stampa_ram=False):
        self.run_id = run_id or MD.new_run_id()
        self._clock = clock
        self._t0 = clock()
        self.creato_il = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.fasi = []
        self.note = {}
        self._livello = 0
        self.memoria = bool(memoria)         # AC-11: RSS all'inizio, al picco e alla fine di ogni fase (campionata; MB)
        self.stampa_ram = bool(stampa_ram)   # stampa una riga [RAM] per fase (notebook)

    @contextlib.contextmanager
    def fase(self, nome, **info):
        inizio = self._clock()
        c0 = _cache_stats()
        k0 = CR.totali()
        voce = {"fase": str(nome), "inizio_s": round(inizio - self._t0, 6), "livello": self._livello, "stato": "ok"}
        voce.update(MD.parametri_sicuri(info))
        self.fasi.append(voce)
        self._livello += 1
        mon = _monitore() if self.memoria else None
        if mon is not None:
            mon.__enter__()
        try:
            yield voce
        except BaseException as e:
            voce["stato"] = "errore"
            voce["errore"] = {"tipo": type(e).__name__, "messaggio": pulisci(e)}
            raise
        finally:
            self._livello -= 1
            voce["durata_s"] = round(self._clock() - inizio, 6)
            if mon is not None:
                mon.__exit__(None, None, None)
                if mon.picco_mb is not None:
                    voce["rss_inizio_mb"], voce["rss_picco_mb"], voce["rss_fine_mb"] = round(mon.inizio_mb, 1), round(mon.picco_mb, 1), round(mon.fine_mb, 1)
                    if self.stampa_ram:
                        print(f"[RAM] fase {voce['fase']}: processo {mon.inizio_mb:,.0f} -> picco {mon.picco_mb:,.0f} MB -> fine {mon.fine_mb:,.0f} MB ({voce['durata_s']:.1f} s)")
            c1 = _cache_stats()
            if c0 is not None and c1 is not None:
                d = {k: (round(c1[k] - c0[k], 3) if isinstance(c1[k], float) else c1[k] - c0[k]) for k in c1}
                if any(d.values()):
                    voce["cache"] = d
            voce_sotto = self._sotto_tempi(c0, c1, k0)
            if voce_sotto:
                voce["sotto_tempi_s"] = voce_sotto

    @staticmethod
    def _sotto_tempi(c0, c1, k0):
        """Sotto-tempi della fase (s): download (SOMMA dei tempi dei thread di rete: con download paralleli puo superare la durata della fase),
        download_parete (tempo reale passato in rete: apertura del dataset, download e scrittura dei blocchi), lettura_cache (SOLO lettura dei file gia su disco; dal 14/12/2026
        non include piu il download), e calcolo UTCI / Tmr / ombra (edh_cronometri)."""
        out = {}
        if c0 is not None and c1 is not None:
            for k, nome in (("secondi_download", "download"), ("secondi_download_parete", "download_parete"), ("secondi_lettura_cache", "lettura_cache")):
                if k in c1:
                    out[nome] = c1[k] - c0.get(k, 0.0)
        for k, v in CR.totali().items():
            out[k] = v - k0.get(k, 0.0)
        return {k: round(v, 3) for k, v in out.items() if v > 0.0005}

    def sotto_tempi_totale(self):
        """Somma dei sotto-tempi delle sole fasi di livello 0, per nome di fase: {fase: {sotto_tempo: s}}."""
        tot = {}
        for f in self.fasi:
            if f["livello"] == 0 and f.get("sotto_tempi_s"):
                d = tot.setdefault(f["fase"], {})
                for k, v in f["sotto_tempi_s"].items():
                    d[k] = round(d.get(k, 0.0) + v, 3)
        return tot

    def nota(self, chiave, valore):
        """Informazione libera sull'esecuzione (valori semplici; chiavi sospette scartate)."""
        self.note.update(MD.parametri_sicuri({chiave: valore}))

    def tempi_per_fase(self):
        """Somma delle durate per nome di fase (solo le fasi concluse)."""
        out = {}
        for f in self.fasi:
            if "durata_s" in f:
                out[f["fase"]] = round(out.get(f["fase"], 0.0) + f["durata_s"], 6)
        return out

    def cache_totale(self):
        """Somma delle variazioni dei contatori di cache delle fasi di livello 0 (le fasi annidate sono gia incluse nella fase che le contiene)."""
        tot = {}
        for f in self.fasi:
            if f["livello"] == 0:
                for k, v in (f.get("cache") or {}).items():
                    tot[k] = tot.get(k, 0) + v
        return tot

    def to_dict(self):
        errori = [f for f in self.fasi if f["stato"] == "errore"]
        return {"schema_version": SCHEMA_VERSION, "run_id": self.run_id, "creato_il": self.creato_il, "durata_totale_s": round(self._clock() - self._t0, 6),
                "stato": "errore" if errori else "ok", "tempi_per_fase_s": self.tempi_per_fase(), "cache": self.cache_totale(), "sotto_tempi_per_fase_s": self.sotto_tempi_totale(), "fasi": self.fasi, "note": self.note,
                "avvertenza": "misure di una sola esecuzione, non un benchmark"}

    def salva(self, outdir, name="performance.json"):
        """Scrive performance.json (scrittura atomica, senza NaN) nella cartella; ritorna il percorso."""
        return MD.write_json_atomic(Path(outdir) / name, self.to_dict())


def fase(rec, nome, **info):
    """Fase del recorder se presente, altrimenti un contesto che non fa nulla (le funzioni accettano recorder=None)."""
    return rec.fase(nome, **info) if rec is not None else contextlib.nullcontext()
