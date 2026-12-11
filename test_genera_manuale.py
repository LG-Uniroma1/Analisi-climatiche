# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Prova leggera del generatore del manuale (tools/genera_manuale.py): capitoli, appendici ed equazioni Word native.

Genera il .docx in una cartella temporanea, senza rendering in PDF; si salta senza pandoc o con Python < 3.12."""
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent

if sys.version_info < (3, 12):
    pytest.skip("il generatore del manuale richiede Python 3.12 o successivo", allow_module_level=True)
if shutil.which("pandoc") is None:
    pytest.skip("pandoc non installato", allow_module_level=True)
pytest.importorskip("docx")
pytest.importorskip("matplotlib")

sys.path.insert(0, str(RADICE / "tools"))
import genera_manuale as GM  # noqa: E402

TITOLI = [
    "Premessa e licenza",
    "1. Introduzione allo strumento",
    "2. Avvio rapido in Colab",
    "3. Architettura del software",
    "4. Dati di ingresso e fonti",
    "5. Configurazione",
    "6. Indicatori climatici e formule",
    "7. Modello di rischio",
    "8. Output",
    "9. Ipotesi e semplificazioni",
    "10. Limiti e validazione",
    "11. Riferimenti normativi e scientifici",
    "Appendice A. Glossario",
    "Appendice B. Catalogo delle formule del report",
    "Appendice C. Test del software",
    "Appendice D. Risoluzione dei problemi",
    "Appendice E. Licenze dei dati",
]


@pytest.fixture(scope="module")
def manuale(tmp_path_factory):
    out = tmp_path_factory.mktemp("manuale") / "MANUALE_SOFTWARE.docx"
    GM.genera(out=out, rendering=False, log=lambda *a, **k: None)
    return out


def test_capitoli_presenti(manuale):
    from docx import Document
    doc = Document(str(manuale))
    titoli = [p.text.strip() for p in doc.paragraphs if p.style.name == "Heading 1"]
    for t in TITOLI:
        assert t in titoli, t


def test_equazioni_native_e_licenza(manuale):
    with zipfile.ZipFile(manuale) as z:
        corpo = z.read("word/document.xml").decode("utf-8")
        testate = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("word/footer"))
    assert corpo.count("<m:oMath") > 50
    assert "CC BY 4.0" in testate and "EUPL-1.2" in testate
