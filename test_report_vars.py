# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import re
import warnings
from docx import Document
import edh_export as IX
import edh_report as R
import edh_report_vars as V
from test_report import out  # noqa: F401  (fixture)


def test_schede_generate_con_fallback_sfondo(out, tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cards = V.variable_cards(out["climate"], out["zones"], outdir=tmp_path / "png", dpi=40, basemap=True)
    names = {c["var"] for c in cards}
    assert {"tmean", "tropical_nights", "TXx", "t2m_c", "rh", "wind10", "pr_mm_h"} <= names
    for c in cards:
        assert c["map_png"].stat().st_size > 0 and c["series_png"].stat().st_size > 0
        assert c["map_src"] == "generata" and c["series_src"] == "generato"
        t = c["table"]
        assert len(t) == 3 and (t["Min"][:2] <= t["Mediana"][:2] + 1e-9).all() and (t["Mediana"][:2] <= t["Max"][:2] + 1e-9).all()
        assert abs(t["Media"][2] - (t["Media"][1] - t["Media"][0])) < 1e-9
    tm = next(c for c in cards if c["var"] == "tmean")
    assert tm["table"]["Media"][2] > 2.0 and "variazione +" in tm["text"] and "Tra le celle" in tm["text"]


def test_riuso_immagini_dell_elaborazione(out, tmp_path):
    clim_only = {k: v for k, v in out.items() if k != "risk"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        files = IX.export_images(clim_only, tmp_path, basemap=False, html=False, dpi=40, max_indicators=None, n_series=None)
    img = tmp_path / "immagini"
    assert (img / "delta_tmean.png").exists() and (img / "serie_tropical_nights.png").exists() and files
    before = {p: p.stat().st_mtime_ns for p in img.glob("*.png")}
    cards = V.variable_cards(out["climate"], out["zones"], outdir=tmp_path / "nuovi", images_dir=img, dpi=40, variables=["tmean", "tropical_nights", "t2m_c"])
    ann = [c for c in cards if c["kind"] == "annuale"]
    assert all(c["map_src"].startswith("riusata") and c["series_src"].startswith("riusato") for c in ann)
    assert all(c["map_png"].parent == img for c in ann)
    nuovi = {q.name for q in (tmp_path / "nuovi").glob("*.png")}
    assert nuovi == {"delta_t2m_c.png", "ciclo_mensile_t2m_c.png"}
    assert before == {p: p.stat().st_mtime_ns for p in img.glob("*.png")}
    ora = next(c for c in cards if c["var"] == "t2m_c")
    assert ora["map_src"] == "generata" and ora["series_png"].name.startswith("ciclo_mensile")


def test_screenshot_gis_forniti(out, tmp_path):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(); ax.plot([1, 2]); shot = tmp_path / "screen_tmean.png"; fig.savefig(shot); plt.close(fig)
    cards = V.variable_cards(out["climate"], out["zones"], outdir=tmp_path / "o", dpi=40, variables=["tmean"], screens={"tmean": shot})
    assert cards[0]["map_png"] == shot and "screenshot" in cards[0]["map_src"]


def test_report_con_schede_numerazione_e_riuso(out, tmp_path):
    clim_only = {k: v for k, v in out.items() if k != "risk"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        IX.export_images(clim_only, tmp_path, basemap=False, html=False, dpi=40, max_indicators=None, n_series=None)
        p = R.build_report(out, tmp_path / "r.docx", images_dir=tmp_path / "immagini", variables=["tmean", "tropical_nights", "t2m_c"], png_dpi=40, png_dir=tmp_path / "png")
    d = Document(p)
    heads = [x.text for x in d.paragraphs if x.style.name.startswith("Heading")]
    pos = lambda s: next(i for i, h in enumerate(heads) if s in h)
    assert pos("Dati di base") < pos("Indicatori derivati") < pos("Indici composti") < pos("Criticità per l'adattamento") < pos("Limiti")
    top = [int(re.match(r"(\d+)\. ", h).group(1)) for h in heads if re.match(r"\d+\. ", h)]
    assert top == list(range(1, len(top) + 1))
    assert any(re.match(r"\d+\.1 Temperatura media", h) for h in heads)
    txt = "\n".join(x.text for x in d.paragraphs)
    assert "riusata dall'elaborazione" in txt and "riusato dall'elaborazione" in txt
    assert not list((tmp_path / "png").glob("delta_tmean*"))


def test_riga_variazione_delle_statistiche_nota_e_valori_tra_le_celle_orarie(out, tmp_path):
    """La riga futuro-storico della tabella temporale e una variazione di statistiche (non una serie di differenze) e la nota lo dice; le schede orarie hanno min, mediana, media e max tra le celle."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cards = V.variable_cards(out["climate"], out["zones"], outdir=tmp_path / "png", dpi=40, variables=["tmean", "t2m_c", "rh"], basemap=False)
    for c in cards:
        assert list(c["table"]["Periodo"])[2] == V.ETICHETTA_VARIAZIONE == "Variazione delle statistiche (futuro − storico)"
        v = c["valori"]
        assert v is not None and list(v["Periodo"]) == ["Storico", "Futuro", "Differenza"]
        assert v[["Min", "Mediana", "Media", "Max"]].notna().all().all() and (v["Min"] <= v["Max"] + 1e-9).all()      # la distribuzione delle differenze tra celle e coerente
    doc = Document()
    V.add_cards(doc, cards, {"fig": 0}, 5)
    testi = [p.text for p in doc.paragraphs]
    assert sum(t.startswith("La riga «Variazione delle statistiche»") for t in testi) == len(cards)
    assert "il suo minimo può risultare maggiore del suo massimo" in V.NOTA_VARIAZIONE
