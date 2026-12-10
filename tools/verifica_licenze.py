# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Licenze delle dipendenze del notebook e compatibilita con EUPL-1.2.

Parte dai pacchetti installati dalla cella 1a del notebook (elenco PKGS) e da tutte le librerie di terze parti importate dai moduli del repository,
risale alle dipendenze transitive con importlib.metadata (Requires-Dist, senza extra non richiesti) e legge la licenza dai metadati del pacchetto
installato (License-Expression, campo License o classificatori «License ::»). Ogni licenza e classificata secondo l'appendice «Compatible Licences»
dell'articolo 5 della EUPL-1.2 (LICENSES/EUPL-1.2.txt):

- permissiva: MIT, BSD, Apache-2.0, ISC, PSF, Zlib, HPND e simili. Nessun vincolo di compatibilita.
- copyleft in appendice: MPL-2.0, LGPL-2.1/3, EPL-1.0, GPL-2/3, AGPL-3, OSL, CeCILL, LiLiQ. Compatibili: se si distribuisce un'opera derivata che combina il lavoro
  EUPL con un'opera sotto una di queste licenze, la distribuzione puo avvenire con la licenza compatibile. Il progetto non ridistribuisce le librerie
  (le installa l'utente con pip): nessun obbligo aggiuntivo sul codice del progetto.
- da verificare: licenza assente, ignota o non in appendice (es. EPL-2.0, MPL-1.1, LGPL-2.0, CC BY-SA su software): va letta caso per caso.
- incompatibile: licenze non libere o con limiti d'uso (non commerciale, SSPL, BUSL, Commons Clause), che contrastano con la EUPL.

Non e un parere legale. Uso: python tools/verifica_licenze.py [--md] [--json] [--solo-diretti]. Esce con 1 se trova licenze «incompatibile».
Nessuna rete: legge solo i pacchetti installati. Un pacchetto richiesto ma non installato e riportato come «non installato» (licenza non verificata).
"""
import ast
import json
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
NOTEBOOK = RADICE / "pipeline_unica_edh.ipynb"
ID_CELLA_PKGS = "c02a00001"
# moduli di terze parti importati dal codice ma non installabili con pip (ambiente Colab)
AMBIENTE_COLAB = {"google"}
# nome del modulo importato -> distribuzione, quando non si ricava da packages_distributions()
ALIAS = {"docx": "python-docx", "PIL": "pillow", "IPython": "ipython", "yaml": "pyyaml", "cv2": "opencv-python"}

ORDINE_ESITI = ("incompatibile", "da verificare", "copyleft in appendice", "permissiva")

_PERMISSIVE = ("mit", "bsd", "apache", "isc", "psf", "python software foundation", "python-2.0", "zlib", "hpnd", "unlicense", "cc0", "public domain",
               "blueoak", "0bsd", "mit-cmu", "pil software license", "historical permission notice")
_INCOMPATIBILI = ("non-commercial", "noncommercial", "non commercial", "sspl", "server side public", "busl", "business source", "commons clause",
                  "proprietary", "proprietaria", "all rights reserved", "no derivatives", "cc-by-nc", "cc by-nc")


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "").strip().lower())


def _classifica_singola(t):
    """(esito, motivo) per UNA licenza (senza OR/AND)."""
    n = _norm(t)
    if not n or n in ("unknown", "none", "n/a"):
        return "da verificare", "licenza assente nei metadati"
    if any(k in n for k in _INCOMPATIBILI):
        return "incompatibile", "licenza non libera o con limiti d'uso"
    # copyleft in appendice (controllo prima delle permissive: «lgpl» non contiene «mit» ma «gnu lesser» si)
    if re.search(r"\bagpl\b|affero", n):
        return ("copyleft in appendice", "AGPL v3 e in appendice") if re.search(r"(^|[^\d.])3", n) or "agpl-3" in n else ("da verificare", "AGPL: versione non indicata")
    if re.search(r"\blgpl\b|lesser general public", n):
        if not re.search(r"\d", n):
            return "da verificare", "LGPL: versione non indicata"
        if re.search(r"\b2\.0\b|lgpl-2(?!\.1)\b(?!\.)", n) and not re.search(r"2\.1|3", n):
            return "da verificare", "LGPL 2.0 non e in appendice (solo 2.1 e 3)"
        return "copyleft in appendice", "LGPL 2.1 o 3 e in appendice"
    if re.search(r"\bgpl\b|general public license|gpl-|gplv", n):
        if re.search(r"(^|[^\d.])(2|3)(\.0)?([^\d.]|$)|gplv[23]|gpl-[23]", n):
            return "copyleft in appendice", "GPL v2 o v3 e in appendice"
        return "da verificare", "GPL: versione non indicata o non in appendice (v1)"
    if re.search(r"mozilla|\bmpl\b", n):
        return ("copyleft in appendice", "MPL 2.0 e in appendice") if re.search(r"2\.0|mpl-2", n) or n == "mpl 2" else ("da verificare", "MPL: solo la v2 e in appendice")
    if re.search(r"eclipse|\bepl\b", n):
        return ("copyleft in appendice", "EPL 1.0 e in appendice") if re.search(r"1\.0|epl-1", n) else ("da verificare", "EPL: solo la v1.0 e in appendice (la 2.0 no)")
    if re.search(r"cecill|\bosl\b|open software license|liliq|eupl|european union public", n):
        return "copyleft in appendice", "licenza in appendice (OSL, CeCILL, LiLiQ, EUPL)"
    if "share-alike" in n or "sharealike" in n or "cc-by-sa" in n or "cc by-sa" in n:
        return "da verificare", "CC BY-SA e in appendice solo per opere diverse dal software"
    if any(k in n for k in _PERMISSIVE):
        return "permissiva", "licenza permissiva"
    return "da verificare", "licenza non riconosciuta: " + n[:60]


def classifica(licenza):
    """Classifica un'espressione di licenza; con «A OR B» vale l'opzione migliore (si puo scegliere), con «A AND B» la peggiore."""
    t = str(licenza or "").strip()
    if not t:
        return _classifica_singola("")
    s = re.sub(r"[()]", " ", t)
    if re.search(r"\sOR\s", s):
        parti = [_classifica_singola(p) for p in re.split(r"\sOR\s", s)]
        return min(parti, key=lambda e: -ORDINE_ESITI.index(e[0]))      # migliore = ultimo di ORDINE_ESITI
    if re.search(r"\sAND\s", s):
        parti = [_classifica_singola(p) for p in re.split(r"\sAND\s", s)]
        return min(parti, key=lambda e: ORDINE_ESITI.index(e[0]))        # peggiore = primo
    return _classifica_singola(t)


def licenza_da_metadati(md):
    """Testo di licenza di un pacchetto: License-Expression, poi License (se breve), poi i classificatori «License ::»."""
    expr = md.get("License-Expression")
    if expr:
        return expr.strip()
    lic = (md.get("License") or "").strip()
    cls = [c.split("::")[-1].strip() for c in (md.get_all("Classifier") or []) if c.startswith("License ::") and "OSI Approved" not in c.split("::")[-1]]
    cls_osi = [c.split("::")[-1].strip() for c in (md.get_all("Classifier") or []) if c.startswith("License :: OSI Approved ::")]
    if lic and len(lic) <= 100 and "\n" not in lic and lic.lower() not in ("unknown",):
        return lic
    if lic and lic.lower() != "unknown" and (len(lic) > 100 or "\n" in lic):          # testo integrale nel campo License: si legge l'inizio
        inizio = re.sub(r"[=\-\s]+", " ", lic[:300]).strip()
        if _classifica_singola(inizio)[0] != "da verificare" and not cls_osi:
            return inizio[:70] + " (testo nel pacchetto)"
    if cls_osi:
        return " OR ".join(cls_osi) if len(cls_osi) > 1 else cls_osi[0]
    return cls[0] if cls else ""


def pacchetti_del_notebook(percorso=NOTEBOOK):
    """Pacchetti installati dalla cella 1a (elenco PKGS), senza vincoli di versione ed extra."""
    nb = json.loads(Path(percorso).read_text(encoding="utf-8"))
    for c in nb["cells"]:
        if c.get("id") == ID_CELLA_PKGS:
            m = re.search(r'PKGS\s*=\s*\[((?:\s*"[^"]*"\s*,?)+)\s*\]', "".join(c["source"]))
            if m:
                voci = re.findall(r"\"([^\"]+)\"", m.group(1))
                nomi = [re.split(r"[\[<>=!~ ]", x)[0] for x in voci]
                for x in voci:                                        # extra richiesti, es. dask[distributed] -> distributed
                    e = re.search(r"\[([^\]]+)\]", x)
                    if e:
                        nomi += [y.strip() for y in e.group(1).split(",")]
                return nomi
    return []


def librerie_importate(radice=RADICE):
    """Distribuzioni delle librerie di terze parti importate dai .py del repository (esclusi i moduli locali, la libreria standard e Colab)."""
    files = {f for f in subprocess.run(["git", "ls-files", "-z", "*.py"], cwd=radice, capture_output=True, text=True).stdout.split("\0") if f}
    files |= {str(p.relative_to(radice)) for p in Path(radice).rglob("*.py") if "__pycache__" not in p.parts and ".git" not in p.parts}
    files = sorted(files)
    locali = {Path(f).stem for f in files}
    std = set(sys.stdlib_module_names)
    mod = set()
    for f in files:
        try:
            t = ast.parse((Path(radice) / f).read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        for n in ast.walk(t):
            if isinstance(n, ast.Import):
                mod |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mod.add(n.module.split(".")[0])
    mod -= std | locali | AMBIENTE_COLAB
    mappa = metadata.packages_distributions()
    out = set()
    for m in mod:
        d = ALIAS.get(m) or (mappa.get(m) or [None])[0] or m
        out.add(d)
    return sorted(out, key=str.lower)


def _nome(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def dipendenze(radici):
    """Chiusura transitiva delle dipendenze dei pacchetti installati: {nome normalizzato: (nome, versione, licenza, diretta)} e l'elenco dei non installati.
    Si seguono solo i Requires-Dist senza extra (gli extra richiesti dal notebook, come dask[distributed], sono tra le radici) con marcatore valido su questo ambiente."""
    from packaging.requirements import Requirement
    visti, non_inst, coda = {}, [], [(r, True) for r in radici]
    while coda:
        nome, diretta = coda.pop(0)
        k = _nome(nome)
        if k in visti:
            if diretta:
                visti[k] = visti[k][:3] + (True,)
            continue
        try:
            d = metadata.distribution(nome)
        except metadata.PackageNotFoundError:
            if k not in non_inst:
                non_inst.append(k)
            continue
        md = d.metadata
        visti[k] = (md["Name"], d.version, licenza_da_metadati(md), diretta)
        for rr in d.requires or []:
            try:
                req = Requirement(rr)
                if req.marker is not None and not req.marker.evaluate({"extra": ""}):
                    continue
            except Exception:
                continue
            coda.append((req.name, False))
    return visti, non_inst


def elenco(solo_diretti=False, radici=None):
    """Righe (nome, versione, licenza, esito, motivo, diretta) ordinate per esito e nome, e pacchetti non installati."""
    radici = radici or sorted(set(pacchetti_del_notebook()) | set(librerie_importate()), key=str.lower)
    visti, non_inst = dipendenze(radici)
    righe = []
    for nome, ver, lic, dirette in visti.values():
        esito, motivo = classifica(lic)
        if solo_diretti and not dirette:
            continue
        righe.append((nome, ver, lic or "(assente)", esito, motivo, dirette))
    righe.sort(key=lambda r: (ORDINE_ESITI.index(r[3]), r[0].lower()))
    return righe, non_inst


def tabella_md(righe, non_inst=()):
    out = ["| Pacchetto | Versione | Licenza dichiarata | Esito con EUPL-1.2 | Dipendenza |", "| --- | --- | --- | --- | --- |"]
    for n, v, lic, e, mot, dirt in righe:
        out.append(f"| {n} | {v} | {lic.replace('|', '/')} | {e} | {'diretta' if dirt else 'transitiva'} |")
    if non_inst:
        out.append("")
        out.append("Non installati nell'ambiente di verifica (licenza non verificata): " + ", ".join(sorted(non_inst)) + ".")
    return "\n".join(out)


def riepilogo(righe):
    conta = {e: 0 for e in ORDINE_ESITI}
    for r in righe:
        conta[r[3]] += 1
    return conta


def main(argv=None):
    a = set(argv if argv is not None else sys.argv[1:])
    righe, non_inst = elenco(solo_diretti="--solo-diretti" in a)
    if "--json" in a:
        print(json.dumps({"righe": righe, "non_installati": non_inst, "riepilogo": riepilogo(righe)}, ensure_ascii=False, indent=2))
    elif "--md" in a:
        print(tabella_md(righe, non_inst))
    else:
        for n, v, lic, e, mot, dirt in righe:
            print(f"{e:22s} {n} {v}  [{lic}]  {'diretta' if dirt else 'transitiva'}  {mot if e != 'permissiva' else ''}".rstrip())
        if non_inst:
            print("non installati:", ", ".join(sorted(non_inst)))
        print("riepilogo:", riepilogo(righe))
    return 1 if any(r[3] == "incompatibile" for r in righe) else 0


if __name__ == "__main__":
    sys.exit(main())
