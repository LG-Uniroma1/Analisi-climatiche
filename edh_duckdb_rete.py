# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Protezione comune delle letture DuckDB su rete (S3, HTTP): timeout reale, nuovi tentativi a blocchi, connessione nuova per tentativo.

Prima (fino al 18/12/2026) una query DuckDB su S3 (Overture Maps, GBA LoD1) non aveva ne un tempo massimo ne nuovi tentativi: se la rete si bloccava il
notebook restava fermo all'infinito (e in GBA `http_timeout` era dato in millisecondi, mentre DuckDB lo vuole in SECONDI: 120000 s). Ora:
- impostazioni httpfs di DuckDB (nomi verificati in `duckdb_settings()` della versione installata, 2.0.1; riferimento:
  https://duckdb.org/docs/current/configuration/overview): `http_timeout` (secondi per richiesta di lettura/scrittura/connessione), `http_retries` (nuovi
  tentativi su errore di I/O), `http_retry_wait_ms` (attesa tra due tentativi), `http_retry_backoff` (fattore di crescita dell'attesa);
- watchdog: la lettura gira in un thread; oltre `timeout_s` si chiama `con.interrupt()` da un altro thread e, se la lettura non finisce neppure dopo la grazia
  (una lettura bloccata dentro una chiamata di rete non controlla il flag), il thread viene abbandonato (daemon) e la connessione chiusa in un altro thread
  senza attendere: il chiamante riceve `TimeoutRete` e puo continuare;
- nuovi tentativi a blocchi: `tentativi` (3) con attesa crescente `attesa_s` (10, 30, 60 s), SOLO per errori di rete, timeout o interruzione; un errore di
  query (sintassi, colonne, release inesistente: nessun file trovato, HTTP 403/404) non si ripete. Ogni tentativo apre una connessione nuova.
Parametri in Avanzate 5b (OVERTURE_TIMEOUT_S, OVERTURE_TENTATIVI, OVERTURE_ATTESA_S), letti al momento della chiamata. Nessun segreto: nessuna credenziale."""
import re
import socket
import threading
import time

CONFIG = {"timeout_s": 180.0, "tentativi": 3, "attesa_s": (10.0, 30.0, 60.0), "grazia_s": 15.0}
REGIONE_OVERTURE = "us-west-2"
HTTP_RETRY_WAIT_MS = 1000       # attesa iniziale tra due tentativi interni di una richiesta HTTP
HTTP_RETRY_BACKOFF = 2.0        # fattore di crescita di quell'attesa
HTTP_RETRIES = 3                # tentativi interni per richiesta (oltre ai tentativi a blocchi di questo modulo)
HTTP_TIMEOUT_MAX_S = 60         # tetto del timeout di una singola richiesta HTTP
_NON_RIPETERE = re.compile(r"no files found|does not exist|nosuchkey|not found|access ?denied|forbidden|permission|http (?:error|status)?:? ?(?:400|401|403|404|405|410)\b|\b(?:400|401|403|404|410)\b.*http|binder|parser|catalog", re.I)


class TimeoutRete(TimeoutError):
    """La lettura ha superato il tempo massimo (watchdog)."""


class ErroreRete(RuntimeError):
    """Tutti i tentativi sono falliti per errori di rete o timeout. `esiti`: elenco dei tentativi (numero, tipo, motivo)."""

    def __init__(self, messaggio, esiti=None):
        super().__init__(messaggio)
        self.esiti = list(esiti or [])


def configura(timeout_s=None, tentativi=None, attesa_s=None, grazia_s=None):
    """Imposta i valori predefiniti (chiamata da edh_config per la sezione 5b). None = non cambia."""
    if timeout_s is not None:
        CONFIG["timeout_s"] = float(timeout_s)
    if tentativi is not None:
        CONFIG["tentativi"] = max(1, int(tentativi))
    if attesa_s is not None:
        CONFIG["attesa_s"] = tuple(max(0.0, float(a)) for a in attesa_s)
    if grazia_s is not None:
        CONFIG["grazia_s"] = max(0.0, float(grazia_s))
    return dict(CONFIG)


def configurazione():
    return dict(CONFIG)


def classifica(ex):
    """('rete' | 'query', motivo breve). 'rete': timeout, interruzione, connessione, I/O di rete, HTTP 408/429/5xx (si riprova). 'query': tutto il resto (non si riprova)."""
    nome = type(ex).__name__
    msg = str(ex).strip().replace("\n", " ")
    breve = f"{nome}: {msg[:160]}" if msg else nome
    if isinstance(ex, TimeoutError):          # include TimeoutRete e socket.timeout
        return "rete", "timeout" if isinstance(ex, TimeoutRete) else f"timeout ({breve})"
    if isinstance(ex, (ConnectionError, socket.gaierror)):
        return "rete", f"errore di rete ({breve})"
    if nome == "InterruptException":
        return "rete", "interruzione della query"
    if nome in {"HTTPException", "IOException"} or (nome == "Error" and type(ex).__module__.startswith("duckdb")):
        if _NON_RIPETERE.search(msg) and not re.search(r"\b(?:408|429|500|502|503|504)\b", msg):
            return "query", breve
        return "rete", f"errore di rete ({breve})"
    return "query", breve


class Tentativo:
    """Contesto di un tentativo: la funzione protetta registra come interromperlo (`su_interruzione`) e cosa chiudere (`su_chiusura`)."""

    def __init__(self):
        self._int, self._chiudi = [], []

    def su_interruzione(self, f):
        self._int.append(f)

    def su_chiusura(self, f):
        self._chiudi.append(f)

    def interrompi(self):
        for f in list(self._int):
            try:
                f()
            except Exception:
                pass

    def chiudi(self):
        for f in list(self._chiudi):
            try:
                f()
            except Exception:
                pass


def _una_volta(fn, timeout_s, grazia_s):
    ctx, esito = Tentativo(), {}

    def lavora():
        try:
            esito["valore"] = fn(ctx)
        except BaseException as ex:      # noqa: BLE001 - riportata al chiamante
            esito["errore"] = ex
        finally:
            ctx.chiudi()

    th = threading.Thread(target=lavora, daemon=True, name="edh-duckdb-rete")
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        ctx.interrompi()
        th.join(grazia_s)
        if th.is_alive():        # bloccata in una chiamata di rete: la si abbandona e si chiude la connessione senza attendere
            threading.Thread(target=ctx.chiudi, daemon=True).start()
        if "valore" in esito and "errore" not in esito:
            return esito["valore"]
        raise TimeoutRete(f"nessuna risposta entro {timeout_s:g} s")
    if "errore" in esito:
        raise esito["errore"]
    return esito.get("valore")


def esegui_protetto(fn, timeout_s=None, tentativi=None, attesa_s=None, etichetta="Overture", grazia_s=None, stampa=True, sleep=time.sleep, registro=None,
                    prima_di_riprovare=None):
    """Valore di fn(ctx) con watchdog e nuovi tentativi (solo errori di rete/timeout/interruzione, connessione nuova a ogni tentativo: la apre fn).
    Prima di ogni tentativo successivo al primo stampa «<etichetta>: tentativo 2 di 3 dopo timeout di 180 s (attesa 10 s)» e attende `attesa_s[k]`.
    registro: dict riempito con timeout_s, tentativi_max, tentativi_fatti, esiti. Errore di query: rilanciato subito. Tutti i tentativi falliti: ErroreRete."""
    t_s = float(CONFIG["timeout_s"] if timeout_s is None else timeout_s)
    n = max(1, int(CONFIG["tentativi"] if tentativi is None else tentativi))
    att = tuple(CONFIG["attesa_s"] if attesa_s is None else attesa_s) or (0.0,)
    gr = float(CONFIG["grazia_s"] if grazia_s is None else grazia_s)
    esiti = []
    reg = registro if registro is not None else {}
    reg.update(timeout_s=t_s, tentativi_max=n, tentativi_fatti=0, esiti=esiti)
    for k in range(1, n + 1):
        reg["tentativi_fatti"] = k
        try:
            v = _una_volta(fn, t_s, gr)
            esiti.append({"tentativo": k, "esito": "ok"})
            return v
        except Exception as ex:
            tipo, motivo = classifica(ex)
            if isinstance(ex, TimeoutRete):
                motivo = f"timeout di {t_s:g} s"
            esiti.append({"tentativo": k, "esito": tipo, "motivo": motivo})
            if tipo != "rete":
                raise
            if k >= n:
                raise ErroreRete(f"{etichetta}: {n} tentativi falliti per errori di rete o timeout; ultimo: {motivo}", esiti) from ex
            if prima_di_riprovare is not None:
                try:
                    prima_di_riprovare()
                except Exception:
                    pass
            w = float(att[min(k - 1, len(att) - 1)])
            if stampa:
                print(f"{etichetta}: tentativo {k + 1} di {n} dopo {motivo} (attesa {w:g} s)", flush=True)
            if w > 0:
                sleep(w)
    raise AssertionError("non raggiungibile")      # pragma: no cover


def impostazioni_http(timeout_s=None):
    """Dizionario delle impostazioni httpfs di DuckDB (nomi esatti di duckdb_settings): http_timeout in SECONDI per richiesta, tetto 60 s e comunque <= timeout_s."""
    t = float(CONFIG["timeout_s"] if timeout_s is None else timeout_s)
    return {"http_timeout": int(max(5, min(HTTP_TIMEOUT_MAX_S, t / 3.0))), "http_retries": HTTP_RETRIES, "http_retry_wait_ms": HTTP_RETRY_WAIT_MS,
            "http_retry_backoff": HTTP_RETRY_BACKOFF}


def connetti(timeout_s=None, regione=None, estensioni=("httpfs",)):
    """Connessione DuckDB nuova con httpfs caricata e le impostazioni di rete. Ogni impostazione non disponibile e ignorata (versioni diverse di DuckDB)."""
    import duckdb
    con = duckdb.connect()
    for e in estensioni:
        try:
            con.execute(f"INSTALL {e}")
            con.execute(f"LOAD {e}")
        except Exception:
            pass
    for k, v in impostazioni_http(timeout_s).items():
        try:
            con.execute(f"SET {k}={v}")
        except Exception:
            pass
    if regione:
        try:
            con.execute(f"SET s3_region='{regione}'")
        except Exception:
            pass
    return con


def esegui_sql(sql, timeout_s=None, regione=None, connessione=None, **kw):
    """DataFrame di `sql` con protezione completa: a ogni tentativo una connessione nuova (connetti, oppure `connessione(timeout_s)` per i test), interrotta e chiusa dal watchdog."""
    apri = connessione or (lambda t: connetti(t, regione))
    t_s = float(CONFIG["timeout_s"] if timeout_s is None else timeout_s)

    def una(ctx):
        con = apri(t_s)
        ctx.su_interruzione(con.interrupt)
        ctx.su_chiusura(con.close)
        return con.execute(sql).df()
    return esegui_protetto(una, timeout_s=t_s, **kw)
