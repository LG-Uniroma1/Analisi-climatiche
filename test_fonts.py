# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_fonts: verifica del font dei grafici CMCC e ripiego su un font simile. Nessuna rete: apt e download sostituiti da funzioni finte o da un archivio locale."""
import io
import sys
import tarfile
import types
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm

import edh_fonts as F


def _fake_cmcc(monkeypatch):
    c = types.ModuleType("edh_cmcc")
    c.FONT_FAMILY = "Liberation Sans Narrow"

    def set_style(size=16, family="Liberation Sans Narrow"):
        return family

    c.set_style = set_style
    monkeypatch.setitem(sys.modules, "edh_cmcc", c)
    return c


def test_narrow_presente_non_tocca_cmcc(monkeypatch):
    c = _fake_cmcc(monkeypatch)
    monkeypatch.setattr(F, "available", lambda n: True)
    r = F.ensure_cmcc_font()
    assert r["narrow"] is True and r["family"] == "Liberation Sans Narrow" and c.FONT_FAMILY == "Liberation Sans Narrow" and c.set_style() == "Liberation Sans Narrow"


def test_manca_ripiega_su_liberation_sans_e_imposta_cmcc(monkeypatch):
    c = _fake_cmcc(monkeypatch)
    monkeypatch.setattr(F, "available", lambda n: n in ("Liberation Sans", "DejaVu Sans"))
    monkeypatch.setattr(F, "install_apt", lambda *a, **k: False)
    monkeypatch.setattr(F, "download_narrow", lambda *a, **k: [])
    r = F.ensure_cmcc_font()
    assert r["narrow"] is False and r["family"] == "Liberation Sans" and r["via"] == "ripiego" and "piu largo" in r["note"]
    assert c.FONT_FAMILY == "Liberation Sans" and c.set_style() == "Liberation Sans"


def test_apply_false_e_senza_nessun_font_simile(monkeypatch):
    c = _fake_cmcc(monkeypatch)
    monkeypatch.setattr(F, "available", lambda n: False)
    monkeypatch.setattr(F, "install_apt", lambda *a, **k: False)
    monkeypatch.setattr(F, "download_narrow", lambda *a, **k: [])
    r = F.ensure_cmcc_font(apply=False)
    assert r["family"] == "DejaVu Sans" and c.FONT_FAMILY == "Liberation Sans Narrow"


def test_apt_porta_il_narrow(monkeypatch):
    c = _fake_cmcc(monkeypatch)
    stato = {"apt": False}
    monkeypatch.setattr(F, "install_apt", lambda *a, **k: stato.update(apt=True) or True)
    monkeypatch.setattr(F, "refresh", lambda: None)
    monkeypatch.setattr(F, "available", lambda n: stato["apt"] and n == "Liberation Sans Narrow")
    r = F.ensure_cmcc_font(download=False)
    assert r["narrow"] is True and r["via"].startswith("apt-get") and c.FONT_FAMILY == "Liberation Sans Narrow"


def test_install_apt_usa_i_due_pacchetti_e_gestisce_errori():
    visto = {}

    def runner(cmd, **k):
        visto["cmd"] = cmd
        return types.SimpleNamespace(returncode=0)

    assert F.install_apt(runner=runner) is True and "fonts-liberation" in visto["cmd"] and "fonts-liberation-sans-narrow" in visto["cmd"]
    assert F.install_apt(runner=lambda *a, **k: types.SimpleNamespace(returncode=100)) is False

    def boom(*a, **k):
        raise OSError("no apt")

    assert F.install_apt(runner=boom) is False


def test_download_da_archivio_locale_estrae_e_registra(tmp_path, monkeypatch):
    ttf = Path(fm.findfont("DejaVu Sans"))
    arc = tmp_path / "liberation-narrow-fonts-ttf-1.07.6.tar.gz"
    with tarfile.open(arc, "w:gz") as t:
        t.add(ttf, arcname="liberation-narrow-fonts-ttf-1.07.6/LiberationSansNarrow-Regular.ttf")
    aggiunti = []
    monkeypatch.setattr(fm.fontManager, "addfont", lambda p: aggiunti.append(str(p)))
    files = F.download_narrow(dest=tmp_path / "fonts", urls=("file://" + str(arc),), tmp=tmp_path / "dl")
    assert len(files) == 1 and Path(files[0]).name == "LiberationSansNarrow-Regular.ttf" and Path(files[0]).exists() and aggiunti == [str(files[0])]


def test_download_rifiuta_percorsi_non_sicuri_e_url_inesistenti(tmp_path):
    arc = tmp_path / "x.tar.gz"
    with tarfile.open(arc, "w:gz") as t:
        info = tarfile.TarInfo("../evil_SansNarrow.ttf"); info.size = 1
        t.addfile(info, io.BytesIO(b"x"))
    assert F.download_narrow(dest=tmp_path / "f", urls=("file://" + str(arc),), tmp=tmp_path / "d") == []
    assert not (tmp_path / "evil_SansNarrow.ttf").exists()
    assert F.download_narrow(dest=tmp_path / "f2", urls=("file://" + str(tmp_path / "non_esiste.tar.gz"),), tmp=tmp_path / "d2") == []


def test_available_con_font_inesistente():
    assert F.available("Font Che Non Esiste Xyz") is False and F.available("DejaVu Sans") is True
