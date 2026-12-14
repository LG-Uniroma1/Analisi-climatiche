# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Impaginazione «compatta» del report Word (parametro REPORT_LAYOUT del notebook: «compatto» o «completo»).

Completo: ogni indicatore ha la sua scheda nel corpo del report (descrizione, tabelle, mappa e grafico): con tanti indicatori il documento supera le 250 pagine.
Compatto: nel corpo, per ogni famiglia di indicatori, una tabella riassuntiva (storico, futuro, differenza, variazione percentuale) e piccoli multipli (mappe della
differenza futuro - storico e andamenti annui, nove riquadri per figura, scala propria per riquadro); le schede complete (descrizione, tabelle tra gli anni e tra le celle,
avvisi) stanno nell'appendice «Schede degli indicatori», senza ripetere mappa e grafico. Mappe e grafici a piena pagina restano nella cartella immagini e si ottengono
con REPORT_LAYOUT = «completo». I numeri sono gli stessi nei due modi: cambia solo la disposizione.

Provato con dati sintetici (test_report_compatto.py); non con dati EDH reali.
"""
import textwrap

import matplotlib
import numpy as np
import pandas as pd
from docx.shared import Pt

LAYOUT = ("compatto", "completo")
PER_FIGURA = 9
COLONNE = 3
ALTEZZA_RIGA_CM = 4.6
PREDEFINITO = "completo"          # argomento di build_report; il notebook passa REPORT_LAYOUT (predefinito «compatto»)


def normalizza(layout):
    """Valida il parametro: None -> predefinito; stringa non valida -> ValueError."""
    if layout is None:
        return PREDEFINITO
    l = str(layout).strip().lower()
    if l not in LAYOUT:
        raise ValueError(f"REPORT_LAYOUT deve essere uno tra {LAYOUT} (ricevuto {layout!r})")
    return l


def famiglia(v):
    """Famiglia tematica di un indicatore annuale di base (per le tabelle del report compatto)."""
    import edh_report_vars as V
    if v in V.RAIN:
        return "Precipitazione"
    if v in ("HDD", "CDD", "HDD_eurostat", "CDD_eurostat"):
        return "Gradi-giorno ed energia"
    if v == "wind_max":
        return "Vento"
    return "Temperatura e caldo"


def raggruppa(cards, chiave=famiglia, ordine=None):
    """[(nome, [schede])] nell'ordine delle famiglie (prima occorrenza) conservando l'ordine delle schede."""
    gruppi = {}
    for c in cards:
        gruppi.setdefault(chiave(c["var"]), []).append(c)
    nomi = list(ordine) if ordine else list(gruppi)
    return [(n, gruppi[n]) for n in nomi if n in gruppi] + [(n, g) for n, g in gruppi.items() if n not in nomi]


def _fmt(x):
    if x is None or not np.isfinite(x):
        return ""
    return f"{x:.3g}".replace(".", ",")


def _titolo(c, larghezza_cm):
    import edh_figure as F
    unit = c.get("unit_d")
    return F.a_capo(f"{c['label']}" + (f" ({unit})" if unit else ""), larghezza_cm, F.FS["tick"])


def _griglia(n):
    nc = min(COLONNE, n)
    return -(-n // nc), nc


def _figura(n, altezza_riga=ALTEZZA_RIGA_CM):
    import edh_figure as F
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    nr, nc = _griglia(n)
    fig = Figure(figsize=(F.LARGHEZZA_UTILE_CM * F.CM, nr * altezza_riga * F.CM), dpi=150, layout="constrained")
    FigureCanvasAgg(fig)
    fig.get_layout_engine().set(h_pad=0.03, w_pad=0.03)
    return fig, fig.subplots(nr, nc, squeeze=False)


def _nascondi_vuoti(assi, n):
    for ax in assi.ravel()[n:]:
        ax.set_axis_off()


def _differenza(c):
    d = c.get("d")
    if not d or d["h"].get("map") is None or d["f"].get("map") is None:
        return None
    dl = (d["f"]["map"] - d["h"]["map"])
    return dl if bool(np.isfinite(dl.values).any()) else None


def con_mappa(c):
    return _differenza(c) is not None


# ---------------------------------------------------------------- piccoli multipli di mappe (celle della griglia climatica)
_SX_CM, _DX_CM, _GAP_CM = 1.45, 0.15, 0.30        # tick di latitudine a sinistra (solo prima colonna), margine destro, distanza tra colonne
_BARRA_RIENTRO_CM = 0.38                          # la barra dei colori rientra dai lati del riquadro: i numeri agli estremi non toccano quelli del riquadro accanto
_TIT_CM, _TICK_CM, _BAR_CM = 0.72, 0.48, 0.80     # titolo di riquadro (due righe a 8 pt), tick di longitudine, barra dei colori con numeri
_FASCIA_CM = 0.90                                 # fascia sotto i dati di ogni riquadro, senza celle ne zone: ospita nord e barra della scala (alta 0,84 cm a 8 pt)
MAPPA_MAX_CM = 3.4                                 # lato massimo dei dati in un riquadro (tre righe di riquadri con la fascia e l'intestazione stanno in 19,7 cm)


def passo_griglia(da):
    """(passo_lat, passo_lon) in gradi e (km_nord_sud, km_est_ovest) della cella alla latitudine media; None se la griglia ha una sola cella per lato."""
    lat, lon = np.asarray(da["latitude"].values, float), np.asarray(da["longitude"].values, float)
    if len(lat) < 2 or len(lon) < 2:
        return None
    dla, dlo = float(np.median(np.abs(np.diff(lat)))), float(np.median(np.abs(np.diff(lon))))
    cl = float(np.cos(np.deg2rad(lat.mean())))
    return dla, dlo, dla * 111.32, dlo * 111.32 * cl


def _gradi(x, nd=3):
    return f"{x:.{nd}f}".rstrip("0").rstrip(",.").replace(".", ",")


def dominio(da, zones=None):
    """Etichetta del dominio dei piccoli multipli: celle valide, passo in gradi e in km, riquadro in gradi, contorno delle zone."""
    v = np.asarray(da.values, float)
    n = int(np.isfinite(v).sum())
    pg = passo_griglia(da)
    lat, lon = da["latitude"].values, da["longitude"].values
    t = f"Griglia climatica: {n} celle con dato"
    if pg:
        t += f", passo {_gradi(pg[0])}° × {_gradi(pg[1])}° (circa {pg[2]:.1f} × {pg[3]:.1f} km)".replace(".", ",")
    t += f"; riquadro {float(np.min(lon)):.2f}-{float(np.max(lon)):.2f}° E, {float(np.min(lat)):.2f}-{float(np.max(lat)):.2f}° N".replace(".", ",")
    if zones is not None and len(zones):
        t += "; contorno blu: zone di analisi"
    return t + "; nord in alto."


def _estensione_celle(das, zones=None):
    import edh_figure as F
    bb = []
    for da in das:
        pg = passo_griglia(da)
        lat, lon = np.asarray(da["latitude"].values, float), np.asarray(da["longitude"].values, float)
        h = (pg[0] / 2, pg[1] / 2) if pg else (0.02, 0.02)
        bb.append([lon.min() - h[1], lat.min() - h[0], lon.max() + h[1], lat.max() + h[0]])
    if zones is not None and len(zones):
        bb.append(list(zones.to_crs(4326).total_bounds))
    return F.estensione(*bb, margine=0.03)


_RIGA_TIT_CM = 0.30          # una riga di titolo a 8 pt (interlinea 1,05)


def _impagina(n, est, n_col=COLONNE, titoli=None, intestazione=None, mappa_max_cm=MAPPA_MAX_CM, dpi=150, righe_extra=0):
    """Figura (larghezza utile) con n riquadri di mappa uguali in n_col colonne; misure in cm, proporzione metrica di est.
    Ritorna (fig, assi, barre): assi delle mappe e assi delle barre dei colori (uno per riquadro)."""
    import edh_figure as F
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    W = F.LARGHEZZA_UTILE_CM
    nc = max(1, min(int(n_col), n))
    nr = -(-n // nc)
    mw = min((W - _SX_CM - _DX_CM - (nc - 1) * _GAP_CM) / nc, mappa_max_cm / max(est["aspetto"], 1e-6))
    mh = mw * est["aspetto"]
    if mh > mappa_max_cm:
        mh = mappa_max_cm; mw = mh / est["aspetto"]
    righe_int = F.a_capo(intestazione, W - 0.2, F.FS["nota"]).count("\n") + 1 if intestazione else 0
    h_int = righe_int * 0.36 + 0.15 if intestazione else 0.1
    # titoli mai troncati: tutte le righe che servono, a capo sulla larghezza fissa della colonna (non dipende dalla mappa); ogni riga di riquadri
    # ha la fascia del titolo che le serve; se la figura supera l'altezza di una pagina si riducono le mappe, non il testo (minimo 1,5 cm)
    slot = (W - _SX_CM - _DX_CM - (nc - 1) * _GAP_CM) / nc
    largo_tit = slot + _GAP_CM - 0.05
    tit_r = []
    for r in range(nr):
        tt = (titoli or [])[r * nc:(r + 1) * nc]
        righe = max([F.a_capo(t, largo_tit, F.FS["tick"]).count("\n") + 1 for t in tt] or [1]) + int(righe_extra)
        tit_r.append(max(_TIT_CM, 0.13 + righe * _RIGA_TIT_CM))
    resto = _FASCIA_CM + _TICK_CM + _BAR_CM
    mh_max = (F.ALTEZZA_MAX_CM - 0.15 - h_int - sum(tit_r)) / nr - resto
    if mh > mh_max:
        mh = max(mh_max, 1.5); mw = mh / est["aspetto"]
    H = h_int + sum(tit_r) + nr * (mh + resto) + 0.1
    # la fascia allunga il riquadro verso sud: stessa scala in gradi per cm, quindi la proporzione metrica non cambia
    est_f = dict(est, y0=est["y0"] - _FASCIA_CM * (est["y1"] - est["y0"]) / mh, aspetto=(mh + _FASCIA_CM) / mw)
    est_f["y_dati"] = est["y0"]
    fig = Figure(figsize=(W * F.CM, H * F.CM), dpi=dpi)
    FigureCanvasAgg(fig)
    fig.patch.set_facecolor("white")
    if intestazione:
        fig.text(0.1 / W, 1 - 0.08 / H, F.a_capo(intestazione, W - 0.2, F.FS["nota"]), ha="left", va="top", fontsize=F.FS["nota"], color="#333333", linespacing=1.15)
    fig._edh_colonna_cm = slot
    passo = slot + _GAP_CM                   # colonne a passo fisso: la mappa sta al centro della sua colonna, il titolo usa tutta la colonna
    x0 = _SX_CM + (slot - mw) / 2
    assi, barre = [], []
    for k in range(n):
        r, c = divmod(k, nc)
        xl = x0 + c * passo
        tit_cm = tit_r[r]
        yt = h_int + sum(tit_r[:r]) + r * (mh + resto)
        ax = fig.add_axes([xl / W, 1 - (yt + tit_cm + mh + _FASCIA_CM) / H, mw / W, (mh + _FASCIA_CM) / H])
        ax._edh_mappa = True
        ax._edh_est = est_f
        if titoli and k < len(titoli):
            ax.set_title(F.a_capo(titoli[k], largo_tit, F.FS["tick"]), fontsize=F.FS["tick"], pad=2, linespacing=1.05)
        bx = fig.add_axes([(xl + _BARRA_RIENTRO_CM) / W, 1 - (yt + tit_cm + mh + _FASCIA_CM + _TICK_CM + 0.28) / H, (mw - 2 * _BARRA_RIENTRO_CM) / W, 0.22 / H])
        assi.append(ax); barre.append(bx)
    return fig, assi, barre, nc


_LARGO_DUE_TICK_CM = 3.4    # sotto questa larghezza due etichette di longitudine («12,50° E») si toccano: se ne mette una sola


def _tick_lon_stretti(ax):
    """Etichette di longitudine lontane dai bordi del riquadro (non toccano quelle del riquadro accanto); riquadro stretto o con meno di due
    etichette interne: una sola etichetta, valore tondo vicino al centro."""
    from matplotlib.ticker import FixedLocator
    fig = ax.figure
    w_cm = ax.get_position().width * fig.get_figwidth() * 2.54
    a, b = ax.get_xlim()
    dentro = [t for t in ax.get_xticks() if a + 0.12 * (b - a) <= t <= b - 0.12 * (b - a)]   # lontano dai bordi: non tocca il riquadro accanto
    if w_cm >= _LARGO_DUE_TICK_CM and len(dentro) >= 2:
        ax.xaxis.set_major_locator(FixedLocator(dentro))
        return
    c, r = (a + b) / 2, (b - a) * 0.3
    for passo in (1.0, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005):
        t = round(c / passo) * passo
        if abs(t - c) <= r:
            ax.xaxis.set_major_locator(FixedLocator([t]))
            return


def _limiti_con_fascia(ax, est):
    """Limiti del riquadro con la fascia sud (bianca, separata dai dati da una linea sottile) dove vanno nord e barra della scala."""
    import edh_figure as F
    e = getattr(ax, "_edh_est", None) or est
    F.limiti(ax, e)
    if "y_dati" in e:
        ax.axhspan(e["y0"], e["y_dati"], facecolor="white", edgecolor="none", zorder=1.5)
        ax.axhline(e["y_dati"], color="#9a9a9a", linewidth=0.5, zorder=1.6)


def _scala_in_fascia(ax):
    """Nord e barra della scala nella fascia sud del riquadro (fuori dai dati); senza fascia: angolo scelto da SG.aggiungi."""
    import edh_scala_grafica as SG
    if "y_dati" in (getattr(ax, "_edh_est", None) or {}):
        return SG.aggiungi(ax, 4326, fontsize=8.0, angoli=("basso_destra", "basso_sinistra"))
    return SG.aggiungi(ax, 4326, fontsize=8.0)


def _barra(fig, mappabile, bx):
    """Barra dei colori orizzontale dei piccoli multipli: da 2 a 4 numeri tondi secondo la larghezza, decimali secondo il passo tra i numeri
    (mai «0,036 0,036 0,036» con un intervallo stretto), corpo 8 pt."""
    import edh_figure as F
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    cb = fig.colorbar(mappabile, cax=bx, orientation="horizontal")
    w_cm = bx.get_position().width * fig.get_figwidth() * 2.54
    cb.locator = MaxNLocator(max(2, min(4, int(w_cm / 0.85))), steps=[1, 2, 2.5, 5, 10])
    cb.update_ticks()
    t = [v for v in cb.get_ticks() if np.isfinite(v)]
    passo = float(np.min(np.diff(t))) if len(t) > 1 else 1.0
    nd = F._decimali(passo) + (1 if passo > 0 and round(passo / 10 ** -F._decimali(passo), 6) % 1 else 0)
    lo, hi = mappabile.norm.vmin, mappabile.norm.vmax
    if lo is not None and hi is not None and (nd > 3 or abs(hi - lo) <= 1e-6 * max(1.0, abs(hi))):
        # campo in pratica costante (es. 2,23607 in ogni cella): un solo numero al centro, non «2,23607 2,23607»
        cb.set_ticks([(lo + hi) / 2])
        cb.ax.set_xticklabels([_fmt(0.0 if abs((lo + hi) / 2) <= 1e-6 * max(1.0, abs(hi)) else (lo + hi) / 2)])
        cb.ax.tick_params(labelsize=F.FS["tick"], length=2, pad=1)
        cb.outline.set_linewidth(0.4)
        return cb
    cb.formatter = FuncFormatter(lambda x, _p, nd=nd: (f"{x:.{nd}f}".replace(".", ",") if abs(x) >= 10 ** -(nd + 1) else "0"))
    cb.update_ticks()
    cb.ax.tick_params(labelsize=F.FS["tick"], length=2, pad=1)
    cb.outline.set_linewidth(0.4)
    return cb


def _pannello(ax, bx, da, cmap, vmin, vmax, est, zones=None, prima_colonna=True, etichetta_barra=None):
    """Un riquadro: celle (bordo grigio sottile), contorno blu delle zone, tick in gradi (latitudine solo nella prima colonna), barra dei colori sotto."""
    import edh_figure as F
    from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator
    v = np.asarray(da.transpose("latitude", "longitude").values, dtype=float)
    lat, lon = da["latitude"].values, da["longitude"].values
    ax.set_facecolor("#f4f4f4")    # fuori dalle celle con dato
    im = ax.pcolormesh(lon, lat, np.ma.masked_invalid(v), cmap=cmap, vmin=vmin, vmax=vmax, shading="nearest", edgecolors="#9a9a9a", linewidth=0.25, zorder=2)
    if zones is not None and len(zones):
        zones.to_crs(4326).boundary.plot(ax=ax, color="#0057b8", linewidth=1.0, zorder=3)
    _limiti_con_fascia(ax, est)
    F.assi_in_gradi(ax, n_x=2, n_y=3)
    _tick_lon_stretti(ax)
    if not prima_colonna:
        ax.tick_params(labelleft=False)
    cb = _barra(ax.figure, im, bx)
    if etichetta_barra:
        cb.set_label(etichetta_barra, fontsize=F.FS["tick"], labelpad=1)
    return im


def _scala_diff(c, v):
    import edh_report_vars as V
    m = float(np.nanmax(np.abs(v))) if np.isfinite(v).any() else 1.0
    m = m if m > 1e-6 else 1.0          # differenza nulla ovunque (es. nessun giorno sopra soglia nei due periodi): scala -1..1, non ±1e-9
    return ("BrBG" if c["var"] in V.RAIN else "RdBu_r"), -m, m


def _chiudi_scala(fig, assi):
    import edh_scala_grafica as SG
    for ax in assi:
        _scala_in_fascia(ax)


def multipli_mappe(cards, path, dpi=150, zones=None):
    """Figura di piccoli multipli: mappa della differenza futuro - storico per cella di ogni scheda con griglia (scala propria per riquadro, divergente centrata su zero).
    Ogni riquadro ha la stessa estensione (celle + zone), proporzione metrica (nord in alto), tick in gradi, contorno blu delle zone, barra di scala e nord, barra dei colori
    con l'unita nel titolo; in alto l'etichetta del dominio (celle, passo, riquadro). Ritorna il percorso, o None se nessuna scheda ha la griglia."""
    import edh_figure as F
    cs = [(c, _differenza(c)) for c in cards if con_mappa(c)]
    if not cs:
        return None
    est = _estensione_celle([d for _, d in cs], zones)
    titoli = [_titolo_breve(c, "") for c, _ in cs]
    fig, assi, barre, nc = _impagina(len(cs), est, titoli=titoli, intestazione=dominio(cs[0][1], zones), dpi=dpi)
    for k, (ax, bx, (c, dl)) in enumerate(zip(assi, barre, cs)):
        v = np.asarray(dl.values, dtype=float)
        cmap, lo, hi = _scala_diff(c, v)
        _pannello(ax, bx, dl, cmap, lo, hi, est, zones, prima_colonna=(k % nc == 0))
    _chiudi_scala(fig, assi)
    F.salva(fig, path, dpi, dict(tipo="piccoli_multipli", sottotipo="mappe_differenza", indicatori=[c["var"] for c, _ in cs], dominio=dominio(cs[0][1], zones)))
    return path


def _titolo_breve(c, prefisso="Δ "):
    unit = c.get("unit_d")
    return f"{prefisso}{c['label']}" + (f" ({unit})" if unit else "")


MAPPA_SCHEDA_CM = 3.2     # lato massimo dei dati nelle mappe per cella dell'appendice: righe di circa 6,1 cm con la fascia di nord e scala, tre per pagina
PER_FIGURA_GRUPPO = 6     # indicatori per figura nell'appendice: 3 righe di 2 coppie storico | futuro (circa 18,4 cm, una pagina)


def _scala_coppia(mh, mf):
    import edh_figure as F
    vv = np.concatenate([np.asarray(mh.values, float).ravel(), np.asarray(mf.values, float).ravel()])
    if not np.isfinite(vv).any():
        return 0.0, 1.0
    a, b = float(np.nanmin(vv)), float(np.nanmax(vv))
    if b - a <= 1e-6 * max(1.0, abs(a), abs(b)):
        # campo costante nei due periodi (es. 0 giorni ovunque): scala centrata sul valore, colore a meta scala, un solo numero nella barra
        d = max(abs(a) * 0.05, 1e-3) if a != 0 else 1.0
        return a - d, a + d
    lo, hi, _ = F.scala_tonda(a, b)
    return lo, (hi if hi > lo else lo + 1e-9)


def mappe_gruppo(cards, path, zones=None, dpi=130, per_figura=PER_FIGURA_GRUPPO):
    """Appendice compatta: per un gruppo di schede, figure di piccoli multipli con la coppia storico | futuro per cella di ogni indicatore
    (due coppie per riga, stessa scala sequenziale nella coppia, estremi tondi), stesso stile dei piccoli multipli (nord, barra della scala, gradi, zone).
    Una figura ogni per_figura indicatori (path, path_2, ...). Ritorna la lista [(percorso, schede)] (vuota se nessuna scheda ha la griglia).
    La differenza futuro - storico e nei piccoli multipli del corpo: qui non si ripete, cosi l'appendice resta compatta."""
    import edh_figure as F
    import edh_report_vars as V
    from pathlib import Path
    cs = [c for c in cards if (c.get("d") or {}).get("h", {}).get("map") is not None and (c.get("d") or {}).get("f", {}).get("map") is not None]
    out = []
    path = Path(path)
    for j in range(0, len(cs), int(per_figura)):
        blocco = cs[j:j + int(per_figura)]
        est = _estensione_celle([c["d"]["h"]["map"] for c in blocco], zones)
        titoli = []
        for c in blocco:
            (h0, h1), (f0, f1) = c["d"]["h"]["window"], c["d"]["f"]["window"]
            titoli += [f"storico {h0}-{h1}", f"futuro {f0}-{f1}"]
        nomi, extra = None, 0
        for _giro in range(3):     # nome dell'indicatore sopra la coppia, intero su piu righe se serve: la fascia del titolo si allarga
            fig, assi, barre, nc = _impagina(2 * len(blocco), est, n_col=4, titoli=titoli, intestazione=None, mappa_max_cm=MAPPA_SCHEDA_CM, dpi=dpi,
                                             righe_extra=extra)
            largo = 2 * fig._edh_colonna_cm + _GAP_CM - 0.05     # il nome sta sopra le due colonne della coppia
            nomi = [F.a_capo(c["label"] + (f" ({c['unit_d']})" if c.get("unit_d") else ""), largo, F.FS["tick"]) for c in blocco]
            serve = max(t.count("\n") + 1 for t in nomi)
            if serve <= extra:
                break
            extra = serve
        H = fig.get_figheight() * 2.54
        for k, c in enumerate(blocco):
            p0, p1 = assi[2 * k].get_position(), assi[2 * k + 1].get_position()
            fig.text((p0.x0 + p1.x1) / 2, p0.y1 + 0.38 / H, nomi[k],
                     ha="center", va="bottom", fontsize=F.FS["tick"], fontweight="bold", linespacing=1.05)
        for k, c in enumerate(blocco):
            mh, mf = c["d"]["h"]["map"], c["d"]["f"]["map"]
            lo, hi = _scala_coppia(mh, mf)
            seq = "YlGnBu" if c["var"] in V.RAIN else "YlOrRd"
            _pannello(assi[2 * k], barre[2 * k], mh, seq, lo, hi, est, zones, prima_colonna=((2 * k) % nc == 0))
            _pannello(assi[2 * k + 1], barre[2 * k + 1], mf, seq, lo, hi, est, zones, prima_colonna=False)
        _chiudi_scala(fig, assi)
        p = path if j == 0 else path.with_name(f"{path.stem}_{j // int(per_figura) + 1}{path.suffix}")
        F.salva(fig, p, dpi, dict(tipo="piccoli_multipli", sottotipo="mappe_storico_futuro", indicatori=[c["var"] for c in blocco],
                                  dominio=dominio(blocco[0]["d"]["h"]["map"], zones)))
        out.append((p, blocco))
    return out


def inserisci_mappe_gruppo(doc, state, cards, png_dir, nome):
    """Inserisce le figure di mappe_gruppo con didascalia (periodi, scala, dominio). Ritorna il numero di figure inserite."""
    import edh_figure as F
    import edh_report as R
    import re
    from pathlib import Path
    try:
        figure = mappe_gruppo(cards, Path(png_dir) / f"appendice_celle_{re.sub(r'[^A-Za-z0-9_.-]', '_', nome)}.png", zones=state.get("zone_mappe"))
    except Exception as ex:   # un gruppo senza mappe non ferma l'appendice
        doc.add_paragraph(f"Mappe per cella non prodotte ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
        return 0
    for p, blocco in figure:
        (h0, h1), (f0, f1) = blocco[0]["d"]["h"]["window"], blocco[0]["d"]["f"]["window"]
        F.inserisci(doc, p)
        R._caption(doc, state, f"{nome}: valore per cella della griglia climatica, storico {h0}-{h1} e futuro {f0}-{f1} "
                               f"({', '.join(c['label'] for c in blocco)}). Media di finestra di ogni cella, stessi valori della tabella tra le celle delle schede; "
                               "storico e futuro di ogni indicatore con la stessa scala; la differenza è nei piccoli multipli del corpo del report. "
                               + (F.leggi_meta(p) or {}).get("dominio", "").rstrip(".") + ".")
    return len(figure)


PER_FIGURA_ZONE = 9       # mappe per zona per figura (3 x 3, una pagina)
ETICHETTE_ZONE_MAX = 12   # oltre, niente sigle nei riquadri (si sovrapporrebbero): i valori sono nella tabella per zona


def multipli_zone(gdf, voci, path, dpi=130, per_figura=PER_FIGURA_ZONE, cmap="YlOrRd", vmin=0.0, vmax=1.0):
    """Piccoli multipli di mappe per zona (report compatto, sezione dei sotto-indici): voci = [(colonna, titolo)], valori 0-1 con scala fissa vmin-vmax
    (estesa al massimo osservato, con estremo tondo, se un valore supera vmax come nella scala del pericolo). Stessa estensione per tutti i riquadri,
    proporzione metrica, nord e barra della scala, tick in gradi, contorno grigio scuro delle zone. Una figura ogni per_figura voci (path, path_2, ...).
    Ritorna [(percorso, voci)]. I valori numerici restano nelle tabelle della sezione: qui cambia solo l'impaginazione (prima una mappa per pagina)."""
    import edh_figure as F
    from pathlib import Path
    g = gdf.to_crs(4326)
    voci = [(c, t) for c, t in voci if c in g.columns]
    est = F.estensione(list(g.total_bounds), margine=0.06)   # nord e barra della scala stanno nella fascia sotto i dati
    path = Path(path)
    out = []
    for j in range(0, len(voci), int(per_figura)):
        blocco = voci[j:j + int(per_figura)]
        fig, assi, barre, nc = _impagina(len(blocco), est, n_col=COLONNE, titoli=[t for _, t in blocco], intestazione=None, dpi=dpi)
        for k, (ax, bx, (col, _t)) in enumerate(zip(assi, barre, blocco)):
            v = pd.to_numeric(g[col], errors="coerce").to_numpy(dtype=float)
            hi = vmax
            if np.isfinite(v).any() and np.nanmax(v) > vmax:
                hi = F.scala_tonda(vmin, float(np.nanmax(v)))[1]
            ax.set_facecolor("#f4f4f4")
            gg = g.assign(_v=v)
            gg.plot(column="_v", ax=ax, cmap=cmap, vmin=vmin, vmax=hi, edgecolor="#333333", linewidth=0.6, zorder=2,
                    missing_kwds={"color": "#dddddd", "hatch": "///", "edgecolor": "#333333"})
            if "zone_id" in g.columns and len(g) <= ETICHETTE_ZONE_MAX:     # sigla della zona per leggere la mappa con la tabella
                import matplotlib.patheffects as pe
                for z, pt in zip(g["zone_id"], g.geometry.representative_point()):
                    t = ax.text(pt.x, pt.y, str(z), fontsize=F.FS["tick"], ha="center", va="center", zorder=4, clip_on=True,
                                path_effects=[pe.withStroke(linewidth=2, foreground="white")])
                    t._edh_sigla = True
            _limiti_con_fascia(ax, est)
            F.assi_in_gradi(ax, n_x=2, n_y=3)
            _tick_lon_stretti(ax)
            if k % nc:
                ax.tick_params(labelleft=False)
            import matplotlib as mpl
            _barra(fig, mpl.cm.ScalarMappable(norm=mpl.colors.Normalize(vmin, hi), cmap=cmap), bx)
        for ax in assi:
            _scala_in_fascia(ax)
        p = path if j == 0 else path.with_name(f"{path.stem}_{j // int(per_figura) + 1}{path.suffix}")
        F.salva(fig, p, dpi, dict(tipo="piccoli_multipli", sottotipo="mappe_zone", indicatori=[c for c, _ in blocco], statistiche="zone", n_zone=int(len(g))))
        out.append((p, blocco))
    return out


def multipli_serie(cards, path, dpi=150):
    """Figura di piccoli multipli: andamento annuo (indicatori annuali) o ciclo mensile (variabili orarie) di ogni scheda, storico e futuro, scala propria. None se non ci sono schede."""
    import edh_figure as F
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    cs = [c for c in cards if c.get("d")]
    if not cs:
        return None
    fig, assi = _figura(len(cs), 3.6)
    wp = F.LARGHEZZA_UTILE_CM / assi.shape[1] - 0.4
    for ax, c in zip(assi.ravel(), cs):
        for k, col in (("h", "tab:blue"), ("f", "tab:red")):
            d = c["d"][k]
            if d.get("p05") is not None and d.get("p95") is not None and np.isfinite(np.asarray(d["p05"], float)).any():
                ax.fill_between(d["x"], d["p05"], d["p95"], color=col, alpha=0.18, linewidth=0)   # 5°-95° percentile tra le celle
            ax.plot(d["x"], d["mean"], color=col, lw=1.2)
        ax.set_title(_titolo(c, wp), fontsize=F.FS["tick"])
        ax.tick_params(labelsize=F.FS["tick"])
        ax.xaxis.set_major_locator(MaxNLocator(3, integer=True)); ax.yaxis.set_major_locator(MaxNLocator(3))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _p: _fmt(x)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{x:.0f}"))
        ax.grid(alpha=0.3)
    _nascondi_vuoti(assi, len(cs))
    F.salva(fig, path, dpi, dict(tipo="piccoli_multipli", sottotipo="serie", indicatori=[c["var"] for c in cs]))
    return path


def _a_pezzi(lista, n=PER_FIGURA):
    return [lista[i:i + n] for i in range(0, len(lista), n)]


CAPTION_MAPPE = ("variazione futuro - storico per cella della griglia climatica (media di finestra di ogni cella), stessa estensione in ogni riquadro, nord in alto, "
                 "barra di scala, coordinate in gradi e contorno blu delle zone; scala dei colori propria e centrata su zero per ogni riquadro, unità nel titolo")
CAPTION_SERIE = ("andamento annuo: linea = valore medio d'area, fascia = dal 5° al 95° percentile tra le celle dello stesso anno; storico (blu) e futuro (rosso); "
                 "scala propria per ogni riquadro")


def figure_famiglia(doc, state, cards, png_dir, prefisso, nome="", zones=None):
    """Inserisce nel documento i piccoli multipli (mappe e andamenti) delle schede, nove per figura, con didascalia. Ritorna il numero di figure inserite.
    zones: zone per il contorno nelle mappe (predefinito state['zone_mappe'], impostato da build_report)."""
    import edh_figure as F
    import edh_report as R
    from pathlib import Path
    png_dir = Path(png_dir)
    zones = zones if zones is not None else state.get("zone_mappe")
    n = 0
    for i, blocco in enumerate(_a_pezzi(cards), 1):
        parte = f" ({i} di {-(-len(cards) // PER_FIGURA)})" if len(cards) > PER_FIGURA else ""
        elenco = ", ".join(c["label"] for c in blocco)
        for sotto, fn, cap in (("mappe", lambda b, p: multipli_mappe(b, p, zones=zones), CAPTION_MAPPE),
                               ("serie", multipli_serie, CAPTION_SERIE if any((c.get("d") or {}).get("h", {}).get("p05") is not None for c in blocco)
                                else "valore annuo medio d'area (o ciclo mensile), storico (blu) e futuro (rosso); scala propria per ogni riquadro")):
            p = fn(blocco, png_dir / f"multipli_{prefisso}_{sotto}_{i}.png")
            if p is None:
                continue
            F.inserisci(doc, p)
            R._caption(doc, state, f"{nome + ': ' if nome else ''}{cap}{parte}. Riquadri: {elenco}.")
            n += 1
    return n


def _riga(c, tab, h0, h1, f0, f1):
    import edh_report as R
    import edh_nd as ND
    v = c if isinstance(c, str) else c["var"]
    r = tab.loc[v]
    return {"Indicatore": R.label(v), "Unità": R.ud(r["unita"]), f"Storico {h0}-{h1}": R.fnum(r["h_mean"], 2), f"Futuro {f0}-{f1}": R.fnum(r["f_mean"], 2),
            "Differenza": f"{r['delta']:+.2f}".replace(".", ","), "Var. %": ND.cella_report(r["delta_pct"], r["h_mean"], r["unita"], R.fnum),
            "Nota": "entro variabilità" if r["rumore"] else ""}


def tabella_riassuntiva(doc, tab, nomi, windows):
    """Tabella di tutti gli indicatori indicati: unità, media storica e futura, differenza, variazione percentuale (n.d. su basi piccole) e nota di variabilità."""
    import edh_report as R
    (h0, h1), (f0, f1) = windows
    nomi = [v for v in nomi if v in tab.index]
    if not nomi:
        return None
    t = pd.DataFrame([_riga(v, tab, h0, h1, f0, f1) for v in nomi])
    R._table(doc, t, widths=[5.0, 1.8, 2.3, 2.3, 1.9, 1.5, 2.2], size=8)
    return t


def _intervallo(v):
    """«P5-P95 (min-max)» con due decimali e virgola; «-» senza celle."""
    import edh_report as R
    import edh_pesature as P
    a = v.transpose("latitude", "longitude")
    x = np.asarray(a.values, float)
    if not np.isfinite(x).any():
        return "-"
    w = np.broadcast_to(np.cos(np.deg2rad(a["latitude"].values))[:, None], x.shape)
    p5, p95 = P.quantile_pesato(x, w, 0.05), P.quantile_pesato(x, w, 0.95)
    return f"{R.fnum(p5, 2)} - {R.fnum(p95, 2)} ({R.fnum(float(np.nanmin(x)), 2)} - {R.fnum(float(np.nanmax(x)), 2)})"


def righe_distribuzione(cards):
    """Righe della tabella della distribuzione tra le celle: per ogni scheda con griglia, celle con dato e, per storico, futuro e differenza, «P5 - P95 (min - max)»
    (percentili pesati con cos lat come le tabelle delle schede). Lista di dict; vuota se nessuna scheda ha la griglia."""
    righe = []
    for c in cards:
        d = c.get("d") or {}
        mh, mf = (d.get("h") or {}).get("map"), (d.get("f") or {}).get("map")
        if mh is None or mf is None:
            continue
        n = int(np.isfinite(np.asarray(mh.values, float)).sum())
        if n == 0:
            continue
        righe.append({"Indicatore": c["label"], "Celle": str(n), "Storico": _intervallo(mh), "Futuro": _intervallo(mf), "Differenza": _intervallo(mf - mh)})
    return righe


def tabella_distribuzione(doc, cards):
    """Tabella compatta della distribuzione spaziale tra le celle (accanto alla tabella riassuntiva, che riporta la media d'area). Ritorna il DataFrame o None."""
    import edh_report as R
    righe = righe_distribuzione(cards)
    if not righe:
        return None
    doc.add_paragraph("Distribuzione tra le celle della griglia climatica (media di finestra di ogni cella): dal 5° al 95° percentile e, tra parentesi, minimo e massimo; "
                      "percentili pesati con cos lat. Con poche celle i percentili sono vicini agli estremi.").runs[0].font.size = Pt(8)
    t = pd.DataFrame(righe)
    R._table(doc, t, widths=[4.4, 1.2, 3.7, 3.7, 3.6], size=8)
    return t


def sezione_annuali(doc, state, cards, tab, windows, png_dir, prefisso, titolo_n, livello_famiglie=2):
    """Corpo compatto di una sezione di indicatori annuali: per ogni famiglia sottosezione, tabella riassuntiva (media d'area), tabella della distribuzione tra le celle
    e piccoli multipli. titolo_n: numero della sezione."""
    for k, (nome, cs) in enumerate(raggruppa(cards), 1):
        doc.add_heading(f"{titolo_n}.{k} {nome}", livello_famiglie)
        tabella_riassuntiva(doc, tab, [c["var"] for c in cs], windows)
        tabella_distribuzione(doc, cs)
        figure_famiglia(doc, state, cs, png_dir, f"{prefisso}{k}", nome)


def tabella_orarie(doc, cards):
    """Tabella delle variabili orarie: media d'area storica e futura e variazione (riga «Media» della scheda)."""
    import edh_report as R
    righe = []
    for c in cards:
        t = c["table"]
        h, f = float(t.iloc[0]["Media"]), float(t.iloc[1]["Media"])
        righe.append({"Variabile": c["label"], "Unità": c.get("unit_d") or "", "Storico media": R.fnum(h, 2), "Futuro media": R.fnum(f, 2), "Differenza": f"{f - h:+.2f}".replace(".", ",")})
    if righe:
        R._table(doc, pd.DataFrame(righe), widths=[6.0, 2.0, 2.8, 2.8, 2.6], size=8)
    return righe


def nota_appendice(doc, numero):
    p = doc.add_paragraph(f"Le schede complete (descrizione, avvisi, tabelle tra gli anni e tra le celle) sono nell'appendice, sezione {numero}. "
                          "Le mappe e i grafici a piena pagina di ogni indicatore sono nella cartella delle immagini; il report completo si ottiene con REPORT_LAYOUT = completo.")
    p.runs[0].font.size = Pt(9)
    return p


def appendice_schede(doc, state, n, gruppi, cards_nuovi=None, png_dir=None):
    """Appendice «Schede degli indicatori»: per ogni gruppo [(titolo, schede)] le schede senza mappa e grafico (tabelle e testi come nel report completo).
    cards_nuovi: schede degli indici aggiuntivi (edh_report_indici_nuovi), anch'esse senza figure salvo gli indici di classe.
    png_dir: cartella dei PNG; se indicata ogni gruppo comincia con le mappe per cella storico | futuro delle sue schede con griglia (mappe_gruppo)."""
    import edh_report_vars as V
    doc.add_heading(f"{n}. Schede degli indicatori", 1)
    doc.add_paragraph("Per ogni indicatore: che cosa misura, come leggerlo, tabella tra gli anni di ciascun periodo, valori tra le celle (con 5° e 95° percentile) e, "
                      "se c'è la griglia, le mappe per cella del valore storico e futuro (all'inizio di ogni gruppo, due indicatori per riga). Le mappe a piena pagina e gli andamenti sono nei piccoli multipli "
                      "delle sezioni precedenti e nella cartella delle immagini (o con REPORT_LAYOUT = completo).")
    if png_dir is not None:     # una volta sola qui, non in ogni scheda (report compatto)
        import edh_report as R
        for t in (V.NOTA_VARIAZIONE, V.LEGENDA_CELLE.rstrip(":") + ".",
                  ):
            doc.add_paragraph(t).runs[0].font.size = Pt(9)
    k = 0
    for titolo, schede in gruppi:
        if not schede:
            continue
        k += 1
        doc.add_heading(f"{n}.{k} {titolo}", 2)
        if png_dir is not None:     # mappe per cella del gruppo (storico | futuro) prima delle schede: poche pagine piene, nessuna riga per scheda
            inserisci_mappe_gruppo(doc, state, schede, png_dir, titolo)
        V.add_cards(doc, schede, state, f"{n}.{k}", con_figure=False, livello=3, mappe_celle=png_dir)
    if cards_nuovi:
        import edh_report_indici_nuovi as RN
        k += 1
        doc.add_heading(f"{n}.{k} Indici climatici aggiuntivi", 2)
        j = 0
        for nome, _lista in RN.GRUPPI:
            cg = [c for c in cards_nuovi if c.get("gruppo") == nome]
            if not cg:
                continue
            j += 1
            doc.add_heading(f"{n}.{k}.{j} {nome}", 3)
            if png_dir is not None:
                inserisci_mappe_gruppo(doc, state, [c for c in cg if c.get("tipo") != "classe"], png_dir, nome)
            for i, c in enumerate(cg, 1):
                RN._scheda_doc(doc, c, state, f"{n}.{k}.{j}.{i}", con_figure=False)
    return n
