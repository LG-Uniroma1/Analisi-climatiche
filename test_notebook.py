# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Coerenza del notebook pipeline_unica_edh.ipynb con il codice del repository (nessuna rete, nessun dato)."""
import ast
import importlib
import inspect
import json
import re
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
NB = ROOT / "pipeline_unica_edh.ipynb"


def _cells():
    return json.loads(NB.read_text(encoding="utf-8"))["cells"]


def _code_cells():
    out = []
    for c in _cells():
        if c["cell_type"] == "code":
            src = "".join(c["source"])
            src = "\n".join("pass" if ln.lstrip().startswith(("!", "%")) else ln for ln in src.splitlines())
            out.append((c.get("id"), src))
    return out


def test_struttura_notebook():
    nb = json.loads(NB.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    ids = [c.get("id") for c in nb["cells"]]
    assert all(ids) and len(ids) == len(set(ids)), "id delle celle mancanti o duplicati"


def test_celle_di_codice_compilano():
    for cid, src in _code_cells():
        ast.parse(src, filename=f"cella {cid}")


def test_moduli_locali_importati_esistono():
    mancanti = set()
    for cid, src in _code_cells():
        for node in ast.walk(ast.parse(src)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            for n in names:
                top = n.split(".")[0]
                if top.startswith("edh_") and not (ROOT / f"{top}.py").exists():
                    mancanti.add(top)
    assert not mancanti, f"moduli importati dal notebook ma assenti: {sorted(mancanti)}"


def test_file_di_test_elencati_esistono_e_nuovi_segnalati():
    testo = "\n".join(src for _, src in _code_cells()) + "\n".join("".join(c["source"]) for c in _cells() if c["cell_type"] == "code")
    elencati = set(re.findall(r"(test_[A-Za-z0-9_]+\.py)", testo))
    assert elencati, "nessun file di test elencato nel notebook"
    assert not [t for t in elencati if not (ROOT / t).exists()], "test elencati ma assenti"
    non_elencati = sorted(p.name for p in ROOT.glob("test_*.py") if p.name not in elencati and p.name != Path(__file__).name)
    if non_elencati:
        warnings.warn(f"File di test non elencati nella sezione 2 del notebook: {non_elencati}")


def test_chiamate_ai_moduli_usano_funzioni_e_argomenti_esistenti():
    errori = []
    for cid, src in _code_cells():
        tree = ast.parse(src)
        alias = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.startswith("edh_"):
                        alias[a.asname or a.name] = a.name
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)):
                continue
            mod = alias.get(node.func.value.id)
            if mod is None:
                continue
            try:
                m = importlib.import_module(mod)
            except ImportError as ex:
                pytest.skip(f"{mod} non importabile qui: {ex}")
            fn = getattr(m, node.func.attr, None)
            if fn is None:
                errori.append(f"cella {cid}: {mod}.{node.func.attr} non esiste")
                continue
            try:
                params = inspect.signature(fn).parameters
            except (TypeError, ValueError):
                continue
            if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
                continue
            for kw in node.keywords:
                if kw.arg is not None and kw.arg not in params:
                    errori.append(f"cella {cid}: {mod}.{node.func.attr}({kw.arg}=...) argomento inesistente")
    assert not errori, "\n".join(errori)


def test_nessun_segreto_scritto_nel_notebook():
    pat = re.compile(r"(SECRET|TOKEN|PASSWORD|API_?KEY)\w*\s*=\s*[\"'][^\"']{8,}[\"']", re.I)
    trovati = [cid for cid, src in _code_cells() if pat.search(src)]
    assert not trovati, f"possibili segreti scritti nelle celle: {trovati}"



def test_non_lascia_secret_in_variabili_globali():
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    codice = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "    v = _secret(k)" not in codice                     # il ciclo che lasciava k e v (Secret CDSE) tra le variabili, visibili in un dump
    assert "GH_TOKEN = bool(GH_TOKEN)" in codice and "EDH = bool(EDH)" in codice and codice.count("_cred = _token = None") == 3
