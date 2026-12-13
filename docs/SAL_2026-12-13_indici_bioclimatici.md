<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 13/12/2026: indici bioclimatici, aridità classica, indici mensili e bootstrap di Zhang

Ramo `sviluppo_indici` (da `sviluppo` 9fc54b5), portato su `sviluppo` con un avanzamento rapido. Chiude le voci del punto 7 di «Cosa manca» diverse da SPI/SPEI e FWI (in lavorazione in parallelo sul ramo delle fasi B e C).

## Cosa è stato fatto

Nuovo modulo `edh_indici_clima.py`, chiamato da `edh_indici_nuovi.indici_nuovi_da_clim` con le stesse serie giornaliere di Tmax, Tmin e precipitazione già usate dagli altri indici aggiuntivi: nessun download aggiuntivo.

| Gruppo | Indici | Fonte primaria della definizione |
|---|---|---|
| Variabili bioclimatiche | BIO1-BIO19, annuali e sulla climatologia di finestra | O'Donnell e Ignizio 2012, USGS Data Series 691 ([doi:10.3133/ds691](https://doi.org/10.3133/ds691), [PDF](https://pubs.usgs.gov/ds/691/ds691.pdf)); [WorldClim](https://www.worldclim.org/data/bioclim.html) |
| Aridità classica | indice di De Martonne `P/(T + 10)` con 7 classi; pluviofattore di Lang `P/T` con 6 classi; quoziente pluviotermico di Emberger `2000 P/(M² − m²)` (M, m in K) con 4 piani e variante invernale | De Martonne 1926 (citazione; testo originale non consultato), classi di Baltas 2007 ([doi:10.1002/met.7](https://doi.org/10.1002/met.7)); Lang 1920 (citazione), classi da Češljar et al. 2021 ([doi:10.17707/AgricultForest.67.2.15](https://doi.org/10.17707/AgricultForest.67.2.15)); Emberger 1930 (citazione), formula e piani da [Encyclopédie de l'environnement](https://www.encyclopedie-environnement.org/en/zoom/the-emberger-index/) e dal [documento tecnico PIK](https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx) |
| Stagioni e regime | precipitazione di inverno (con il dicembre precedente), primavera, estate, autunno; regime pluviometrico come sigla delle iniziali (es. AIPE) e 8 classi dalla sigla (IAPE mediterraneo, AIPE submediterraneo, APIE sublitoraneo, PAIE e PAEI prealpino, APEI subalpino, AEPI subcontinentale, EAPI continentale, altre sigle «altro») | Rapetti e Vittorini 1989, Atti Soc. Tosc. Sci. Nat. 96 ([PDF](http://www.stsn.it/AttiA1989/piccini-pranzini/rapetti-vittorini.pdf)) |
| Indici mensili | tm, tx, tn, pr; TXx, TNx, TXn, TNn; DTR; Rx1day; Rx5day; TX10p, TX90p, TN10p, TN90p (dimensioni year e month, dataset `ind_h_mensili` e `ind_f_mensili`) | [ETCCDI, 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml): sono gli indici che ETCCDI definisce anche su base mensile |
| Bootstrap | Zhang et al. 2005 per TX10p, TX90p, TN10p, TN90p negli anni della base, annuali e mensili | Zhang, Hegerl, Zwiers e Kenyon 2005, J. Climate 18(11), 1641-1651 ([doi:10.1175/JCLI3366.1](https://doi.org/10.1175/JCLI3366.1)) |

Integrazione:

- registro (`edh_registro_indici.py`, `docs/REGISTRO_INDICI.md` rigenerato, nuova tabella degli indici mensili); bootstrap dichiarato «opzionale, predefinito spento» per i quattro indici a percentile;
- etichette italiane con unità (`edh_indici_clima.ETICHETTE`, `UNITA`, `NOMI_BREVI`; «mm/°C» in `edh_labels.UNITS`), descrizioni (`edh_descrizioni.py`), classi derivate in `edh_labels.CLASSI_DERIVATE`;
- report: tre gruppi nuovi di schede (variabili bioclimatiche, aridità classica, precipitazione stagionale e regime), mappe a classi per le quattro classi, sottosezione «Clima mensile (medie e totali mensili)» con tabella e due grafici d'area; quattro gruppi nuovi in «Formule e metodi» con i riferimenti (12 voci nuove in `edh_bibliografia.REG`);
- 7b: cinque famiglie nuove nel selettore (comprese la temperatura media e la precipitazione di ogni mese), differenza vuota per il regime (classe senza ordine);
- Excel: con `export_excel(..., indici_nuovi=...)` (cella 8 del notebook) i fogli `Indici_aggiuntivi`, `Indici_mensili`, `Clima_mensile`, `Classi_climatiche`; la 6c scrive anche `indici_mensili_storico.csv` e `indici_mensili_futuro.csv`;
- configurazione nelle Avanzate della sezione 6c: `INDICI_BOOTSTRAP_ZHANG = False`, `INDICI_MENSILI = True`;
- documenti: `docs/FORMULE.md` 11.1 e 11.2, manuale (capitoli 6.10 e 6.11, `tools/manuale_testo.py`, `docs/MANUALE_SOFTWARE.docx` rigenerato), `docs/MAPPA_INDICI_7B.md`, `docs/ETICHETTE_INDICATORI.md`, `docs/STATO_AVANZAMENTO.md`.

## Prove

- `test_indici_clima.py` (17 test) con valori calcolati a mano: BIO1 9,25 °C, BIO4 7,1662 °C, BIO15 50,226 % su una climatologia di 12 mesi scritta nel test; De Martonne 35,32, Lang 73,51, Emberger 77,33; regime con la regola di parità I, P, E, A; inverno con il dicembre precedente e primo inverno NaN; indici mensili su serie costruite giorno per giorno; bootstrap a mano su una base di 3 anni; opzioni della 6c nelle Avanzate e passate al calcolo.
- `test_xclim_differenziale.py`: bootstrap di TX90p, TX10p, TN90p e TN10p uguale a `xclim.compute.<indice>(..., bootstrap=True)` (xclim 1.0.1) entro 1e-9 giorni su una serie sintetica con calendario di 365 giorni, base 1981-1985 e serie 1981-1990; negli anni della base il risultato cambia, fuori no.
- `test_report_indici_nuovi.py`: sul report sintetico ci sono le schede e i gruppi di metodo nuovi; climatologia mensile e regime a mano (pioggia costante di 0,864 mm al giorno: gennaio 26,78 mm, regime PEAI per parità tra primavera ed estate); fogli Excel e valori del foglio `Indici_mensili`; famiglie della 7b, valori di gennaio e differenza vuota del regime.
- `test_figure_report.py`: le figure nuove (mappe a classi e grafici mensili) rispettano corpo minimo, testi dentro la figura e legende con le sole classi presenti.

Esito della suite completa: vedi `docs/STATO_AVANZAMENTO.md` (aggiornamento del 13/12/2026).

## Limiti dichiarati

- Le definizioni (BIO, De Martonne, Lang, Emberger, regime) sono climatologiche, nate su normali di 30 anni; le finestre della pipeline sono più brevi (di solito 20 anni). Classi e regime sono assegnati sulla climatologia di finestra della cella o dell'area, mai come media di classi: sono indicativi.
- Il periodo di base dei percentili è dinamico (ultimi 30 anni dello storico, o tutto lo storico se più corto): con basi corte le soglie sono meno stabili e i risultati non sono confrontabili con quelli su 1961-1990.
- BIO4 è in °C senza il fattore 100 di WorldClim; BIO15 usa 1 + media mensile al denominatore (ANUSPLIN, O'Donnell e Ignizio 2012). I trimestri passano da dicembre a gennaio dell'anno dopo; nell'ultimo anno della serie sono riavvolti sullo stesso anno.
- Il primo inverno della serie (senza il dicembre precedente) è NaN.
- Emberger: classi del solo Q2 con soglie fisse (30, 50, 90); il climagramma originale ha confini curvi in funzione di m e non è riprodotto.
- De Martonne 1926, Lang 1920 ed Emberger 1930 non sono stati letti sul testo originale: formula e classi vengono da fonti secondarie citate. Il sito di Rapetti e Vittorini risponde solo in http.
- Bootstrap solo per TX10p, TX90p, TN10p e TN90p (WSDI, CSDI, R95pTOT, R99pTOT, EHF e Lancet restano senza) e solo sulla serie delle soglie: con n anni di base servono n(n − 1) serie di soglie, quindi è spento per default.
- Indici ETCCDI senza definizione mensile (SU, FD, TR, ID, R10mm, CWD, CDD, WSDI, CSDI, GSL) restano annuali.
- Non provato con dati EDH reali né in Colab; tutte le prove usano dati sintetici senza rete.
