# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Testo dei capitoli 7-11 e delle appendici del manuale del software (vedi manuale_testo.py)."""
import edh_adattamento as AD
import edh_config as CFG
import edh_report_normativa as NORM
import edh_rischio_sottoindici as RS
import edh_risk_norm as RN
import edh_scala_pericolo as SP

import manuale_capitoli as H
from manuale_capitoli import cit, codice, figura, formula, nota, num, stato, tabella


def _dpi_docx():
    """Punti per pollice massimi delle immagini nel documento Word (edh_figure.DPI_DOCX)."""
    import edh_figure as F
    return int(F.DPI_DOCX)


def _p(nome):
    """Valore predefinito di un parametro delle celle «Avanzate» (edh_config)."""
    return CFG.predefiniti()[nome]


# ---------------------------------------------------------------------------------------------------- esempio numerico
ESEMPIO_DIURNO = {"h_utci_ge32": 450, "h_utci_ge38": 60, "h_wbgt_ge28": 200, "h_wbgt_ge31": 20, "h_heat_index_ge32": 300,
                  "h_tmr_sun_ge55": 450, "h_tmr_sun_ge60": 300, "heat_index_max": 42.5, "wbgt_shade_max": 31}
ESEMPIO_NOTTURNO = {"tropical_nights": 30, "heatwave_days": 10, "EHF_giorni": 15, "lancet_giorni": 6, "TN90p": 35}


def _n(x, lo, hi, cap=SP.PERICOLO_CAP):
    return min(cap, max(0.0, (x - lo) / (hi - lo)))


def esempio():
    """Calcolo a mano di H, E, V e R per una zona inventata, con i pesi e i range predefiniti del codice."""
    righe, S = [], {}
    for si, valori in (("caldo_diurno", ESEMPIO_DIURNO), ("caldo_notturno", ESEMPIO_NOTTURNO)):
        num_, den = 0.0, 0.0
        for j, (k, x) in enumerate(valori.items()):
            w, lo, hi = RS.INDICATORI_PREDEFINITI[si][k]
            n = _n(x, lo, hi)
            num_ += w * n
            den += w
            righe.append((RS.SOTTOINDICI[si][0] if j == 0 else "", H.nome_indicatore(k), num(x), f"{num(lo)}–{num(hi)}", num(round(n, 3)), num(w)))
        S[si] = num_ / den
    w = RS.PESI_H_CALDO
    Hval = (w["caldo_diurno"] * S["caldo_diurno"] + w["caldo_notturno"] * S["caldo_notturno"]) / (w["caldo_diurno"] + w["caldo_notturno"])
    ev = RN.EV_SPEC
    zE = {"densita": 6000 / 10000, "funzioni": 0.40, "mob": 0.50}
    wE = {"densita": ev["densita_ab_km2"]["weight"], "funzioni": ev["funzioni_sensibili"]["weight"], "mob": RS.MOBILITA_PESO_E_PREDEFINITO}
    Eval = sum(wE[k] * zE[k] for k in zE) / sum(wE.values())
    zV = {"anziani": 24 / 40, "imperm": 70 / 100, "verde": 1 - 20 / 100, "mob": 0.30}
    wV = {"anziani": ev["anziani_pct"]["weight"], "imperm": ev["impermeabilizzazione_pct"]["weight"], "verde": ev["verde_pct"]["weight"],
          "mob": RS.MOBILITA_PESO_V_PREDEFINITO}
    Vval = sum(wV[k] * zV[k] for k in zV) / sum(wV.values())
    R = (max(Hval, 0.02) * max(Eval, 0.02) * max(Vval, 0.02)) ** (1 / 3)
    return dict(righe=righe, S=S, H=Hval, E=Eval, V=Vval, R=R, zE=zE, wE=wE, zV=zV, wV=wV)


def classe(r):
    import bisect
    i = bisect.bisect_left(SP.CLASSI_BINS, r) - 1
    return SP.CLASSI_ETICHETTE[max(0, min(i, len(SP.CLASSI_ETICHETTE) - 1))]


# ---------------------------------------------------------------------------------------------------- 7
def cap7():
    es = esempio()
    S, wH = es["S"], RS.PESI_H_CALDO
    d = 3
    tab_es = tabella("Esempio numerico: normalizzazione degli indicatori del caldo per una zona inventata (valori annui medi del periodo futuro).",
                     ["Sotto-indice", "Indicatore", "Valore", "Range", "n", "Peso"], es["righe"], [2.2, 5.4, 1, 1.3, 0.9, 0.9])
    zE, wE, zV, wV = es["zE"], es["wE"], es["zV"], es["wV"]
    cal = {k: _p(k) for k in ("CAL_BUFFER_KM", "CAL_QUOTA_MAX_M", "PESI_N_MIN_ZONE", "PESI_MC_N", "PESI_MC_LIMITE", "SENS_N", "SENS_SPREAD")}
    return f"""# 7. Modello di rischio

Il modello di rischio predefinito è il modello a sotto-indici (sezione 6d, modulo {codice('edh_rischio_sottoindici.py')}). Questo capitolo
lo descrive passo per passo. I pesi e i range sono quelli in uso nel codice; tutti i pesi si cambiano nel blocco «Pesi» della cella di
configurazione.

{figura('modello_rischio.png', "Struttura del modello di rischio: il pericolo del caldo H, l'esposizione E e la vulnerabilità V si combinano nella media geometrica R. Pesi predefiniti del codice. Schema disegnato per il manuale.", 16)}
## 7.1 Passo 1: normalizzare ogni indicatore

Ogni indicatore x ha un range di riferimento [min, max]. Il valore normalizzato n dice dove cade x nel range: 0 al minimo, 1 al massimo.
Se il minimo supera il massimo (per esempio per la precipitazione annua nella siccità) la scala è invertita: meno pioggia, più pericolo.

{formula(r"n = \min\!\left(c,\ \max\!\left(0,\ \frac{x - x_{\min}}{x_{\max} - x_{\min}}\right)\right)",
          [r"\(x\): valore dell'indicatore nella zona (media del periodo)", r"\(x_{\min}, x_{\max}\): range di riferimento (Tabella successiva)",
           rf"\(c\): tetto; \(c = {SP.PERICOLO_CAP:g}\) con PERICOLO_OLTRE_SATURAZIONE attivo (predefinito), altrimenti \(c = 1\)"],
          f"metodo min–max dei manuali sugli indicatori compositi {cit('oecd_jrc')}; tetto oltre 1: scelta di progetto (edh_scala_pericolo)")}
Il tetto oltre 1 serve a non appiattire le zone che superano il massimo del range: una zona con il doppio delle ore di caldo del massimo
vale 2, non 1. Il valore resta comunque limitato a {num(SP.PERICOLO_CAP)}.

{figura('scala_pericolo.png', "Normalizzazione di un indicatore (ore con UTCI ≥ 32 °C, range 0–900) con il tetto predefinito e con tetto 1; in sfondo le classi del rischio. Curva calcolata con le formule del codice.", 14)}
{H.tabella_sottoindici()}
I range sono segnaposto ragionevoli per l'Italia, non soglie di legge. La sezione 6c2 può ricavarli dai dati di un'area più ampia
(paragrafo 7.7).

## 7.2 Passo 2: i sotto-indici di pericolo

Ogni sotto-indice è la media pesata dei valori normalizzati dei suoi indicatori. Se un indicatore manca (per esempio l'UTCI non calcolato),
si esclude e i pesi si rinormalizzano su quelli presenti.

Lo stesso vale per gli indicatori sempre nulli: un indicatore che vale 0 in tutte le zone, sia nello storico sia nel futuro, non dice nulla
sull'area (per esempio le ore con UTCI ≥ 38 °C in un'area dove non capitano mai) e abbasserebbe il sotto-indice solo per la sua presenza.
Si esclude, i pesi degli altri si rinormalizzano e lo stato «escluso: sempre nullo nell'area» compare nella tabella dei pesi del report e
in {codice('pesi_rischio.json')} (campi {codice('stato')} e {codice('sempre_nullo')}). Se tutti gli indicatori di un sotto-indice sono
sempre nulli, il sotto-indice è n.d.; se lo sono tutti quelli del caldo, il calcolo si ferma con un errore. Un indicatore costante ma
diverso da zero non si esclude.

{formula(r"S_k = \frac{\sum_{i \in k} w_i\, n_i}{\sum_{i \in k,\ n_i \text{ noto}} w_i}",
          [r"\(S_k\): sotto-indice k (caldo diurno, caldo notturno, precipitazioni, siccità, vento, incendi)", r"\(w_i\): peso interno dell'indicatore i", r"\(n_i\): valore normalizzato"],
          f"media pesata degli indicatori compositi {cit('oecd_jrc')}")}
Il pericolo del caldo H combina i due sotto-indici del caldo con i pesi del blocco «Pesi»:

{formula(rf"H = \frac{{w_d\, S_{{\text{{diurno}}}} + w_n\, S_{{\text{{notturno}}}}}}{{w_d + w_n}} \qquad w_d = {wH['caldo_diurno']:g},\ w_n = {wH['caldo_notturno']:g}",
          [r"\(w_d, w_n\): PESO_SI_CALDO_DIURNO e PESO_SI_CALDO_NOTTURNO"], "scelta di progetto (edh_rischio_sottoindici.MOTIVAZIONE)")}
Gli altri sotto-indici (precipitazioni, siccità, vento, incendi) non entrano in H. Per ciascuno il software calcola un rischio separato Rk con la
stessa formula del passo 4, usando Sk al posto di H. Gli indicatori dell'energia (gradi-giorno) sono solo informativi.

Dal 13/12/2026 il sotto-indice della siccità comprende lo SPEI a 12 mesi {cit('mckee1993', 'vicente2010')} con due indicatori: i mesi con SPEI ≤ −1
(siccità moderata o peggiore; nel periodo di base se ne attendono circa 1,9 all'anno; range 2–8 mesi; peso 0,12) e il minimo annuo (range da −1 a
−2, cioè da siccità moderata a estrema, valori bassi peggiori; peso 0,08). I quattro pesi precedenti sono ridotti di un quinto e restano nelle
stesse proporzioni, quindi senza SPEI il punteggio non cambia. Lo SPEI manca se il periodo di base ha meno di 10 anni: l'indicatore è escluso con
avviso e i pesi si rinormalizzano. Il sotto-indice «incendi» (pericolo meteorologico di incendio, a parte, non nel rischio complessivo) usa il FWI
canadese: giorni con FWI ≥ 21,3 (inizio della classe «alto» dell'EFFIS {cit('effis')}; range 0–90 giorni; peso 0,60) e massimo stagionale (range
11,2–70, i limiti delle classi «basso» e «molto estremo»; peso 0,40). Range e pesi sono scelte di progetto non validate. Il FWI non si calcola per
coppia zona-cella: con la correzione di quota si usa il valore della cella e il report lo dichiara. Il FWI non è la probabilità di incendio, perché
non considera vegetazione, ignizioni e gestione. Nella calibrazione dei range (6b) questi indicatori sono esclusi, perché sono scale standardizzate
o classi ufficiali.

## 7.3 Passo 3: esposizione e vulnerabilità

Esposizione E e vulnerabilità V sono medie pesate di componenti normalizzate tra 0 e 1, con la stessa regola dei dati mancanti.

{H.tabella_ev()}
- La densità di popolazione è normalizzata su 0–10.000 ab/km²: 6.000 ab/km² valgono 0,6.
- Le funzioni sensibili sono la somma dei punti pesati per categoria (ospedale {num(RS.CATEGORY_WEIGHTS['ospedale'])}, scuola
  {num(RS.CATEGORY_WEIGHTS['scuola'])}, struttura per anziani {num(RS.CATEGORY_WEIGHTS['struttura_anziani'])}) divisa per l'area della
  zona in km². La scala è assoluta: z = x / {num(_p('RANGE_FUNZIONI_SENSIBILI')[1])}, limitato tra 0 e 1, con il range
  {codice('RANGE_FUNZIONI_SENSIBILI')} (predefinito {num(_p('RANGE_FUNZIONI_SENSIBILI')[0])}–{num(_p('RANGE_FUNZIONI_SENSIBILI')[1])},
  cella «Avanzate – sezione 6»). Il punteggio di una zona non dipende dalle altre e vale anche con una sola zona. Il limite alto è il 95°
  percentile delle celle di 1 km² entro 6 km dal centro di Roma, Milano e Napoli (scuole e strutture per anziani da Overture Maps,
  release 2026-11-18; ospedali dall'elenco del Ministero della Salute al 01/10/2026); il calcolo è in
  {codice('docs/RANGE_FUNZIONI_SENSIBILI.md')}. È un valore empirico, non una soglia di legge, e dipende dalla scala: per zone sotto
  0,1 km² il report e il notebook avvisano che un solo punto può saturare la scala.
- Il verde ha verso negativo: più copertura arborea, meno vulnerabilità (n = 1 − verde / 100).
- La mobilità entra con due sotto-indici: «esposizione» (strade e sosta) in E con peso {num(RS.MOBILITA_PESO_E_PREDEFINITO)} e «capacità»
  (trasporto pubblico, ricarica, taxi) in V con peso {num(RS.MOBILITA_PESO_V_PREDEFINITO)}.
- Il verde da NDVI può entrare in V solo se l'utente gli dà un peso ({codice('NDVI_PESO_IN_V')}, predefinito 0).

{H.tabella_mobilita()}
{formula(r"E = \frac{\sum_j w_j\, z_j}{\sum_j w_j} \qquad V = \frac{\sum_j w_j\, z_j}{\sum_j w_j}",
          [r"\(z_j\): componente normalizzata (0–1)", r"\(w_j\): peso della componente nel suo gruppo; la somma è sulle componenti con dato"],
          f"edh_risk_norm.ev_scores; schema IPCC {cit('ipcc')}")}
## 7.4 Passo 4: il rischio

{formula(r"R = \left[\max(H, \epsilon)\cdot\max(E, \epsilon)\cdot\max(V, \epsilon)\right]^{1/3} \qquad \epsilon = 0.02 \qquad \Delta R = R_{\text{futuro}} - R_{\text{storico}}",
          [r"\(\epsilon\): valore minimo, evita che un fattore nullo azzeri del tutto il rischio",
           "E e V sono uguali nei due periodi: cambia solo H"],
          f"media geometrica degli indicatori compositi {cit('oecd_jrc')}; schema IPCC {cit('ipcc')}")}
Il metodo si sceglie con {codice('RISK_METHOD')} (cella «Avanzate – sezione 6»): {codice('geometric')} (predefinito), {codice('product')}
(R = H · E · V) o {codice('sum')} (R = (H + E + V) / 3). Con il tetto oltre 1 il rischio può superare 1: le classi oltre 1 lo segnalano.

{H.tabella_classi()}
## 7.5 Esempio numerico completo

Una zona inventata ha, nel periodo futuro, i valori della tabella seguente.

{tab_es}
Calcolo dei sotto-indici del caldo (pesi della tabella):

- caldo diurno: S = {num(round(S['caldo_diurno'], d))};
- caldo notturno: S = {num(round(S['caldo_notturno'], d))};
- pericolo: H = {num(wH['caldo_diurno'])} · {num(round(S['caldo_diurno'], d))} + {num(wH['caldo_notturno'])} · {num(round(S['caldo_notturno'], d))} = {num(round(es['H'], d))}.

Esposizione: densità 6.000 ab/km² (z = {num(zE['densita'])}), funzioni sensibili {num(round(zE['funzioni'] * _p('RANGE_FUNZIONI_SENSIBILI')[1], 1))} per km² (z = {num(zE['funzioni'])}),
mobilità z = {num(zE['mob'])}:
E = ({num(wE['densita'])} · {num(zE['densita'])} + {num(wE['funzioni'])} · {num(zE['funzioni'])} + {num(wE['mob'])} · {num(zE['mob'])}) / {num(round(sum(wE.values()), 2))} = {num(round(es['E'], d))}.

Vulnerabilità: anziani 24 % (z = {num(zV['anziani'])}), impermeabilizzazione 70 % (z = {num(zV['imperm'])}), copertura arborea 20 %
(z = 1 − 0,2 = {num(zV['verde'])}), mobilità z = {num(zV['mob'])}:
V = ({num(wV['anziani'])} · {num(zV['anziani'])} + {num(wV['imperm'])} · {num(zV['imperm'])} + {num(wV['verde'])} · {num(zV['verde'])} + {num(wV['mob'])} · {num(zV['mob'])}) / {num(round(sum(wV.values()), 2))} = {num(round(es['V'], d))}.

Rischio: R = ({num(round(es['H'], d))} · {num(round(es['E'], d))} · {num(round(es['V'], d))})^(1/3) = {num(round(es['R'], d))}, classe «{classe(es['R'])}».

{figura('rischio_futuro_zone.png', "Esempio di mappa del rischio futuro per zona (sezione 9) su sei zone di prova a Roma. Dati sintetici.", 12.5)}
## 7.6 Pesi: preimpostati e calcolati dai dati

I pesi preimpostati sono scelte del valutatore. La motivazione scritta nel codice è: «{H.accenti(RS.MOTIVAZIONE)}»

Con {codice('PESI_METODO')} si possono confrontare altri metodi, calcolati dai dati delle zone e mostrati accanto ai preimpostati (non
sostituiti in silenzio):

- uguali: tutti i pesi uguali;
- entropia: più peso agli indicatori che variano di più tra le zone, secondo l'entropia di Shannon {cit('shannon', 'hwang')};
- CRITIC: tiene conto di variabilità e correlazione tra indicatori {cit('critic')};
- Monte Carlo: {num(cal['PESI_MC_N'])} estrazioni con pesi perturbati fino a ±{num(int(cal['PESI_MC_LIMITE'] * 100))} %, per vedere quanto è stabile la graduatoria.

Con meno di {num(cal['PESI_N_MIN_ZONE'])} zone i metodi dai dati non sono affidabili: il software torna ai pesi preimpostati e lo
scrive. L'analisi di sensibilità del rischio ({codice('SENS_N')} = {num(cal['SENS_N'])} estrazioni, dispersione {num(cal['SENS_SPREAD'])})
mostra nel grafico della graduatoria la fascia dal 5° al 95° percentile di R. La stabilità della graduatoria si misura con la correlazione
dei ranghi di Spearman {cit('spearman')}.

## 7.7 Calibrazione dei range (facoltativa)

Con {codice('RUN_CALIBRAZIONE')} la sezione 6b-1 estrae un campione su un'area più ampia (raggio {num(cal['CAL_BUFFER_KM'])} km, celle sotto
{num(cal['CAL_QUOTA_MAX_M'])} m di quota) e la sezione 6c2 ricava i range dai quantili: [0; 95° percentile] per i conteggi,
[5°; 95° percentile] per le grandezze continue; per il vento il massimo è almeno 17,2 m/s (burrasca). Storico e futuro sono uniti, così la
stessa scala vale per entrambi. I range calibrati si applicano solo con {codice('APPLY_CALIBRATED')} o {codice('CAL_SOTTOINDICI')}: per
impostazione predefinita sono solo proposti e salvati in {codice('calibrazione_sottoindici.json')}.

## 7.8 Sotto-indici descrittivi

Tre sotto-indici aiutano a leggere E e V ma non li cambiano: popolazione (densità e anziani, pesi uguali), servizi sensibili e suolo e
verde (impermeabilizzazione, copertura arborea e, se disponibili, verde da NDVI con peso {num(_p('NDVI_PESO_SUOLO_VERDE') if 'NDVI_PESO_SUOLO_VERDE' in CFG.predefiniti() else 0.3)}
e copertura erbacea con peso {num(_p('ERBA_PESO_SUOLO_VERDE') if 'ERBA_PESO_SUOLO_VERDE' in CFG.predefiniti() else 0.15)}).

## 7.9 Criticità per l'adattamento

Il report si intitola «{H.esc(AD.TITOLO_REPORT)}» e ordina i risultati per l'adattamento (modulo {codice('edh_adattamento.py')}). Il
metodo di calcolo non cambia: il radar e le tabelle usano punteggi 0–1 già calcolati nei passi precedenti, con un'eccezione dichiarata per
l'isola di calore da satellite. Il capitolo con il rischio e i sotto-indici si chiama «{H.esc(AD.TITOLO_CRITICITA)}».

Il radar ha {len(AD.ASSI)} assi: i pericoli climatici, che cambiano tra storico e futuro, e le componenti di esposizione e vulnerabilità,
uguali nei due periodi.

{H.tabella_assi_adattamento()}
- Un asse senza dato non ha punto ed è scritto «n.d.» in grigio: non vale mai zero.
- Il primo radar è quello d'area (media pesata per area delle zone con dato; l'isola di calore, che è un'anomalia rispetto alla media
  d'area, lì è n.d.). Seguono fino a {AD.MAX_ZONE_RADAR} zone, le prime per rischio futuro, a gruppi di quattro pannelli.
- Il cerchio tratteggiato è il punteggio 1, cioè il limite alto del range; con il tetto oltre 1 un punto può superarlo.
- La tabella «Criticità e famiglie d'intervento» riporta per ogni asse il valore d'area storico e futuro, la variazione e le famiglie
  d'intervento del Piano Nazionale di Adattamento ai Cambiamenti Climatici (PNACC, Allegato IV) {cit('n_pnacc', 'n_pnacc_az')}. Sono
  evidenziati i {AD.N_EVIDENZA} assi con valore futuro più alto e i {AD.N_EVIDENZA} con aumento maggiore; le componenti costanti
  mostrano il valore storico. Le famiglie sono indicazioni orientative di screening, non progettuali.

{figura('radar_adattamento.png', "Esempio di radar delle criticità per l'adattamento: area di studio e tre zone, storico e futuro. Pagina del report Word. Dati sintetici.", 13)}
La tabella dei pericoli segue l'elenco dell'Appendice A della Tassonomia UE {cit('n_tass_del', 'n_tass_app')}: {len(AD.PERICOLI_UE)}
pericoli, cronici e acuti, legati a temperatura, vento, acqua e massa solida. Per ognuno dice se il software lo copre, in parte o per
niente.

{H.tabella_pericoli_ue()}
Con la versione attuale i pericoli coperti sono {AD.conteggio_copertura()[AD.COPERTO]}, quelli coperti in parte
{AD.conteggio_copertura()[AD.PARZIALE]} e quelli non coperti {AD.conteggio_copertura()[AD.NON_COPERTO]}. La scala dell'isola di calore
(0–{num(AD.SUHI_SCALA_K[1])} K) e l'abbinamento tra assi e famiglie d'intervento sono scelte di progetto.

"""


# ---------------------------------------------------------------------------------------------------- 8
def cap8():
    return f"""# 8. Output

Tutti i file vanno nella cartella {codice('OUTDIR')} (predefinita {codice('/content/edh_output')}); la sezione 12 li raccoglie nell'archivio
{codice('/content/edh_output_completo.zip')}.

{tabella("File prodotti e sezione che li crea.", ["File o cartella", "Sezione", "Contenuto"],
          [(H.grezzo(codice('report_climatico.docx')), "11", "report Word sull'adattamento: premessa normativa, sintesi, criticità, dati, indicatori, rischio, limiti, bibliografia, allegati"),
           (H.grezzo(codice('dati_climatici.xlsx')), "8", "minimo, massimo, mediana e media per periodo, per zona e indicatore; serie orarie per cella solo se ore × celle ≤ 1.000.000"),
           (H.grezzo(codice('rischio_futuro.html')), "7", "mappa interattiva del rischio per zona"),
           (H.grezzo(codice('mappa_statistiche_per_cella.html')), "7b", "mappa con selettore di variabile, periodo e statistica per cella e raster alla risoluzione nativa"),
           (H.grezzo(codice('statistiche_per_cella.gpkg') + ", " + codice('.csv')), "7b", "statistiche per cella in formato GIS e tabellare"),
           (H.grezzo(codice('immagini/')), "9", "PNG con sfondo satellitare: rischio storico, futuro e differenza, graduatoria, indicatori"),
           (H.grezzo(codice('cmcc/')), "10", "grafici nello stile dei notebook CMCC in PNG, SVG e CSV"),
           (H.grezzo(codice('sottoindici_*.csv')), "6d", "sotto-indici, H, E, V, R e classi per zona"),
           (H.grezzo(codice('pesi_rischio.json')), "6d", "pesi configurati e normalizzati, metodo, range"),
           (H.grezzo(codice('pesi_effettivi_zone.csv')), "6d", "pesi realmente applicati in ogni zona dopo l'esclusione dei dati mancanti"),
           (H.grezzo(codice('calibrazione_sottoindici.json')), "6c2", "range proposti dalla calibrazione"),
           (H.grezzo(codice('validazione_era5/validazione.json')), "13", "rapporto di validazione contro ERA5 con impronta SHA-256"),
           (H.grezzo(codice('pipeline_manifest.json')), "tutte", "parametri, fonti, licenze, avvisi e stato di ogni passo"),
           (H.grezzo(codice('performance.json')), "tutte", "tempi e memoria di ogni sezione"),
           (H.grezzo(codice('registro_servizi.json')) + ", " + H.grezzo(codice('indice_cache.json')), "tutte", "servizi esterni contattati e contenuto della cache")],
          [3.6, 1, 7])}
## 8.1 Il report Word

Il report è il prodotto principale. È organizzato così: copertina con il titolo «{H.esc(AD.TITOLO_REPORT)}» e indice; premessa sul
quadro normativo; valutazione riassuntiva; quadro iniziale per l'adattamento (radar, tabella delle criticità e famiglie d'intervento,
tabella dei pericoli UE); inquadramento dell'area; sintesi esecutiva in linguaggio semplice; area, dati e metodo; dati di base e
indicatori derivati; indici composti e nuovi indici giornalieri; esposizione e vulnerabilità; accessibilità e mobilità; osservazioni
satellitari; radiazione CAMS; copertura erbacea e corpi idrici; terreno; «{H.esc(AD.TITOLO_CRITICITA)}» (rischio per zona e
sotto-indici); appendici con i limiti, le formule, i pesi e la bibliografia; allegati. Il titolo è anche nel campo {codice('report')} di
{codice('pipeline_manifest.json')}.

L'impaginazione si sceglie con {codice('REPORT_LAYOUT')} (cella 11). Con {codice('compatto')}, il predefinito, ogni sezione degli
indicatori ha una tabella riassuntiva e figure a piccoli multipli (fino a 9 pannelli per pagina) e le schede dei singoli indicatori vanno
nell'appendice «Schede degli indicatori»; con {codice('completo')} le schede, con le figure a piena pagina, restano nel corpo. I numeri
sono gli stessi nei due modi.

Ogni riquadro dei piccoli multipli di mappe è orientato come le mappe singole: nord in alto con la freccia e barra della scala (in una fascia
bianca sotto i dati, così non coprono celle né zone), coordinate in gradi sui bordi, contorno blu delle zone e proporzione metrica; sopra la figura un'etichetta dice quante celle hanno un dato, il passo
della griglia in gradi e in chilometri e il riquadro. Accanto alle tabelle con la media d'area c'è la tabella «Distribuzione tra le celle»
(5° e 95° percentile e minimo-massimo tra le celle, storico, futuro e differenza) e le serie annue hanno la fascia tra il 5° e il 95°
percentile delle celle. Nell'appendice ogni gruppo di schede comincia con le mappe per cella del valore storico e futuro (due indicatori
per riga); la sezione dei sotto-indici del rischio mostra nove mappe per zona per pagina.

Le mappe di dati satellitari e del terreno (impermeabilizzazione, NDVI, temperatura superficiale e anomalie, albedo, quota costruita,
copertura erbacea, corpi idrici, quota e pendenza) mostrano il raster alla risoluzione nativa (10 m, 30 m per Landsat, circa 1 km per
Sentinel-3), ritagliato sulle zone con un margine, con il contorno delle zone, una scala dei colori assoluta e la didascalia con risoluzione
nativa, risoluzione mostrata e periodo; il valore per zona resta nella tabella. Il report usa i raster già in memoria (sezioni 5b2, 5e con
{codice('SENTINEL_RASTER')}, 5f, 7b e 7c), senza nuovi download; se un raster manca, per esempio saltato per il tetto delle Processing
Unit, la mappa è per zona e la didascalia dice perché. L'elenco completo delle figure per risoluzione del dato è in
{codice('docs/RISOLUZIONE_FIGURE_REPORT.md')}.

Le immagini del documento sono ridotte alla misura di stampa (al massimo {num(_dpi_docx())} punti per pollice) e salvate con una tavolozza
di 256 colori: il file Word è molto più leggero e i testi delle figure restano leggibili.
Ogni figura del report dichiara la fonte dei dati. Le sezioni senza dati (per esempio CAMS senza chiave) sono sostituite da una nota.

{figura('report_pagina_riassunto.png', "Esempio di pagina della sintesi esecutiva del report Word. Dati sintetici.", 8)}
## 8.2 Mappe e grafici

Le mappe usano una scala di colori comune a storico e futuro, così i due periodi si confrontano a colpo d'occhio. Le mappe interattive in
HTML si mostrano nel notebook dentro un riquadro e non si scaricano da sole: i file restano in {codice('OUTDIR')} e nell'archivio ZIP
della sezione 12 e si aprono con un browser anche fuori da Colab. Se nel notebook il riquadro di una mappa resta bianco, il file HTML nello
ZIP funziona comunque.

La mappa per cella (sezione 7b) può sovrapporre i raster alla risoluzione nativa già in memoria: quota e pendenza, copertura erbacea e
corpi idrici, NDVI, temperatura superficiale e anomalie ({codice('RASTER_MAPPA')}, predefinito attivo). Ogni raster è ritagliato sul
riquadro delle zone più {num(_p('RASTER_MARGINE_M'))} m ({codice('RASTER_MARGINE_M')}), ha un livello nel selettore, una legenda, un
cursore dell'opacità e, al clic, il valore del pixel. Se l'insieme dei raster supera {num(_p('RASTER_BILANCIO_MB'))} MB
({codice('RASTER_BILANCIO_MB')}) i più grandi sono sottocampionati e lo si dichiara; la pagina resta sotto 24 MB. NDVI e temperatura
superficiale come raster richiedono {codice('SENTINEL_RASTER')} (paragrafo 4.3). Anche la mappa della sezione 7c ha il cursore
dell'opacità. Le celle si eseguono nell'ordine 7, 7b, 7c.

{figura('mappa_differenza_tmedia.png', "Esempio di mappa della differenza futuro – storico della temperatura media per cella, con le zone in blu (sezione 9). Dati sintetici.", 9.5)}
{figura('esposizione_densita.png', "Esempio di mappa della densità di popolazione per zona (sezione 7c). Dati sintetici.", 8.5)}
## 8.3 Come leggere i risultati

- Confrontare le zone tra loro: il valore assoluto di R dipende dai range e dai pesi, la graduatoria è più robusta.
- Guardare ΔR: indica dove il rischio cresce di più.
- Controllare la fascia di sensibilità nella graduatoria: se le fasce di due zone si sovrappongono molto, il loro ordine non è certo.
- Leggere sempre il capitolo «Limiti dell'approccio» del report e la tabella dei pesi effettivi.

"""


# ---------------------------------------------------------------------------------------------------- 9
def cap9():
    return f"""# 9. Ipotesi e semplificazioni

Le ipotesi seguenti sono scelte di progetto. Ognuna ha un effetto sui risultati, indicato accanto.

{tabella("Ipotesi e semplificazioni principali.", ["Ipotesi", "Effetto sui risultati"],
          [("Un solo modello climatico (Climate DT) e un solo scenario (SSP3-7.0)", "non si stima l'incertezza tra modelli e tra scenari"),
           ("Celle di circa 5 km; la zona prende la media delle celle pesata per area", "zone piccole nella stessa cella hanno lo stesso clima, salvo correzione di quota"),
           ("Correzione di quota con gradiente costante 6,5 K/km", "i gradienti reali cambiano con stagione e ora (inversioni termiche notturne)"),
           ("Umidità assoluta invariata con la quota (solo T e Td corrette)", "piccolo errore sull'umidità relativa delle zone corrette"),
           ("WBGT di Liljegren: globo e stoppino senza edifici e alberi, vento a 2 m da un profilo, pressione dalla quota", "il WBGT è una stima da dati di modello, non la misura ISO; con il metodo «approssimato» al sole è più basso di circa 3–4 °C"),
           ("Soglie di Tmr al sole 55 e 60 °C", "scelte del titolare del progetto, non soglie normative"),
           ("Tmr al sole su superficie aperta; all'ombra sky view factor fisso 0,5", "non rappresenta la geometria reale di strade e cortili"),
           ("Frazione diffusa da Erbs o da una curva CAMS locale", "errori nelle ore di cielo parzialmente nuvoloso"),
           ("Posizione del sole a metà ora (+30 minuti per Climate DT)", "verificato solo su Roma, 1–5 luglio 2010"),
           ("Range di normalizzazione fissi, segnaposto per l'Italia", "R assoluto dipende dai range; la graduatoria meno"),
           ("Pesi di H, E e V scelti dal valutatore", "non validati con dati sanitari; si controllano con sensibilità e metodi dai dati"),
           ("E e V uguali nel futuro e nello storico", "non si considerano cambiamenti di popolazione o di uso del suolo"),
           ("Funzioni sensibili per km² su scala assoluta con limite alto 16,5", "valore empirico da tre grandi città; dipende dalla dimensione delle zone"),
           ("Indicatori sempre nulli nell'area esclusi dal sotto-indice", "i pesi degli altri indicatori crescono (dichiarato)"),
           ("Isola di calore nel radar su scala fissa 0–3 K; assi abbinati alle famiglie del PNACC", "scelte di progetto, solo descrittive"),
           ("Dato mancante escluso, non posto a zero", "zone con meno dati hanno E o V su meno componenti (dichiarato)"),
           ("LST, NDVI, copertura erbacea e acqua solo descrittivi", "non cambiano il rischio salvo pesi espliciti"),
           ("Ombra degli edifici calcolata su giorni tipo estivi, ore 10–18, sole sopra 10°", "media indicativa, non ora per ora")],
          [6, 6])}
Il calcolo dell'ombra (sezione 5c) usa i giorni 15 di giugno, luglio e agosto, le ore solari dalle 10 alle 18, una griglia di
{num(_p('SHADE_RES_M'))} m, ombre lunghe al massimo 300 m ed edifici di almeno 2,5 m. La quota d'ombra s mescola i valori al sole e
all'ombra:

{formula(r"x = (1 - s)\,x_{\text{sole}} + s\,x_{\text{ombra}} \qquad s = \frac{\text{ombra\%}}{100}",
          [r"\(x\): indicatore (per esempio Tmr o UTCI)", r"\(s\): frazione di area in ombra nella zona"], "scelta di progetto (edh_risk_sun)")}
Esempio. Con il 30 % della zona in ombra, Tmr al sole 62 °C e all'ombra 40 °C: x = 0,7 · 62 + 0,3 · 40 = 55,4 °C.

"""


# ---------------------------------------------------------------------------------------------------- 10
def cap10():
    return f"""# 10. Limiti e validazione

## 10.1 Limiti principali

- Il modello climatico ha errori sistematici. Nel confronto con ERA5 su Roma il bias medio sulla temperatura media è di circa 0,8 °C,
  secondo la validazione comunicata dal titolare del progetto; il rapporto di quella validazione non è nel repository. Per Milano non c'è
  una validazione documentata. Per la propria area va eseguita la sezione 13.
- Le soglie fisse (per esempio 35 °C) sono sensibili al bias: pochi decimi di grado cambiano molto il numero di giorni sopra soglia.
- Il rischio è un indice relativo per lo screening. Non è una probabilità e non stima danni.
- I dati del territorio hanno date diverse (censimento 2021, impermeabilizzazione e copertura arborea di anni recenti, OpenStreetMap
  aggiornato al momento dello scarico).
- OpenStreetMap può essere incompleto, soprattutto per la sosta e le strutture per anziani.
- Non sono implementati: correzione bootstrap dei percentili di Zhang 2005, incertezza tra modelli. Gli indici di siccità standardizzati
  (SPI, SPEI a 1, 3, 6 e 12 mesi) e il FWI canadese ci sono dal 13/12/2026 ma non sono provati con dati reali; solo lo SPEI a 12 mesi (siccità) e il FWI (incendi) entrano nel rischio, come sotto-indici a parte (capitolo 7).
  Lo SPI e lo SPEI usano l'ETP di Hargreaves-Samani e parametri stimati sul periodo di base (ultimi 30 anni dello storico), applicati
  anche al futuro: con meno di 30 anni sono poco affidabili (sotto i 10 non si calcolano) e per lo SPEI, se l'asimmetria del mese non
  è positiva, si ripiega sulla logistica generalizzata (scelta di progetto). Formule in {codice('docs/FORMULE.md')}, 11.3.
- Sviluppo futuro: un applicativo guidato con Gradio per usare il programma senza agire sulle celle del notebook. È solo un'analisi,
  senza codice, e richiede prima un modulo unico di esecuzione e uno schema dei parametri: vedere {codice('docs/PROPOSTA_APPLICATIVO_GRADIO.md')}.

## 10.2 Che cosa è verificato

{tabella("Stato delle verifiche al momento della generazione del manuale.", ["Parte", "Stato", "Note"],
          [("Formule, indicatori, modello di rischio, report", stato('sandbox'), "oltre 1.300 test (Appendice C)"),
           ("ISTAT, consumo di suolo, copertura arborea su Roma", stato('reale'), "scarico e calcolo per zona"),
           ("Funzioni sensibili su Roma", stato('reale'), "496 scuole, 59 strutture per anziani, 40 ospedali"),
           ("Scarto di +30 minuti della posizione del sole", stato('reale'), "solo Roma, 1–5 luglio 2010"),
           ("Modello del terreno TINITALY", stato('reale'), "piccoli ritagli"),
           ("CAMS, Sentinel e Landsat (anche i raster della Process API), CLMS, PUN", stato('no'), "nessuna richiesta reale dalla sandbox; codice testato con risposte simulate"),
           ("WBGT di Liljegren", stato('sandbox'), "confronto con thermofeel su 3.000 campioni, differenza massima 4 · 10⁻¹³ °C"),
           ("Caricamento dei file d'ingresso", stato('sandbox'), "Colab e terminale simulati"),
           ("Prima esecuzione in Colab (una zona P01 a Roma)", stato('colab'), "analizzata dal dump delle variabili (docs/SAL_2026-12-11_prima_prova_colab.md)"),
           ("Esecuzione completa del notebook su dati reali", stato('no'), "dopo le modifiche dell'11/12/2026 non è documentata nel repository"),
           ("Bias Climate DT – ERA5 su Roma (circa 0,8 °C)", "comunicato dal titolare", "rapporto non presente nel repository")],
          [4.5, 3, 4.5])}
## 10.3 Validazione contro ERA5

La sezione 13 confronta lo storico del Climate DT con ERA5 sulle stesse celle. Confronta distribuzioni, stagionalità, quantili, frequenza
e durata degli eventi; non calcola errori giorno per giorno, perché una simulazione climatica non è sincronizzata con il tempo reale. Usa
gli ultimi {num(_p('ERA5_ANNI_MAX'))} anni dello storico per contenere la memoria ({codice('ERA5_ANNI_MAX')}) e lo dichiara nel rapporto.
Il rapporto segnala uno scarto quando la differenza relativa dei giorni sopra soglia supera il 25 % o la correlazione della stagionalità
della pioggia scende sotto 0,5 (soglie di progetto).

Il rapporto riporta due tabelle degli indici a soglia, con la stessa soglia. La prima è la media dei conteggi per cella: ogni cella fa il suo conteggio e
poi si media, ed è la grandezza usata dal rischio. La seconda è il conteggio sulla serie oraria ridotta a una sola media d'area, lo stesso supporto spaziale di ERA5.
Le due non sono confrontabili se le celle sono più di una, perché la media spaziale smorza gli estremi e i giorni oltre soglie alte risultano meno
numerosi. Il rapporto dichiara il numero di celle del modello e di ERA5, avvisa se le celle del modello sono più di 4 e ricorda che nessuna correzione di quota
è applicata al confronto.

"""


# ---------------------------------------------------------------------------------------------------- 11
def cap11():
    norm = "".join(f"{H.esc(t)}\n\n" for tipo, t in NORM.paragrafi() if tipo == "p")
    return f"""# 11. Riferimenti normativi e scientifici

## 11.1 Quadro normativo

Il testo seguente è la premessa normativa che il software scrive nel report (modulo {codice('edh_report_normativa.py')}). I numeri tra
parentesi quadre rimandano agli elenchi di questo capitolo, con la stessa numerazione del report.

{norm}{H.bibliografia('N')}{H.bibliografia('L')}{H.bibliografia('D')}"""


# ---------------------------------------------------------------------------------------------------- appendici
def app_a():
    voci = [
        ("Criticità", "punteggio 0–1 di un asse del radar per l'adattamento (pericolo, esposizione o vulnerabilità)"),
        ("CDD, HDD", "gradi-giorno di raffrescamento e di riscaldamento"),
        ("Climate DT", "Climate Digital Twin di Destination Earth: simulazioni climatiche ad alta risoluzione"),
        ("CLMS", "Copernicus Land Monitoring Service, servizio di monitoraggio del territorio"),
        ("CAMS", "Copernicus Atmosphere Monitoring Service, servizio di monitoraggio dell'atmosfera"),
        ("DHI, BNI, GHI", "radiazione diffusa orizzontale, diretta normale, globale orizzontale [W/m²]"),
        ("E", "esposizione: persone e servizi sensibili presenti nella zona"),
        ("EDH", "Earth Data Hub, il servizio che distribuisce i dati di Destination Earth"),
        ("EHF", "Excess Heat Factor, indice di intensità delle ondate di calore"),
        ("ERA5", "rianalisi climatica dell'ECMWF, usata come riferimento osservativo"),
        ("ETCCDI", "gruppo di esperti che ha definito gli indici climatici degli estremi"),
        ("H", "pericolo (hazard): intensità del caldo"),
        ("Heat Index", "temperatura percepita all'ombra secondo il National Weather Service"),
        ("LST", "temperatura della superficie da satellite"),
        ("NDVI", "indice di vegetazione da satellite, tra −1 e 1"),
        ("PNACC", "Piano Nazionale di Adattamento ai Cambiamenti Climatici (decreto n. 434 del 21/12/2023)"),
        ("QDM", "Quantile Delta Mapping, correzione statistica delle distribuzioni"),
        ("R, ΔR", "rischio e sua variazione tra futuro e storico"),
        ("Sotto-indice", "media pesata di indicatori dello stesso pericolo, tra 0 e 1 (oltre 1 se oltre il range)"),
        ("SUHI", "isola di calore superficiale: anomalia della temperatura superficiale rispetto alla media d'area [K]"),
        ("SSP3-7.0", "scenario socioeconomico con emissioni elevate dell'IPCC"),
        ("Tg", "temperatura del globo nero [°C]"),
        ("Tmr", "temperatura media radiante [°C]"),
        ("Tnw", "temperatura di bulbo umido naturale, misurata con uno stoppino bagnato esposto a sole e vento [°C]"),
        ("Tw", "temperatura di bulbo umido psicrometrico [°C]"),
        ("UTCI", "Universal Thermal Climate Index, indice di stress termico per il corpo umano [°C]"),
        ("V", "vulnerabilità: fragilità della zona e di chi la abita"),
        ("WBGT", "Wet Bulb Globe Temperature, indice di stress da caldo della norma ISO 7243 [°C]"),
        ("Zona", "unità di analisi: poligono dell'area di studio (lotto, quartiere, cella di griglia)"),
    ]
    return "# Appendice A. Glossario\n\n" + tabella("Termini e sigle.", ["Termine", "Significato"], voci, [2.5, 9])


def app_b():
    return ("# Appendice B. Catalogo delle formule del report\n\n"
            "Questa appendice riporta, gruppo per gruppo, tutte le formule che il report Word dichiara nel capitolo sul metodo, con i riferimenti e i "
            "limiti. Il testo è letto dal modulo `edh_report_methods.py` ed è quindi identico a quello del report.\n\n" + H.catalogo_formule())


def app_c():
    return ("# Appendice C. Test del software\n\n"
            "I test si eseguono dalla sezione 14 del notebook (`RUN_TESTS = True`) o dalla radice del repository con `python -m pytest`. Sono "
            f"{stato('sandbox')}, salvo dove la descrizione dice altro.\n\n" + H.tabella_test())


def app_d():
    righe = [
        ("La cella di configurazione si ferma con «Configurazione non valida»", "leggere l'elenco degli errori (periodi, coordinate, raggio, testo mancante) e correggere i valori"),
        ("Errore 401 o 403 da Earth Data Hub", "controllare il Secret EDH_TOKEN, l'accettazione delle condizioni d'uso di Destination Earth e l'accesso potenziato ai dati climatici (paragrafo 2.1.1)"),
        ("Dopo un aggiornamento del repository compaiono errori di funzioni mancanti", "il kernel ha ancora i moduli vecchi in memoria: Runtime, Riavvia sessione, poi Esegui tutto"),
        ("Memoria esaurita (la sessione si riavvia)", "ridurre IMG_DPI a 120–150, accorciare i periodi o l'area; la cache evita di riscaricare i dati"),
        ("Il riquadro di una mappa nel notebook resta bianco", "aprire il file HTML della mappa contenuto nello ZIP con un browser"),
        ("Licenza non accettata: richiesta rifiutata (sezione 5g)", "accettare una sola volta la licenza in fondo alla scheda Download del dataset cams-solar-radiation-timeseries su https://ads.atmosphere.copernicus.eu con lo stesso account della chiave (paragrafo 2.1.1), poi rieseguire la sezione"),
        ("Sezione 5e o 5g saltata", "mancano i Secrets CDSE_CLIENT_ID e CDSE_CLIENT_SECRET o ADS_API_KEY: è previsto, il resto continua"),
        ("Impermeabilizzazione «da proxy ISPRA»", "manca CLMS_SERVICE_KEY o il servizio non ha risposto: il report lo dichiara"),
        ("Avviso «meno di 10 anni»", "allungare il periodo: con pochi anni gli indicatori annuali sono poco robusti"),
        ("I metodi di pesatura dai dati non si applicano", f"servono almeno {num(_p('PESI_N_MIN_ZONE'))} zone; con meno zone restano i pesi preimpostati"),
        ("Nel report un indicatore è «escluso: sempre nullo nell'area»", "è previsto: vale 0 in tutte le zone nei due periodi e i pesi si rinormalizzano sugli altri (paragrafo 7.2)"),
        ("La finestra di caricamento dei file non compare", "per le zone: rieseguire la cella 4a, oppure (fuori da Colab) indicare il file in AOI_FILE_SENZA_CARICAMENTO; per gli altri file: indicare il percorso nel parametro o caricare il file nel pannello dei file di Colab; controllare che EDH_CARICAMENTO non valga «no»"),
        ("Avviso «sottocampionato … per restare nel bilancio» nella mappa 7b", "è previsto quando i raster superano RASTER_BILANCIO_MB e il valore per zona non cambia; per più dettaglio aumentarlo o ridurre RASTER_MARGINE_M e l'area"),
        ("Lo ZIP non si scarica", "SCARICA_FILE = True e browser che consente i download; in alternativa scaricare il file dal pannello dei file di Colab"),
    ]
    return "# Appendice D. Risoluzione dei problemi\n\n" + tabella("Problemi frequenti e soluzioni.", ["Problema", "Che cosa fare"], righe, [5, 7])


def app_e():
    righe = [
        ("Destination Earth, Climate DT (Earth Data Hub)", "condizioni d'uso DestinE: uso con token personale, nessuna ridistribuzione dei dati (art. 2.5)",
         "https://platform.destine.eu/wp-content/uploads/2025/12/Terms-and-conditions-for-Destination-Earth-DestinE-v2.1.pdf"),
        ("ERA5", "CC BY 4.0 dal 2 luglio 2025", "https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464"),
        ("ISTAT", "CC BY 4.0", "https://www.istat.it/note-legali/"),
        ("ISPRA, consumo di suolo", "dati aperti con attribuzione", "https://indicatoriambientali.isprambiente.it/it/uso-e-consumo-di-suolo/impermeabilizzazione-e-consumo-di-suolo"),
        ("Copernicus Land Monitoring Service", "uso libero con citazione della fonte", "https://land.copernicus.eu/en/data-policy"),
        ("Copernicus Sentinel, CAMS", "uso libero con attribuzione «Contains modified Copernicus …»", "https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries"),
        ("OpenStreetMap", "ODbL 1.0, attribuzione «© OpenStreetMap contributors»", "https://www.openstreetmap.org/copyright"),
        ("Overture Maps", "licenze per tema, attribuzione richiesta", "https://docs.overturemaps.org/attribution/"),
        ("Ministero della Salute, strutture", "IODL 2.0", "https://www.dati.salute.gov.it/it/pagina-opendata/note/"),
        ("Global Building Atlas", "poligoni GBA.ODbLPolygon in ODbL; GBA.Polygon, GBA.LoD1 e GBA.Height in CC BY-NC 4.0 (uso non commerciale)", "https://github.com/zhu-xlab/GlobalBuildingAtlas"),
        ("TINITALY", "CC BY 4.0", "https://doi.org/10.13127/tinitaly/1.1"),
        ("Copernicus DEM", "licenza Copernicus DEM", "https://doi.org/10.5270/ESA-c5d3d65"),
        ("Sfondi cartografici Esri", "condizioni d'uso Esri, attribuzione nella mappa", "https://www.esri.com/en-us/legal/terms/full-master-agreement"),
    ]
    return ("# Appendice E. Licenze dei dati\n\n"
            "Le licenze dei dati sono indipendenti da quella del software. Il dettaglio aggiornato è in `docs/LICENZE.md`. La tabella riassume le "
            "condizioni principali; i link sono quelli dichiarati nel repository.\n\n"
            + tabella("Licenze delle fonti dei dati.", ["Fonte", "Licenza o condizioni", "Riferimento"],
                      [(a, b, H.grezzo(f"<{c}>")) for a, b, c in righe], [3, 4, 5.5]))


def capitoli():
    return [cap7(), cap8(), cap9(), cap10(), cap11(), app_a(), app_b(), app_c(), app_d(), app_e()]
