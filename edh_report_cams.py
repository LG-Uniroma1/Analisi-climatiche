# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Radiazione solare CAMS» del report Word: metodo, fonte, curva kd(kt) rispetto a Erbs, confronto climatologico con il modello, effetto sulla Tmr, limiti e attribuzione.

Grafici in italiano, a piena larghezza utile (edh_figure), uno per concetto: curva kd(kt), ciclo mensile della radiazione giornaliera per punto, differenza mese x ora (primo punto).
Senza dati (stato diverso da 'ok') la sezione e un solo paragrafo che dichiara il motivo e che la scomposizione resta quella di Erbs et al. (1982).
"""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_cams as CA

MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]


def _f(x, nd=1):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def _fs(x, nd=1):
    """Numero con segno esplicito (differenze); un valore che arrotonda a zero si scrive senza segno."""
    if x is None or not np.isfinite(float(x)):
        return "n.d."
    if round(float(x), nd) == 0:
        return f"{0:.{nd}f}".replace(".", ",")
    return f"{float(x):+.{nd}f}".replace(".", ",")


def figura_curva(curva, path, dpi=150):
    """Curva kd(kt) CAMS (mediana per classe, area dei punti = numero di ore) contro Erbs et al. (1982)."""
    import edh_figure as F
    fig, ax = F.figura_grafico(dpi=dpi)
    kt = np.linspace(0, 1.2, 241)
    ax.plot(kt, CA.erbs(kt), color="tab:gray", lw=1.6, ls="--", label="Erbs et al. (1982)")
    n = np.asarray(curva["n"], float)
    ax.plot(curva["kt"], curva["kd"], color="tab:blue", lw=1.2, alpha=0.7)
    ax.scatter(curva["kt"], curva["kd"], s=12 + 90 * n / n.max(), color="tab:blue", zorder=3, label=f"CAMS: mediana per classe di kt ({curva['n_totale']:,} ore)".replace(",", " "))
    ax.set_xlim(0, 1.2); ax.set_ylim(0, 1.05)
    ax.set_xlabel("Indice di serenità kt (radiazione globale / extraterrestre)")
    ax.set_ylabel("Frazione diffusa kd (diffusa / globale)")
    ax.grid(alpha=0.3); ax.legend()
    ax.set_title("Frazione diffusa oraria in funzione dell'indice di serenità")
    F.stile_grafico(ax, assi_numerici="xy")
    return F.salva(fig, path, dpi, dict(tipo="grafico", titolo="Curva kd(kt) CAMS e Erbs"))


def figura_mensile(confronto, punto, path, dpi=150):
    """Radiazione globale giornaliera media per mese: CAMS (osservata) e modello nella stessa cella."""
    import edh_figure as F
    m = confronto["mensile"]
    fig, ax = F.figura_grafico(dpi=dpi)
    ax.plot(m["mese"], m["cams_kwh_m2_giorno"], color="tab:orange", marker="o", ms=3.5, label="CAMS (osservata da satellite)")
    ax.plot(m["mese"], m["modello_kwh_m2_giorno"], color="tab:blue", marker="s", ms=3.5, label="Modello (Climate DT, storico)")
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(MESI)
    ax.set_xlabel("Mese (media del periodo)")
    ax.set_ylabel("Radiazione globale giornaliera (kWh/m² al giorno)")
    ax.set_ylim(bottom=0); ax.grid(alpha=0.3); ax.legend()
    ax.set_title(f"Punto {punto}: radiazione globale giornaliera media, CAMS e modello")
    F.stile_grafico(ax, assi_numerici="y")
    return F.salva(fig, path, dpi, dict(tipo="grafico", titolo=f"GHI mensile CAMS e modello, punto {punto}"))


def figura_differenza(confronto, punto, path, dpi=150):
    """Differenza modello - CAMS della radiazione globale media per mese (righe) e ora UTC (colonne), W/m²."""
    import edh_figure as F
    d = (confronto["clim_modello"] - confronto["clim_cams"]).to_numpy(float)
    lim = max(float(np.nanmax(np.abs(d))), 1.0)
    fig, ax = F.figura_grafico(dpi=dpi, altezza_cm=8.5)
    im = ax.imshow(d, aspect="auto", cmap="RdBu_r", vmin=-lim, vmax=lim, origin="upper", extent=(-0.5, 23.5, 12.5, 0.5))
    ax.set_yticks(range(1, 13)); ax.set_yticklabels(MESI)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xlabel("Ora UTC (inizio dell'ora)")
    ax.set_ylabel("Mese")
    ax.set_title(f"Punto {punto}: radiazione globale del modello meno CAMS (valori positivi: il modello ne ha di più)")
    cb = fig.colorbar(im, ax=ax, shrink=0.9, pad=0.02)
    cb.set_label("Modello − CAMS (W/m²)", fontsize=F.FS["etichetta"])
    cb.ax.tick_params(labelsize=F.FS["tick"])
    F.stile_grafico(ax, assi_numerici=None)
    return F.salva(fig, path, dpi, dict(tipo="grafico", titolo=f"Differenza mese x ora, punto {punto}"))


def tabella_curva(curva):
    return pd.DataFrame({"kt": [_f(x, 3) for x in curva["kt"]], "kd CAMS": [_f(x, 3) for x in curva["kd"]], "kd Erbs": [_f(x, 3) for x in curva["erbs"]],
                         "Differenza": [_fs(a - b, 3) for a, b in zip(curva["kd"], curva["erbs"])], "Ore": [f"{int(n):,}".replace(",", " ") for n in curva["n"]]})


def tabella_mensile(confronto):
    m = confronto["mensile"]
    return pd.DataFrame({"Mese": [MESI[int(i) - 1] for i in m["mese"]], "CAMS (kWh/m² al giorno)": [_f(x, 2) for x in m["cams_kwh_m2_giorno"]],
                         "Modello (kWh/m² al giorno)": [_f(x, 2) for x in m["modello_kwh_m2_giorno"]], "Differenza (%)": [_fs(x, 1) for x in m["differenza_pct"]]})


def tabella_metriche(confronti):
    righe = []
    for pid, c in confronti.items():
        m = c["confronto"]["metriche"]
        righe.append({"Punto": pid, "Bias (W/m²)": _fs(m["bias_w_m2"], 1), "Bias (%)": _fs(m["bias_pct"], 1), "RMSE mese×ora (W/m²)": _f(m["rmse_w_m2"], 1),
                      "r mensile": _f(m["r_mensile"], 3), "Giorni CAMS": str(m["giorni_cams"]), "Giorni modello": str(m["giorni_modello"])})
    return pd.DataFrame(righe)


def tabella_quantili(confronto):
    q = confronto["quantili"]
    return pd.DataFrame({"Quantile": [f"{int(round(x * 100))} %" for x in q["quantile"]], "CAMS (kWh/m² al giorno)": [_f(x, 2) for x in q["cams_kwh_m2_giorno"]],
                         "Modello (kWh/m² al giorno)": [_f(x, 2) for x in q["modello_kwh_m2_giorno"]]})


def tabella_effetto(confronti):
    """Effetto della curva CAMS rispetto a Erbs sulle ore estive con il sole oltre 30 gradi (storico e futuro, stessa curva)."""
    righe = []
    for pid, c in confronti.items():
        for chiave, nome in (("effetto_storico", "storico"), ("effetto_futuro", "futuro")):
            e = c.get(chiave)
            if not e or not e.get("n_ore"):
                continue
            righe.append({"Punto": pid, "Finestra": nome, "kd Erbs": _f(e["kd_erbs"], 3), "kd CAMS": _f(e["kd_cams"], 3), "BNI Erbs (W/m²)": _f(e["bni_erbs"], 0), "BNI CAMS (W/m²)": _f(e["bni_cams"], 0),
                          "Δ Tmr (K)": _fs(e["delta_tmr"], 2), "Ore": f"{e['n_ore']:,}".replace(",", " ")})
    return pd.DataFrame(righe)


def add_section(doc, state, n, cams, png_dir=None, dpi=150):
    """Sezione del report (richiamata da edh_report_layout.build_report con cams=...). cams: res['cams'] della pipeline (edh_pipeline._riassunto_cams)."""
    import edh_report as R
    import edh_figure as F
    from docx.shared import Pt
    nota = lambda t: setattr(doc.add_paragraph(t).runs[0].font, "size", Pt(9))
    doc.add_heading(f"{n}. Radiazione solare CAMS: frazione diretta e diffusa", 1)
    if not cams or cams.get("stato") != "ok" or not cams.get("curva"):
        doc.add_paragraph("La radiazione CAMS non è stata usata in questa elaborazione" + (f": {cams['messaggio']}" if cams and cams.get("messaggio") else ".") +
                          " La scomposizione della radiazione in diretta e diffusa (Tmr, UTCI e WBGT al sole) è quella di Erbs et al. (1982), valida per storico e futuro; i risultati sono quelli del metodo predefinito.")
        return n
    png = Path(png_dir or ".")
    curva, conf = cams["curva"], cams.get("confronto") or {}
    usata = cams.get("usa_curva", True)
    doc.add_paragraph(
        "Il modello climatico fornisce la radiazione globale ma non la sua parte diretta: per la temperatura media radiante (Tmr), l'UTCI e il WBGT al sole la diretta va stimata. Qui la frazione diffusa è calibrata sui dati orari di radiazione "
        "osservata da satellite del servizio Copernicus CAMS (Meteosat, Europa) invece di usare la curva di Erbs et al. (1982), ricavata su dati di altre località. "
        + ("La curva locale sostituisce Erbs nel calcolo, per storico e futuro: in questa elaborazione l'uso è attivo." if usata else
           "In questa elaborazione l'uso è disattivato (solo confronto): il calcolo resta quello di Erbs e le tabelle sotto mostrano che cosa cambierebbe."))
    doc.add_heading(f"{n}.1 Fonte e metodo", 2)
    per = cams.get("periodo") or ("", "")
    doc.add_paragraph(f"Fonte: {CA.CITAZIONE} Serie oraria al punto (interpolata dalla griglia satellitare, pixel di circa 4-5 km in Europa) per il periodo {per[0]} - {per[1]}, "
                      f"{len(cams['punti'])} punti rappresentativi delle zone (una richiesta per punto), {cams.get('richieste', 0)} richieste al servizio e {cams.get('da_cache', 0)} letture dalla cache. "
                      "L'indice di serenità è kt = GHI/TOA e la frazione diffusa kd = DHI/GHI, sulle ore con irradianza extraterrestre di almeno 100 W/m²; la curva è la mediana di kd per classi di kt di 0,05 con almeno 30 ore, "
                      "interpolata linearmente. Nel modello kt = GHI/TOA del modello stesso, D = kd(kt) · GHI e la diretta orizzontale è GHI − D.")
    pt = cams["punti"].copy()
    pt["Latitudine"] = pt["latitude"].map(lambda x: _f(x, 4)); pt["Longitudine"] = pt["longitude"].map(lambda x: _f(x, 4))
    cols = ["punto_id", "Latitudine", "Longitudine", "n_zone"] + (["ore"] if "ore" in pt else [])
    t = pt[cols].rename(columns={"punto_id": "Punto", "n_zone": "Zone rappresentate", "ore": "Ore CAMS"})
    for c in t.columns:
        t[c] = t[c].astype(str)
    R._table(doc, t, size=8)
    doc.add_heading(f"{n}.2 Frazione diffusa: CAMS e Erbs", 2)
    n_ore = f"{int(curva['n_totale']):,}".replace(",", " ")
    doc.add_paragraph(f"Differenza media pesata kd(CAMS) − kd(Erbs): {_fs(curva['scarto_medio_vs_erbs'], 3)}; kd medio osservato {_f(curva['kd_medio'], 3)}, kt medio {_f(curva['kt_medio'], 3)} "
                      f"su {n_ore} ore.")
    try:
        p = figura_curva(curva, png / "cams_curva_kd_kt.png", dpi=dpi)
        F.inserisci(doc, p)
        R._caption(doc, state, "Frazione diffusa oraria in funzione dell'indice di serenità: curva locale CAMS (punti, area proporzionale alle ore) e Erbs et al. (1982, tratteggio)" + F.testo_valori(p) + ".")
    except Exception as ex:
        nota(f"Grafico non prodotto ({type(ex).__name__}: {ex}).")
    nota("Valori della curva per classe di kt (centro medio della classe), con le ore usate.")
    R._table(doc, tabella_curva(curva), widths=[2.2, 2.6, 2.6, 2.6, 2.2], size=8)
    if conf:
        doc.add_heading(f"{n}.3 Confronto con la radiazione del modello (climatologico)", 2)
        doc.add_paragraph("Il confronto è tra distribuzioni e climatologie, non ora per ora: la simulazione storica del Climate DT è libera e non segue il tempo meteorologico reale, quindi una correlazione oraria "
                          "con le osservazioni non avrebbe significato. Le grandezze sono la radiazione globale media per mese e ora (12 × 24 valori), la radiazione globale giornaliera media di ogni mese e i suoi quantili. "
                          "La correlazione sulla climatologia mese × ora è dominata dal ciclo solare e non misura l'accordo sul tempo meteorologico; per questo si riporta anche la correlazione tra le medie mensili.")
        R._table(doc, tabella_metriche(conf), size=8)
        for pid, c in conf.items():
            m = c["confronto"]["metriche"]
            doc.add_heading(f"{n}.3.{list(conf).index(pid) + 1} Punto {pid}", 3)
            doc.add_paragraph(f"Periodi: CAMS {m['periodo_cams'][0]} - {m['periodo_cams'][1]}, modello {m['periodo_modello'][0]} - {m['periodo_modello'][1]}. Bias {_fs(m['bias_w_m2'], 1)} W/m² ({_fs(m['bias_pct'], 1)} %), "
                              f"RMSE {_f(m['rmse_w_m2'], 1)} W/m² sulle 12 × 24 medie, correlazione tra le medie mensili {_f(m['r_mensile'], 3)}.").runs[0].font.size = Pt(9)
            try:
                p = figura_mensile(c["confronto"], pid, png / f"cams_mensile_{pid}.png", dpi=dpi)
                F.inserisci(doc, p)
                R._caption(doc, state, f"Radiazione globale giornaliera media per mese al punto {pid}: CAMS e modello nella cella più vicina" + F.testo_valori(p) + ".")
            except Exception as ex:
                nota(f"Grafico non prodotto ({type(ex).__name__}: {ex}).")
            nota("Radiazione globale giornaliera media per mese; differenza = (modello / CAMS − 1) in percentuale.")
            R._table(doc, tabella_mensile(c["confronto"]), size=8)
            nota("Quantili della radiazione globale giornaliera (tutti i giorni del periodo).")
            R._table(doc, tabella_quantili(c["confronto"]), size=8)
            if list(conf).index(pid) == 0:
                try:
                    p = figura_differenza(c["confronto"], pid, png / f"cams_differenza_{pid}.png", dpi=dpi)
                    F.inserisci(doc, p)
                    R._caption(doc, state, f"Radiazione globale media del modello meno CAMS per mese e ora UTC al punto {pid}" + F.testo_valori(p) + ".")
                except Exception as ex:
                    nota(f"Grafico non prodotto ({type(ex).__name__}: {ex}).")
        for a in cams.get("avvisi_confronto") or []:
            nota(a)
        eff = tabella_effetto(conf)
        if len(eff):
            doc.add_heading(f"{n}.4 Effetto sulla scomposizione e sulla Tmr", 2)
            doc.add_paragraph("Ore estive (giugno-agosto) con il sole oltre 30° di elevazione, aria a 25 °C di riferimento: kd medio, radiazione diretta normale (BNI) e variazione della Tmr al sole con la curva CAMS rispetto a Erbs. "
                              "Il segno dipende dalla nuvolosità del modello: la curva CAMS dà più diffusa con cielo sereno e meno diffusa con cielo molto coperto. La stessa curva è applicata allo storico e al futuro, "
                              "così la differenza tra le due finestre non contiene un artefatto del metodo.")
            R._table(doc, eff, size=8)
    doc.add_heading(f"{n}.5 Limiti", 2)
    for fr in ("CAMS copre da febbraio 2004 a ieri: il futuro non è coperto. Per le proiezioni si assume che la relazione kd–kt resti quella osservata di recente (assunzione non verificabile); non si applica una frazione diretta climatologica per mese e ora, "
               "perché ignorerebbe la nuvolosità del modello.",
               "Un punto rappresenta più zone vicine: pochi punti non colgono differenze locali (rilievo, brezza, aerosol); l'aerosol del Climate DT è una climatologia diversa da quella usata da CAMS.",
               "La curva è un modello di sola kt: non usa predittori di variabilità né la radiazione di cielo sereno concomitante, che nella letteratura migliorano la stima.",
               "Il confronto con il modello è climatologico e riguarda la radiazione globale; la frazione diretta del modello non è osservata."):
        nota(fr)
    doc.add_heading(f"{n}.6 Attribuzione", 2)
    nota(CA.attribuzione())
    nota(f"Dataset: {CA.CITAZIONE} Licenza e condizioni d'uso: {CA.URL_LICENZA}. Metodi: " + " ".join(CA.RIFERIMENTI))
    return n
