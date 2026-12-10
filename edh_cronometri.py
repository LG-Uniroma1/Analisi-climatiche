# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cronometri a somma per i sotto-tempi di performance.json (Blocco 2): calcolo di UTCI, temperatura media radiante (Tmr) e ombra.
Nessuna dipendenza dal resto del progetto. Il tempo e la somma delle durate delle chiamate (thread-safe); funzioni annidate non sono contate due volte
perche si cronometrano solo funzioni 'foglia'."""
import functools
import threading
import time
from contextlib import contextmanager

_LOCK = threading.Lock()
_TOT = {}


def aggiungi(nome, secondi):
    with _LOCK:
        _TOT[nome] = _TOT.get(nome, 0.0) + float(secondi)


@contextmanager
def cronometro(nome):
    t = time.perf_counter()
    try:
        yield
    finally:
        aggiungi(nome, time.perf_counter() - t)


def cronometrata(nome):
    """Decoratore: somma la durata di ogni chiamata sotto `nome`."""
    def deco(f):
        @functools.wraps(f)
        def w(*a, **k):
            with cronometro(nome):
                return f(*a, **k)
        return w
    return deco


def totali():
    with _LOCK:
        return dict(_TOT)


def azzera():
    with _LOCK:
        _TOT.clear()
