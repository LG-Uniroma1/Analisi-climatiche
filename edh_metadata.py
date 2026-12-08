"""Metadati condivisi dei risultati: manifest unico e completo, serializzazione sicura dei pesi, scrittura atomica.

Il manifest (pipeline_manifest.json) e costruito da build_manifest a partire da cio che la pipeline ha davvero calcolato, senza dipendere dal report
e senza leggere il manifest di un'esecuzione precedente: un nuovo run produce un manifest nuovo e completo (schema_version, run_id, stato del rischio,
pesi, sensibilita). Il documento si scrive con write_json_atomic (file temporaneo unico nella stessa cartella, poi sostituzione): un errore di scrittura
non distrugge il manifest precedente. La serializzazione rifiuta NaN e Infinity (diventano null con sanitize) e non salva mai token o credenziali.
Provato solo con dati sintetici.
"""
import json
import math
import os
import platform
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

SCHEMA_VERSION = 1
NOTE = ("I pesi e gli intervalli di normalizzazione sono scelte del valutatore e non sono stati validati con dati reali; i valori predefiniti sono segnaposto. "
        "L'analisi di sensibilita mostra come cambia il rischio variando i pesi attorno a quelli scelti.")
_SEGRETI = ("token", "secret", "password", "passwd", "api_key", "apikey", "credential", "authorization")


def new_run_id():
    """Identificativo di un'esecuzione: data e ora UTC piu 8 caratteri casuali (unico anche per esecuzioni nello stesso secondo)."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]


def sanitize(x):
    """Converte in tipi JSON: NaN e Infinity diventano None, numpy e pandas diventano tipi Python, tuple e insiemi liste, percorsi testo."""
    if x is None or isinstance(x, (str, bool)):
        return x
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, dict):
        return {str(k): sanitize(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        return [sanitize(v) for v in (sorted(x, key=str) if isinstance(x, (set, frozenset)) else x)]
    if isinstance(x, np.ndarray):
        return [sanitize(v) for v in x.tolist()]
    if isinstance(x, (pd.Timestamp, datetime)):
        return x.isoformat() if not pd.isna(x) else None
    if isinstance(x, pd.Series):
        return sanitize(x.to_dict())
    if x is pd.NA or x is pd.NaT:
        return None
    return str(x)


def dumps(data):
    """JSON con indent 2, senza NaN ne Infinity (ValueError se restano dopo sanitize, che non dovrebbe succedere)."""
    return json.dumps(sanitize(data), indent=2, ensure_ascii=False, allow_nan=False)


def write_json_atomic(path, data):
    """Scrive data in path con file temporaneo unico nella stessa cartella e sostituzione atomica. Se la serializzazione o la scrittura falliscono, il file precedente resta intatto
    e il temporaneo viene rimosso. Ritorna il percorso."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    testo = dumps(data)                                    # prima di toccare il disco: un errore di serializzazione non lascia nulla
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(testo)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return p


def parametri_sicuri(d):
    """Copia di un dizionario di parametri senza chiavi che sembrano segreti (token, password, chiavi API) e con i valori non semplici
    (dataset, geometrie, funzioni) sostituiti dal nome del tipo."""
    out = {}
    for k, v in (d or {}).items():
        if any(s in str(k).lower() for s in _SEGRETI):
            continue
        out[str(k)] = _valore_semplice(v)
    return out


def _valore_semplice(v):
    if v is None or isinstance(v, (str, bool, int, float, np.integer, np.floating, Path)):
        return sanitize(v)
    if isinstance(v, (list, tuple, set, frozenset)):
        return [_valore_semplice(x) for x in v]
    if isinstance(v, dict):
        return parametri_sicuri(v)
    return f"<{type(v).__name__}>"


def software_info():
    """Versioni di Python e delle librerie principali e, se il codice e in un repository git, l'hash del commit (None altrimenti)."""
    info = {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__}
    try:
        info["git_sha"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(Path(__file__).resolve().parent), capture_output=True, text=True, timeout=5, check=True).stdout.strip() or None
    except Exception:
        info["git_sha"] = None
    return info


def _norm_text(spec):
    if spec.get("norm") == "absolute":
        return f"assoluta {float(spec['lo']):g}-{float(spec['hi']):g}" + (" (inversa)" if spec.get("direction", 1) < 0 else "")
    return "relativa tra le zone" + (" (inversa)" if spec.get("direction", 1) < 0 else "")


def ev_diag_table(risk):
    """Tabella lunga dei pesi effettivi di E e V (una riga per zona e componente: zone_id, componente, gruppo, punteggio, peso_configurato, peso_effettivo, stato)
    da risk.attrs['ev_diag'] (edh_risk_norm.ev_diagnostics); None se il rischio non la contiene."""
    d = (getattr(risk, "attrs", None) or {}).get("ev_diag")
    if not d:
        return None
    t = pd.DataFrame({"gruppo": d["gruppo"], "punteggio": d["component_scores"], "peso_configurato": d["configured_weights"],
                      "peso_effettivo": d["effective_weights"], "stato": d["quality_flags"]})
    return t.reset_index()


def pesi_effettivi_riepilogo(risk):
    """Riepilogo per componente dei pesi effettivi: pesi configurati, zone usate ed escluse con il motivo, minimo, massimo e media del peso effettivo. None senza diagnostica."""
    t = ev_diag_table(risk)
    if t is None:
        return None
    out = {}
    for k, g in t.groupby("componente", sort=False):
        valide = g["punteggio"].notna()
        out[k] = {"gruppo": g["gruppo"].iloc[0], "peso_configurato": float(g["peso_configurato"].iloc[0]), "zone": int(len(g)), "zone_usate": int(valide.sum()),
                  "zone_escluse": int((~valide).sum()), "stati": {s: int(n) for s, n in g["stato"].value_counts().items()},
                  "peso_effettivo_min": float(g["peso_effettivo"].min()), "peso_effettivo_max": float(g["peso_effettivo"].max()), "peso_effettivo_medio": float(g["peso_effettivo"].mean())}
    return out


def weights_dict(risk, sens_n=None, sens_spread=None):
    """Pesi e intervalli realmente usati da un rischio calcolato (da risk.attrs): dizionario serializzabile in JSON."""
    at = getattr(risk, "attrs", None) or {}
    hz, used, ev = at.get("hazard_cfg") or {}, at.get("hazard_used_exact") or at.get("hazard_used") or {}, at.get("ev_spec") or {}
    out = {"nota": NOTE, "metodo": at.get("method"),
           "pericolo": {k: {"peso_inserito": float(v[0]), "peso_usato": float(used.get(k, 0.0)), "intervallo": [float(v[1][0]), float(v[1][1])]} for k, v in hz.items()},
           "pericolo_esclusi": list(at.get("hazard_missing") or []), "esposizione_vulnerabilita": {}}
    for g in ("E", "V"):
        ks = [k for k, v in ev.items() if v.get("group") == g]
        tot = sum(float(ev[k]["weight"]) for k in ks) or 1.0
        for k in ks:
            out["esposizione_vulnerabilita"][k] = {"gruppo": g, "peso_inserito": float(ev[k]["weight"]), "peso_usato": float(ev[k]["weight"]) / tot, "normalizzazione": _norm_text(ev[k])}
    if at.get("hazard_requested") is not None:          # configurazione richiesta, eseguita ed esclusa (con motivo), pesi e range originali conservati senza arrotondamento
        out["pericolo_richiesto"] = at["hazard_requested"]
        out["pericolo_effettivo"] = at.get("hazard_effective")
        out["pericolo_esclusi_dettaglio"] = at.get("hazard_missing_detail") or {}
        out["pericolo_non_richiesto"] = list(at.get("hazard_not_requested") or [])
        out["pericolo_qualita"] = at.get("hazard_quality") or {}
    eff = pesi_effettivi_riepilogo(risk)
    if eff is not None:
        out["pesi_effettivi"] = eff
        out["pesi_effettivi_nota"] = ("peso_usato sopra e il riparto teorico del gruppo; il peso applicato in ogni zona e il peso effettivo (rinormalizzato sulle componenti valide della zona), "
                                      "per zona in pesi_effettivi_zone.csv")
    if at.get("modello") == "multi":
        import edh_report_sottoindici as RS
        out["modello"] = "multi"
        out["multi"] = RS.pesi_dict(risk)
    if sens_n is not None or sens_spread is not None:
        out["sensibilita"] = {"estrazioni": sens_n, "scarto": sens_spread}
    return out


def build_manifest(res, risk_out=None, env_checks=None, run_id=None, params=None, contract=None, artifacts=None):
    """Manifest completo di UN'esecuzione, costruito solo da cio che e stato calcolato (nessun dato letto da file precedenti).

    risk_status: 'not_requested' se il rischio non e stato calcolato; 'computed' altrimenti (con pesi_rischio e sensibilita). params: parametri dell'esecuzione
    (passati da parametri_sicuri: mai token). contract: dizionario del contratto dati (edh_contract.manifest()). artifacts: elenco dei file scritti.
    """
    risk = (risk_out or {}).get("risk") if risk_out else None
    computed = risk is not None and len(risk) > 0
    sens = (risk_out or {}).get("sensitivity") if risk_out else None
    p = parametri_sicuri(params)
    man = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id or new_run_id(),
        "creato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "software": software_info(),
        "contract": contract if contract is not None else {},
        "windows": (res or {}).get("windows"),
        "env_checks": list(env_checks) if env_checks is not None else [],
        "parametri": p,
        "risk_status": "computed" if computed else "not_requested",
    }
    if computed:
        n = p.get("sens_n") if sens is not None else None
        sp = p.get("sens_spread") if sens is not None else None
        man["pesi_rischio"] = weights_dict(risk, n, sp)
        man["sensibilita"] = {"calcolata": sens is not None, "n": n, "spread": sp, "seed": p.get("sens_seed") if sens is not None else None}
    else:
        man["sensibilita"] = {"calcolata": False, "n": None, "spread": None, "seed": None}
    rs = (res or {}).get("regole_spaziali")   # map_selection_rule e aggregation_rule separate (AC-09)
    if rs is None and res and "ind_h" in res:
        import edh_pesature
        rs = edh_pesature.regole_predefinite(res)
    if rs is not None:
        man["regole_spaziali"] = sanitize(rs)
    if (res or {}).get("radiazione_risoluzione") is not None:
        man["radiazione_risoluzione"] = sanitize(res["radiazione_risoluzione"])
    if artifacts is not None:
        man["artifacts"] = list(artifacts)
    return man
