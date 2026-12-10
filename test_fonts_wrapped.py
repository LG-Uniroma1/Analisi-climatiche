# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_fonts._apply_family con le funzioni di edh_cmcc avvolte (come fa edh_plain.apply): il font deve cambiare anche se edh_plain e stato attivato prima di edh_fonts."""
import functools
import sys
import types

import matplotlib
matplotlib.use("Agg")
import pytest
from matplotlib import rcParams

import edh_fonts as F


def _avvolgi(f):
    @functools.wraps(f)
    def g(*a, **k):
        return f(*a, **k)
    return g


def _cmcc(monkeypatch, strati):
    c = types.ModuleType("edh_cmcc")
    c.FONT_FAMILY = "Liberation Sans Narrow"

    def set_style(size=16, family="Liberation Sans Narrow"):
        return family

    f = set_style
    for _ in range(strati):
        f = _avvolgi(f)
    c.set_style = f
    monkeypatch.setitem(sys.modules, "edh_cmcc", c)
    return c


@pytest.mark.parametrize("strati", [0, 1, 2])
def test_font_applicato_anche_con_funzioni_avvolte(monkeypatch, strati):
    c = _cmcc(monkeypatch, strati)
    if strati:
        assert c.set_style.__defaults__ is None, "il gancio non ha valori predefiniti propri"
    assert F._apply_family("Liberation Sans") is True
    assert c.FONT_FAMILY == "Liberation Sans" and c.set_style() == "Liberation Sans" and c.set_style(12) == "Liberation Sans"
    assert rcParams["font.sans-serif"][0] == "Liberation Sans"


def test_senza_edh_cmcc_ritorna_false(monkeypatch):
    monkeypatch.setitem(sys.modules, "edh_cmcc", None)
    assert F._apply_family("Liberation Sans") is False
