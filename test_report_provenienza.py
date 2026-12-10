# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Il report Word dichiara la provenienza di ombra_pct e delle funzioni sensibili lette da out['zones'].attrs. Dati sintetici, nessun dato EDH reale."""
from docx import Document

import edh_report as R
from test_report import out  # noqa: F401  (fixture del test del report)

INFO = dict(metodo="m", mesi=[6, 7, 8], ore_solari=list(range(10, 19)), giorno=15, n_posizioni_sole=27, risoluzione_m=5.0, min_elev_deg=10.0,
            height_factor=1.0, fonte_altezze="GlobalBuildingAtlas (TUM)", licenza_altezze="CC BY-NC 4.0", n_edifici=120, n_senza_altezza=0)


def _text(path):
    d = Document(path)
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                parts += [p.text for p in c.paragraphs]
    return "\n".join(parts)


def test_report_senza_ombra_dichiara_tutto_al_sole(out, tmp_path):
    t = _text(R.build_report(out, tmp_path / "a.docx", per_variable=False))
    assert "nessuna colonna ombra_pct" in t and "Provenienza dei dati opzionali del rischio" in t and "assente: 0% di ombra" in t
    assert "colonna assente" in t


def test_report_con_ombra_da_edifici_dichiara_fonte_e_limiti(out, tmp_path):
    z = out["zones"].copy()
    z["ombra_pct"] = [20.0, 35.0]
    z.attrs["ombreggiamento"] = dict(INFO)
    t = _text(R.build_report({**out, "zones": z}, tmp_path / "b.docx", per_variable=False))
    for a in ("calcolato dagli edifici", "GlobalBuildingAtlas (TUM)", "CC BY-NC 4.0", "uso commerciale", "Ombreggiamento da edifici (edh_shadow)", "non è stata verificata con misure indipendenti"):
        assert a in t, a
    assert "nessuna colonna ombra_pct" not in t


def test_report_con_ombra_senza_metadati(out, tmp_path):
    z = out["zones"].copy()
    z["ombra_pct"] = [20.0, 35.0]
    t = _text(R.build_report({**out, "zones": z}, tmp_path / "c.docx", per_variable=False))
    assert "senza metadati di origine" in t and "origine non registrata" in t


def test_report_dichiara_stato_impermeabilizzazione_copernicus_e_ispra(out, tmp_path):
    import edh_clms as CL
    z = out["zones"].copy()
    CL.registra_stato(z, CL._esito("copernicus", risoluzione="10m", fonte="HRL Imperviousness Density 2024", dettaglio="scaricato"))
    t = _text(R.build_report({**out, "zones": z}, tmp_path / "d.docx", per_variable=False))
    assert "stato copernicus" in t and "HRL Imperviousness Density 2024 a 10m" in t and "stima da satellite" in t and "stato ispra" not in t
    z = out["zones"].copy()
    CL.registra_stato(z, CL._esito("ispra", dettaglio="Secret CLMS_SERVICE_KEY assente o vuoto"))
    t = _text(R.build_report({**out, "zones": z}, tmp_path / "e.docx", per_variable=False))
    assert "stato ispra (ripiego)" in t and "CLMS_SERVICE_KEY assente" in t and "Impermeabilizzazione (ripiego ISPRA)" in t and "stato copernicus" not in t
    t = _text(R.build_report(out, tmp_path / "f.docx", per_variable=False))      # senza stato registrato: nessuna riga inventata
    assert "stato copernicus" not in t and "stato ispra" not in t
