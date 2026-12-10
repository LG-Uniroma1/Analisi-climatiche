# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Titolare e licenze del progetto, riga di licenza del report Word e metadati del documento.

Codice: EUPL-1.2. Contenuti (documentazione, testo e figure del report prodotti dal codice): CC BY 4.0. Titolare: Luca Gugliermetti.
I dati di terze parti restano soggetti alle rispettive licenze (elenco in README.md e docs/LICENZE.md; nel report, sezione «Fonti dei dati e licenze»).
Il report Word riporta la riga di licenza nel colophon (dopo la tabella iniziale) e a piede di ogni pagina; i metadati core del file hanno come autore il titolare.
"""
from datetime import datetime

TITOLARE = "Luca Gugliermetti"
ANNO_INIZIO = 2026                       # anno del primo commit del repository
LICENZA_CODICE = "EUPL-1.2"
LICENZA_CONTENUTI = "CC-BY-4.0"
SEZIONE_FONTI = "Fonti dei dati e licenze"


def riga_licenza(anno=None):
    """Riga di licenza del report: © anno, titolare, licenza di testo e figure, licenza del software, dati di terze parti."""
    anno = int(anno) if anno else datetime.now().year
    return (f"© {anno} {TITOLARE} — testo e figure con licenza CC BY 4.0; software {LICENZA_CODICE}; "
            f"i dati di terze parti restano soggetti alle rispettive licenze (vedi {SEZIONE_FONTI}).")


def applica(doc, anno=None):
    """Aggiunge al documento Word il colophon, la riga a piede di pagina (prima sezione) e i metadati core (autore e ultimo modificatore). Ritorna la riga."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
    riga = riga_licenza(anno)
    p = doc.add_paragraph()
    r = p.add_run(riga)
    r.font.size = Pt(8)
    f = doc.sections[0].footer.add_paragraph()
    f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = f.add_run(riga)
    fr.font.size = Pt(7)
    cp = doc.core_properties
    cp.author = TITOLARE
    cp.last_modified_by = TITOLARE
    return riga
