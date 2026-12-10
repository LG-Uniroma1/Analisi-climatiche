# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Licenze del repository: intestazione SPDX in ogni .py, testi in LICENSES, README e CITATION, notebook, riga di licenza del report Word, verifica delle dipendenze.

Codice EUPL-1.2, contenuti CC BY 4.0, titolare Luca Gugliermetti. `reuse lint` gira solo se il programma e installato. Dati sintetici, nessuna rete.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from docx import Document

import edh_licenza as LI
from test_report import out  # noqa: F401  (fixture del test del report)

RADICE = Path(__file__).resolve().parent
sys.path.insert(0, str(RADICE / "tools"))
import verifica_licenze as VL  # noqa: E402

RIGA1 = "# SPDX-" + "FileCopyrightText: 2026 Luca Gugliermetti"        # spezzate: reuse leggerebbe le costanti come intestazioni
RIGA2 = "# SPDX-" + "License-Identifier: EUPL-1.2"
DATI_TERZI = ("OpenStreetMap", "ODbL", "ISTAT", "Copernicus", "Sentinel", "ERA5", "Landsat", "Esri", "PUN", "DestinE", "Earth Data Hub", "CC BY 4.0")


def _py():
    out = subprocess.run(["git", "ls-files", "-z", "*.py"], cwd=RADICE, capture_output=True, text=True)
    if out.returncode == 0 and out.stdout:
        return [RADICE / p for p in out.stdout.split("\0") if p]
    return [p for p in RADICE.rglob("*.py") if "__pycache__" not in p.parts and ".git" not in p.parts]


def _righe_testa(p):
    righe = p.read_text(encoding="utf-8").splitlines()
    i = 0
    if righe and righe[0].startswith("#!"):
        i += 1
    if len(righe) > i and righe[i].startswith("#") and "coding" in righe[i]:
        i += 1
    return righe[i:i + 2]


def test_ogni_py_ha_intestazione_spdx():
    assert len(_py()) > 100
    senza = [p.name for p in _py() if _righe_testa(p) != [RIGA1, RIGA2]]
    assert not senza, senza


def test_intestazione_non_rompe_il_docstring_di_modulo():
    import ast
    for p in _py():
        t = p.read_text(encoding="utf-8")
        righe = t.splitlines(keepends=True)
        k = next(i for i, r in enumerate(righe) if r.rstrip("\r\n") == RIGA1)
        senza = "".join(righe[:k] + righe[k + 2:])
        assert ast.get_docstring(ast.parse(t)) == ast.get_docstring(ast.parse(senza)), p.name


def test_testi_delle_licenze_presenti_e_integrali():
    e = (RADICE / "LICENSES" / "EUPL-1.2.txt").read_text(encoding="utf-8")
    assert "European Union Public Licence" in e and "v. 1.2" in e and "Appendix" in e and "Compatible Licences" in e and len(e) > 13000
    h = hashlib.sha256
    assert h(e.encode("utf-8")).hexdigest().startswith("2adf0b7d57057d68")
    c = (RADICE / "LICENSES" / "CC-BY-4.0.txt").read_text(encoding="utf-8")
    assert "Creative Commons Attribution 4.0 International Public License" in c and "Section 8 -- Interpretation." in c and len(c) > 18000
    assert h(c.encode("utf-8")).hexdigest().startswith("9ba9550ad48438d0")
    assert (RADICE / "LICENSES" / "LicenseRef-IODL-2.0.txt").stat().st_size > 2000
    lic = (RADICE / "LICENSE").read_text(encoding="utf-8")
    assert "Luca Gugliermetti" in lic and "CC BY 4.0" in lic and e.strip() in lic.replace("\r\n", "\n")
    it = (RADICE / "LICENSE-IT.txt").read_text(encoding="utf-8")
    assert "LICENZA PUBBLICA DELL" in it.upper() and "1.2" in it
    assert not (RADICE / "LICENSES" / "EUPL-1.2-it.txt").exists()          # reuse lint rifiuta nomi non SPDX


def test_reuse_toml_e_citation():
    r = (RADICE / "REUSE.toml").read_text(encoding="utf-8")
    assert "CC-BY-4.0" in r and "EUPL-1.2" in r and "Luca Gugliermetti" in r and "LicenseRef-IODL-2.0" in r
    c = (RADICE / "CITATION.cff").read_text(encoding="utf-8")
    assert "cff-version: 1.2.0" in c and "family-names: Gugliermetti" in c and "given-names: Luca" in c
    assert "EUPL-1.2" in c and "CC-BY-4.0" in c and "https://github.com/LG-Uniroma1/Analisi-climatiche" in c


def test_readme_ha_licenza_citazione_e_dati_di_terzi():
    t = (RADICE / "README.md").read_text(encoding="utf-8")
    for a in ("## Licenza", "## Come citare", "## Dati di terze parti", "Luca Gugliermetti", "EUPL-1.2", "CITATION.cff", "LICENSE-IT.txt", "restano soggetti alle licenze"):
        assert a in t, a
    for a in DATI_TERZI:
        assert a in t, a
    assert "CC BY-NC 4.0" in t                       # GlobalBuildingAtlas: solo uso non commerciale
    assert (RADICE / "docs" / "LICENZE.md").exists()


def test_notebook_hanno_la_cella_licenza():
    for nome in ("pipeline_unica_edh.ipynb", "anni_climatici_epw_edh.ipynb", "era5_confronto_edh.ipynb"):
        nb = json.loads((RADICE / nome).read_text(encoding="utf-8"))
        prime = [c for c in nb["cells"][:4] if c["cell_type"] == "markdown" and "Licenza e titolare" in "".join(c["source"])]
        assert prime, nome
        s = "".join(prime[0]["source"])
        assert "Luca Gugliermetti" in s and "EUPL-1.2" in s and "CC BY 4.0" in s and "LICENSE-IT.txt" in s


def test_reuse_lint():
    if shutil.which("reuse") is None:
        pytest.skip("reuse non installato")
    r = subprocess.run(["reuse", "lint"], cwd=RADICE, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]


def test_riga_licenza_del_report():
    r = LI.riga_licenza(2026)
    assert r == ("© 2026 Luca Gugliermetti — testo e figure con licenza CC BY 4.0; software EUPL-1.2; "
                 "i dati di terze parti restano soggetti alle rispettive licenze (vedi Fonti dei dati e licenze).")
    assert LI.ANNO_INIZIO == 2026 and str(LI.ANNO_INIZIO) in LI.riga_licenza()


def test_applica_colophon_piede_e_metadati():
    doc = Document()
    doc.add_paragraph("Titolo")
    riga = LI.applica(doc, 2026)
    assert doc.paragraphs[-1].text == riga
    assert [p.text for p in doc.sections[0].footer.paragraphs][-1] == riga
    assert doc.core_properties.author == "Luca Gugliermetti" and doc.core_properties.last_modified_by == "Luca Gugliermetti"


def test_report_word_ha_licenza_e_autore(out, tmp_path):
    import edh_report as R
    d = Document(R.build_report(out, tmp_path / "a.docx", per_variable=False))
    testo = "\n".join(p.text for p in d.paragraphs)
    piede = "\n".join(p.text for s in d.sections for p in s.footer.paragraphs)
    assert LI.riga_licenza() in testo and LI.riga_licenza() in piede
    assert testo.count(LI.riga_licenza()) == 1
    assert d.core_properties.author == "Luca Gugliermetti" and d.core_properties.last_modified_by == "Luca Gugliermetti"


def test_classifica_licenze():
    for t in ("MIT", "BSD-3-Clause", "Apache-2.0", "BSD License", "ISC", "PSF-2.0", "Apache-2.0 OR BSD-3-Clause", "MIT License"):
        assert VL.classifica(t)[0] == "permissiva", t
    for t in ("MPL-2.0", "GPL-3.0-only", "GNU General Public License v3 (GPLv3)", "AGPL-3.0-or-later", "LGPL-3.0-or-later", "EPL-1.0"):
        assert VL.classifica(t)[0] == "copyleft in appendice", t
    for t in ("Proprietary", "CC-BY-NC-4.0", "SSPL-1.0"):
        assert VL.classifica(t)[0] == "incompatibile", t
    assert VL.classifica("GPL-1.0-only")[0] == "da verificare" and VL.classifica("")[0] == "da verificare" and VL.classifica("Licenza sconosciuta")[0] == "da verificare"
    assert VL.classifica("MIT AND GPL-3.0-only")[0] == "copyleft in appendice"
    assert VL.classifica("MIT OR GPL-3.0-only")[0] == "permissiva"


def test_verifica_licenze_legge_i_pacchetti_del_notebook():
    pk = VL.pacchetti_del_notebook()
    assert pk and all(isinstance(x, str) for x in pk)
    assert any(x.startswith("xarray") for x in pk) and any(x.startswith("distributed") for x in pk)       # dask[distributed] -> distributed
    lib = VL.librerie_importate()
    assert "numpy" in lib and "edh_licenza" not in lib
    righe, non_inst = VL.elenco(solo_diretti=True, radici=["pytest", "packaging"])
    assert {r[0].lower() for r in righe} >= {"pytest", "packaging"} or non_inst
    assert all(r[3] in VL.ORDINE_ESITI for r in righe)
