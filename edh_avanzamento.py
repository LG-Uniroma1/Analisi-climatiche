# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Avanzamento a video: download della cache (celle 6-1 e 13-1) e fasi della pipeline (cella 6 e 13).

Due classi, nessuna dipendenza dal calcolo scientifico (i risultati non cambiano mai):
  Avanzamento        download per blocco (modello storico, futuro, radiazione standard, ERA5): anni completati su totali, MB scaricati,
                     velocita media, tempo residuo stimato dalla media degli anni gia completati, percentuale, totale su tutti i blocchi.
                     Si collega a edh_cache con edh_cache.con_avanzamento(av); funziona anche con i download in parallelo (un anno e
                     completato quando tutti i suoi pezzi sono scritti su disco; la scrittura e di un solo thread).
  FasiAvanzamento    callback per edh_performance.ExecutionRecorder(progresso=...): fasi con percentuale e tempo (lettura per anno N/M,
                     indicatori, correzione di quota, albedo, radiazione, rischio, esportazione).
Uscita: in Colab/Jupyter una sola riga che si aggiorna (ritorno a capo senza nuova riga); altrove (script, log, test) una riga all'inizio e alla
fine di ogni blocco e al piu una ogni `intervallo_s` secondi (30 predefiniti) tra i due.
I MB sono la dimensione non compressa in memoria dei blocchi letti da EDH (il file .nc su disco e piu piccolo): sono una misura di avanzamento, non di rete.
Il tempo residuo e una stima (media dei primi anni), non una promessa: la rete di EDH puo accelerare o rallentare.
"""
import sys
import time


def e_interattivo():
    """True in Colab o in un kernel Jupyter/IPython: li la riga con ritorno a capo si aggiorna. In uno script o con l'uscita su file False."""
    if "google.colab" in sys.modules:
        return True
    try:
        from IPython import get_ipython
        ip = get_ipython()
        return bool(ip is not None and ip.__class__.__name__ == "ZMQInteractiveShell")
    except Exception:
        return False


def formatta_durata(s):
    """Durata leggibile e corta: 45 s, 3 min 05 s, 1 h 12 min. None -> 'n.d.'."""
    if s is None or s != s or s < 0:
        return "n.d."
    s = int(round(s))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


def _pct(fatti, totale):
    return int(round(100.0 * fatti / totale)) if totale else 100


class Scrittore:
    """Scrive righe di avanzamento. interattivo=None: rileva da solo (e_interattivo). out(testo) scrive sul flusso (predefinito sys.stdout)."""

    def __init__(self, interattivo=None, out=None, clock=time.monotonic, intervallo_s=30.0):
        self.interattivo = e_interattivo() if interattivo is None else bool(interattivo)
        self._out = out or self._stdout
        self._clock = clock
        self.intervallo_s = float(intervallo_s)
        self._aperta = False            # riga interattiva in corso (senza a capo)
        self._larghezza = 0
        self._ultimo = None             # istante dell'ultima riga non interattiva

    @staticmethod
    def _stdout(testo):
        sys.stdout.write(testo)
        sys.stdout.flush()

    def a_capo(self):
        """Chiude la riga che si aggiorna (se aperta): da chiamare prima di ogni altra stampa."""
        if self._aperta:
            self._out("\n")
            self._aperta = False
            self._larghezza = 0

    def riga(self, testo, definitiva=False):
        """definitiva=True: riga che resta nel log (inizio, fine). Altrimenti: aggiornamento (interattivo = sostituisce; altrove al piu ogni intervallo_s)."""
        if self.interattivo:
            pad = " " * max(0, self._larghezza - len(testo))
            self._out("\r" + testo + pad)
            self._larghezza = len(testo)
            self._aperta = True
            if definitiva:
                self.a_capo()
            return True
        adesso = self._clock()
        if not definitiva and self._ultimo is not None and adesso - self._ultimo < self.intervallo_s:
            return False
        self._ultimo = adesso
        self._out(testo + "\n")
        return True


class Blocco:
    """Download di un blocco (un esperimento e una griglia): conta gli anni quando tutti i pezzi dell'anno sono scritti."""

    def __init__(self, padre, etichetta, pezzi):
        self.padre, self.etichetta = padre, etichetta
        self.pezzi = dict(pezzi)                 # anno -> pezzi ancora da scrivere
        self.anni_totali = len(self.pezzi)
        self.fatti = 0
        self.mb = 0.0
        self.t0 = padre._clock()
        self._chiuso = False

    def scritto(self, anni, mb=0.0):
        """Un pezzo scritto su disco che copre gli `anni`; mb = dimensione non compressa del pezzo (ripartita tra gli anni)."""
        anni = list(anni)
        self.mb += float(mb)
        for y in anni:
            if y in self.pezzi:
                self.pezzi[y] -= 1
                if self.pezzi[y] == 0:
                    self.fatti += 1
                    self.padre._anno_fatto()
        self.padre._mb += float(mb)
        self.padre._aggiorna(self, definitiva=False)

    def linea(self):
        el = max(1e-9, self.padre._clock() - self.t0)
        vel = self.mb / el
        resid = (el / self.fatti) * (self.anni_totali - self.fatti) if self.fatti else None
        s = (f"[scarico] {self.etichetta}: {self.fatti}/{self.anni_totali} anni ({_pct(self.fatti, self.anni_totali)}%) | {self.mb:.0f} MB | "
             f"{vel:.1f} MB/s | trascorso {formatta_durata(el)} | residuo ~ {formatta_durata(resid) if self.fatti < self.anni_totali else '0 s'}")
        p = self.padre
        if p.anni_totali_globali and p.anni_totali_globali != self.anni_totali:
            s += f" | totale {p._fatti_globali}/{p.anni_totali_globali} ({_pct(p._fatti_globali, p.anni_totali_globali)}%) ~ {formatta_durata(p.residuo_globale())}"
        return s

    def chiudi(self, errore=False):
        if self._chiuso:
            return
        self._chiuso = True
        testo = self.linea()
        if errore:
            testo += " | INTERROTTO: quanto e gia scritto resta in cache e alla ripartenza si salta"
        self.padre._scrittore.riga(testo, definitiva=True)


class Avanzamento:
    """Avanzamento dei download su piu blocchi. anni_totali: anni da scaricare in tutto (stima globale; facoltativo, dai piani della cella)."""

    def __init__(self, anni_totali=None, scrittore=None, clock=time.monotonic, interattivo=None, intervallo_s=30.0, out=None):
        self._clock = clock
        self._scrittore = scrittore or Scrittore(interattivo=interattivo, out=out, clock=clock, intervallo_s=intervallo_s)
        self.anni_totali_globali = int(anni_totali or 0)
        self._fatti_globali = 0
        self._mb = 0.0
        self._t0 = None
        self.blocchi = []

    def a_capo(self):
        self._scrittore.a_capo()

    def _anno_fatto(self):
        self._fatti_globali += 1

    def residuo_globale(self):
        if not self._fatti_globali or not self.anni_totali_globali or self._t0 is None:
            return None
        el = self._clock() - self._t0
        return (el / self._fatti_globali) * max(0, self.anni_totali_globali - self._fatti_globali)

    def blocco(self, etichetta, pezzi):
        """Apre un blocco: pezzi = {anno: numero di pezzi da scrivere}. Stampa la riga di inizio."""
        if self._t0 is None:
            self._t0 = self._clock()
        b = Blocco(self, etichetta, pezzi)
        self.blocchi.append(b)
        self._scrittore.a_capo()
        self._scrittore.riga(f"[scarico] {etichetta}: {b.anni_totali} anni da scaricare", definitiva=True)
        return b

    def _aggiorna(self, blocco, definitiva=False):
        self._scrittore.riga(blocco.linea(), definitiva=definitiva)

    def riepilogo(self):
        """Dizionario per i test e per il riepilogo finale."""
        el = (self._clock() - self._t0) if self._t0 is not None else 0.0
        return {"anni": self._fatti_globali, "mb": round(self._mb, 1), "secondi": round(el, 1), "blocchi": len(self.blocchi)}

    def stampa_riepilogo(self):
        r = self.riepilogo()
        self._scrittore.a_capo()
        self._scrittore.riga(f"[scarico] completato: {r['anni']} anni scaricati, {r['mb']:.0f} MB in {formatta_durata(r['secondi'])}", definitiva=True)


ETICHETTE = {"lettura": "lettura per anno", "indicatori": "indicatori per anno", "correzione_quota": "correzione di quota per anno",
             "radiazione": "radiazione per anno", "albedo": "albedo per anno"}
FASI_ETICHETTE = {"zone": "zone", "estrazione": "estrazione", "indicatori": "indicatori", "correzione_quota": "correzione di quota",
                  "albedo_coppie": "albedo", "radiazione": "radiazione", "rischio": "rischio", "sensibilita": "sensibilita", "export": "esportazione", "validazione_era5": "validazione ERA5"}


class FasiAvanzamento:
    """Callback per ExecutionRecorder(progresso=...): stampa fasi con percentuale e tempo.
    fasi_previste: numero di fasi di primo livello attese (percentuale complessiva); se None si stampa solo la percentuale della fase.
    Formato: «[pipeline] fase 3/9 indicatori: indicatori per anno 17/49 (35%) | fase 35% | complessivo 28% | trascorso 2 min 10 s | residuo ~ 4 min»."""

    def __init__(self, fasi_previste=None, prefisso="pipeline", scrittore=None, clock=time.monotonic, interattivo=None, intervallo_s=30.0, out=None):
        self._clock = clock
        self._s = scrittore or Scrittore(interattivo=interattivo, out=out, clock=clock, intervallo_s=intervallo_s)
        self.fasi_previste = int(fasi_previste) if fasi_previste else None
        self.prefisso = prefisso
        self.t0 = None
        self.n_fase = 0
        self.fase = None
        self.t_fase = None
        self.contatori = {}

    def __call__(self, ev):
        e = ev.get("evento")
        if e == "inizio" and ev.get("livello") == 0:
            if self.t0 is None:
                self.t0 = self._clock()
            self.n_fase += 1
            self.fase, self.t_fase, self.contatori = ev["fase"], self._clock(), {}
            self._s.a_capo()
            self._s.riga(self._testo(None), definitiva=True)
        elif e == "fine" and ev.get("livello") == 0:
            self._s.a_capo()
            t = formatta_durata(ev.get("durata_s"))
            if ev.get("stato", "ok") != "errore":
                self._s.riga(f"[{self.prefisso}] fase {self._n()} {self._nome(ev['fase'])}: fatto in {t} (100%)" + self._coda_complessiva(finita=True), definitiva=True)
            else:
                self._s.riga(f"[{self.prefisso}] fase {self._n()} {self._nome(ev['fase'])}: ERRORE dopo {t}", definitiva=True)
            self.fase = None
        elif e in ("piano", "avanza") and self.fase is not None:
            self.contatori[ev["nome"]] = (ev.get("fatti", 0), ev.get("totale"))
            self._s.riga(self._testo(ev["nome"]), definitiva=False)

    # ---- testi
    def _n(self):
        return f"{self.n_fase}/{self.fasi_previste}" if self.fasi_previste else str(self.n_fase)

    @staticmethod
    def _nome(f):
        return FASI_ETICHETTE.get(f, str(f).replace("_", " "))

    def _frazione_fase(self, nome):
        if nome and self.contatori.get(nome, (0, None))[1]:
            f, t = self.contatori[nome]
            return min(1.0, f / t)
        return None

    def _coda_complessiva(self, finita=False, frac_fase=None):
        if not self.fasi_previste:
            return ""
        base = self.n_fase - (0 if finita else 1)
        tot = min(1.0, (base + (frac_fase or 0.0)) / self.fasi_previste)
        return f" | complessivo {int(round(100 * tot))}%"

    def _testo(self, nome):
        s = f"[{self.prefisso}] fase {self._n()} {self._nome(self.fase)}"
        frac = self._frazione_fase(nome)
        if nome and nome in self.contatori:
            f, t = self.contatori[nome]
            s += f": {ETICHETTE.get(nome, nome)} {f}/{t}" if t else f": {ETICHETTE.get(nome, nome)} {f}"
            if frac is not None:
                s += f" ({int(round(100 * frac))}%)"
        else:
            s += ": inizio"
        s += self._coda_complessiva(frac_fase=frac)
        el = self._clock() - (self.t_fase or self._clock())
        s += f" | fase {formatta_durata(el)}"
        if frac:                                                  # tempo residuo della fase dalla media delle unita gia fatte
            s += f" | residuo ~ {formatta_durata(el / frac * (1 - frac))}"
        if self.t0 is not None:
            s += f" | totale {formatta_durata(self._clock() - self.t0)}"
        return s
