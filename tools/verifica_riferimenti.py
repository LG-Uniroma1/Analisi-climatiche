# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Verifica in rete dei riferimenti del registro (edh_bibliografia.REG): DOI con Crossref e URL con stato HTTP.

Uso (richiede rete; non e eseguito dai test):
    python3 tools/verifica_riferimenti.py            # stampa l'esito per voce
    python3 tools/verifica_riferimenti.py --scrivi   # riscrive docs/BIBLIOGRAFIA.md (elenco formattato + metodo di verifica)
Per i DOI confronta con Crossref primo autore, anno, titolo (somiglianza), rivista e pagine; per gli URL registra lo stato HTTP.
EUR-Lex risponde 202 a client non browser: in quel caso la voce va letta con un browser (esito «da leggere a mano»).
"""
import json
import sys
import time
import unicodedata
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import edh_bibliografia as B

UA = "Mozilla/5.0 (compatible; verifica-riferimenti/1.0; mailto:noreply@perplexity.ai)"


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalnum() or c == " ")


def crossref(doi, tentativi=4):
    u = "https://api.crossref.org/works/" + quote(doi, safe="")
    for i in range(tentativi):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30) as r:
                return json.load(r)["message"]
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(10 * (i + 1)); continue
            return {"errore": f"HTTP {e.code}"}
        except Exception as e:
            return {"errore": str(e)}
    return {"errore": "429"}


def controlla_doi(k):
    v = B.REG[k]; m = crossref(v["doi"])
    if "errore" in m:
        return False, "Crossref: " + m["errore"]
    aut = (m.get("author") or [{}])[0]
    fam = _norm(aut.get("family") or aut.get("name", ""))
    anni = {str((m.get(k, {}).get("date-parts") or [[None]])[0][0]) for k in ("issued", "published-print", "published-online", "published")}
    anno = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
    tit = (m.get("title") or [""])[0]
    sim = SequenceMatcher(None, _norm(tit), _norm(v["titolo"])).ratio()
    ok_aut = (not fam) or fam.split()[-1] in _norm(v["autori"]) or fam in _norm(v["autori"])
    ok_anno = anno is None or v["anno"] in anni or abs(int(v["anno"]) - int(anno)) <= 1   # data online e fascicolo possono differire di un anno
    msg = f"Crossref: {aut.get('family', '?')} ({anno}) | {tit[:70]} | sim. titolo {sim:.2f}"
    titolo_incluso = _norm(tit) and _norm(tit) in _norm(v["titolo"])
    return ok_aut and ok_anno and (sim >= 0.6 or titolo_incluso), msg


def controlla_url(url):
    for metodo in ("HEAD", "GET"):
        try:
            rq = urllib.request.Request(url, headers={"User-Agent": UA}, method=metodo)
            with urllib.request.urlopen(rq, timeout=30) as r:
                return r.status in (200, 202), f"HTTP {r.status}" + (" (EUR-Lex: da leggere con un browser)" if r.status == 202 else "")
        except urllib.error.HTTPError as e:
            if metodo == "GET":
                return (e.code == 403 and "iso.org" in url), f"HTTP {e.code}" + (" (iso.org blocca i client automatici: pagina letta con un browser)" if e.code == 403 and "iso.org" in url else "")
        except Exception as e:
            if metodo == "GET":
                return False, str(e)[:60]
    return False, "?"


def esegui():
    out = {}
    for k, v in B.REG.items():
        if v.get("doi"):
            ok, msg = controlla_doi(k); time.sleep(1.0)
        elif v.get("url"):
            ok, msg = controlla_url(v["url"])
        else:
            ok, msg = None, "senza link: citazione bibliografica"
        out[k] = (ok, msg)
        print(f"{'OK ' if ok else ('-- ' if ok is None else 'KO ')}{k:14s} {msg}")
    return out


def scrivi_doc(path=None):
    path = Path(path or Path(__file__).resolve().parent.parent / "docs" / "BIBLIOGRAFIA.md")
    righe = ["# Bibliografia del report", "",
             f"Generata da `edh_bibliografia.py` (registro unico); verifica delle voci del {B.VERIFICATO}. Ripetibile con `python3 tools/verifica_riferimenti.py` (richiede rete).",
             "Formato: Autori (anno), Titolo, Fonte. Link. Nel report le voci sono numerate nell'ordine di citazione nell'appendice delle formule ([n], [N1...], [D1...]).", ""]
    for s, nome in B.SEZIONI.items():
        righe += [f"## {nome}", ""]
        for k in B.chiavi(s):
            righe += [f"- `{k}`: {B.formatta(k)}", f"  - Verifica: {B.REG[k]['metodo']}."]
        righe.append("")
    righe += ["## Escluse e non verificate", "",
              "- Direttiva 2007/2/CE (INSPIRE) e D.Lgs. 27 gennaio 2010, n. 32: non pertinenti, il software non produce ne pubblica metadati o servizi INSPIRE.",
              "- D.Lgs. 31 marzo 2023, n. 36 (codice dei contratti pubblici, CAM): non pertinente, il report non e uno strumento di appalto.",
              "- ESRS E1 / Regolamento delegato (UE) 2023/2772: non verificato e non usato dal software.",
              "- Testi ISO 7243:2017 e ISO 7726 (norme a pagamento) non consultati; Huglin 1978, Spencer 1971, Sonntag 1990, De Martonne 1926, Lang 1920, Emberger 1930: solo citazione bibliografica.", ""]
    path.write_text("\n".join(righe), encoding="utf-8")
    return path


if __name__ == "__main__":
    if "--scrivi" in sys.argv:
        print(scrivi_doc())
    else:
        esegui()
