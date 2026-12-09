# Verifica scientifica e limiti degli indicatori

Data: 28/11/2026. Codice di riferimento: branch `main`, commit `16f0b23`. Il file raccoglie, per gruppi di indicatori, l'esito della verifica e i limiti dell'approccio. Il quadro d'insieme e in `docs/VERIFICA_SCIENTIFICA.md`. Le stesse sezioni possono essere aggiunte a ogni scheda con `python tools/aggiungi_verifica_schede.py indicatori`.

**Livelli di esito:** *Verificata su fonte* (confronto con il testo di una fonte consultata); *Controllo numerico* (ricalcolo con valori d'esempio e coerenza interna); *Non verificabile qui* (norma o fonte non consultata); *Definizione di progetto* (soglia o aggregazione scelta dal progetto, non standard). I valori di riferimento "ricordati" non sono stati riletti sulla fonte.

## Limiti comuni a tutti gli indicatori

- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici).
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti con osservazioni (nessuna correzione del bias nella pipeline): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
- Screening, non valutazione regolatoria: l'indice e comparativo; la zona piu piccola di una cella riceve il valore della cella (centroide); bias del modello rispetto a ERA5 su Roma (+0,8 gradi C sulla media riferito dal proprietario, soglie fisse sovrastimate; nel report i numeri vengono dal rapporto di validazione se presente); correzione QDM opzionale; LST diversa dalla temperatura dell'aria; OpenStreetMap incompleto; impermeabilizzazione ISPRA come proxy; pesi preimpostati; scala del pericolo oltre la saturazione (tetto 3,0, scelta di progetto).

## Limiti comuni agli indicatori giornalieri di temperatura

Valgono per `tmean`, `TXx`, `TNx`, `TNn`, `summer_days`, `tropical_nights`, `frost_days`, `hot_days`, `very_hot_days`, `HDD`, `CDD`, `heatwave_*`.

- Massimi e minimi giornalieri sono ricavati da 24 valori istantanei orari: sottostimano gli estremi reali (nessuna misura sub-oraria).
- Il giorno e il giorno UTC, non quello locale: per l'Italia lo scarto e di 1-2 ore e il massimo diurno cade nello stesso giorno, ma per altre longitudini l'effetto puo essere maggiore e puo spezzare la notte tra due giorni.

## Temperatura: media, massimi e minimi annuali

**Indicatori:** `tmean`, `TXx`, `TNx`, `TNn`. **Esito:** controllo numerico / coerenza interna.

Formula banale (media/massimo/minimo di serie giornaliere). Coerente con ETCCDI TXx, TNx, TNn, che pero sono definiti su base mensile: la versione annuale e un'aggregazione scelta dal progetto.

## Conteggi ETCCDI di temperatura

**Indicatori:** `summer_days`, `tropical_nights`, `frost_days`. **Esito:** verificata su fonte.

Soglia e verso della disuguaglianza coincidono con la definizione ETCCDI (SU: TX > 25 degC; TR: TN > 20 degC; FD: TN < 0 degC), letta sulla pagina ETCCDI.

## Giorni caldi con soglia di convenzione

**Indicatori:** `hot_days`, `very_hot_days`. **Esito:** definizione di progetto.

Conteggio con soglia di convenzione (30 e 35 degC): non e un indice ETCCDI. La procedura di conteggio e la stessa degli indici ETCCDI.

- La soglia fissa non tiene conto dell'adattamento locale (percentili del clima di riferimento).

## Gradi-giorno

**Indicatori:** `HDD`, `CDD`. **Esito:** definizione di progetto.

Formula standard dei gradi-giorno, somma dei superamenti rispetto a una base. Le basi (18 degC riscaldamento, 24 degC raffrescamento) sono scelte del progetto e non coincidono con le norme nazionali sul riscaldamento.

- Con la base di 24 degC `CDD` indica *Cooling Degree Days*: non confondere con il CDD ETCCDI (giorni asciutti consecutivi), che qui e `cdd_dry`.
- Temperatura media giornaliera = media di 24 valori orari, non (Tmax+Tmin)/2 come nella pratica di molte norme.

## Ondate di calore

**Indicatori:** `heatwave_events`, `heatwave_days`, `heatwave_maxlen`. **Esito:** definizione di progetto.

Algoritmo di conteggio di sequenze (`run_stats`) controllato leggendo il codice: un evento e contato al raggiungimento della lunghezza minima, i giorni in evento includono i giorni successivi. La definizione (Tmax > 35 degC per almeno 3 giorni) non e quella ETCCDI WSDI (>= 6 giorni con TX sopra il 90 percentile calendariale del 1961-1990).

- Soglia assoluta: in climi diversi 35 degC ha significato diverso; non e un indicatore di impatto sulla salute.
- Il calcolo anno per anno interrompe le sequenze al 31 dicembre (effetto trascurabile per eventi estivi).
- `heatwave_maxlen` include anche sequenze piu corte di 3 giorni.

## Umidita relativa e vento

**Indicatori:** `rh_mean`, `wind_mean`, `wind_max`. **Esito:** controllo numerico / coerenza interna.

Medie e massimi di serie orarie; nessuna formula complessa.

- La media annua dell'umidita relativa non e pesata per temperatura e non rappresenta il disagio da caldo-umido.
- Il vento e la media oraria di cella a 10 m: non e la raffica e non rappresenta il vento al suolo in ambiente urbano.

## Precipitazione

**Indicatori:** `prcptot`, `rx1day`, `rx5day`, `wet_days`, `heavy_rain_days`, `cdd_dry`. **Esito:** verificata su fonte, con differenze dallo standard.

Definizioni confrontate con ETCCDI: Rx5day (somma su 5 giorni che termina nel giorno k) e R20mm (RR >= 20 mm) coincidono; CDD (RR < 1 mm) coincide con `cdd_dry`. Differenze: `prcptot` somma tutti i giorni, ETCCDI PRCPTOT solo i giorni con RR >= 1 mm; Rx1day e Rx5day sono mensili in ETCCDI, qui annuali.

- La precipitazione e un flusso medio orario del modello (`avg_tprate`): unita e intervallo di media non verificati sui dati.
- La precipitazione di un modello a 5 km non risolve i temporali convettivi: le intensita estreme (Rx1day, giorni R20mm) sono tipicamente sottostimate.
- Il giorno UTC puo spezzare un evento di pioggia tra due giorni.
- Il calcolo anno per anno interrompe le sequenze asciutte al 31 dicembre.

## Ore con temperatura sopra soglia

**Indicatori:** `h_t2m_c_ge30`, `h_t2m_c_ge35`. **Esito:** definizione di progetto.

Conteggio delle ore con T >= soglia; procedura banale, soglie di convenzione.

- Valore orario istantaneo del modello: un'ora alla volta, senza persistenza o durata minima.
- Non include effetti di umidita, vento o radiazione.

## Heat Index (NWS)

**Indicatori:** `heat_index`, `heat_index_max`, `h_heat_index_ge32`, `h_heat_index_ge39`. **Esito:** verificata su fonte.

Coefficienti della regressione di Rothfusz, formula semplice di Steadman e correzioni (RH < 13% con 80 <= T <= 112 F: sottratta; RH > 85% con 80 <= T <= 87 F: aggiunta) confrontati con la pagina NWS/WPC: coincidono. Controllo numerico: T = 80, 90, 90, 100 F con RH = 40, 50, 70, 40% danno 79.6, 94.6, 105.9, 109.3 F, coerenti con i valori approssimativi della tabella NWS ricordati (non riletti dalla fonte).

- Definito per l'ombra e vento debole: non include radiazione.
- Regressione non valida per condizioni estreme oltre il campo dei dati di Steadman e non appropriata sotto circa 80 F (26.7 degC), dove si usa la formula semplice (fonte NWS/WPC).
- Le soglie di 32 e 39 degC sono scelte del progetto: non verificate rispetto alle categorie NWS.

## Humidex

**Indicatore:** `humidex`. **Esito:** controllo numerico.

Formula di Masterton e Richardson con pressione di vapore da Td (5417.753, 273.16): per T = 30 degC e Td = 20 degC fornisce 37.6, coerente con le tabelle humidex canadesi (valore di riferimento ricordato, non riletto).

- Non include radiazione ne vento.
- Calcolato con T e Td istantanee orarie del modello.

## Bulbo umido di Stull

**Indicatore:** `twb`. **Esito:** controllo numerico.

Formula di Stull (2011) ricalcolata: T = 20 degC, RH = 50% fornisce 13.70 degC, in accordo con l'esempio dell'articolo ricordato (13.7 degC, non riletto). Il campo di validita dichiarato (RH 5-99%, T -20..50 degC) e imposto in parte nel codice (RH limitata a 5-99%).

- Valida alla pressione standard a livello del mare: la quota non e considerata.
- Errori maggiori con RH molto bassa e T alta (limite dichiarato da Stull).
- E un bulbo umido psicrometrico, non il bulbo umido naturale usato dal WBGT.

## Temperatura apparente

**Indicatore:** `apparent_t`. **Esito:** controllo numerico.

Formula Steadman/BoM all'ombra AT = Ta + 0.33 e - 0.70 ws - 4.00 con e in hPa da RH e T: per 30 degC, RH 50%, 2 m/s fornisce 31.6 degC. Nessuna fonte consultata in questa verifica.

- Versione senza radiazione.
- Usa il vento a 10 m: il modello originale impiega un vento riferito a un'altezza ridotta.

## WBGT all'ombra

**Indicatori:** `wbgt_shade`, `wbgt_shade_max`, `h_wbgt_shade_ge28`, `h_wbgt_shade_ge31`. **Esito:** non verificabile qui.

WBGT interno/all'ombra = 0.7 Tnwb + 0.3 Tg: nel codice Tnwb e sostituito dal bulbo umido psicrometrico di Stull e Tg da T. La norma ISO 7243 non e stata consultata.

- Approssimazione senza radiazione e con Tnwb ~ Tw psicrometrico: non e una misura WBGT conforme a ISO 7243.
- Le soglie 28 e 31 degC sono di convenzione del progetto: non verificate rispetto ai limiti di esposizione lavorativa.

## UTCI all'ombra

**Indicatori:** `utci`, `h_utci_shade_ge32`, `h_utci_shade_ge38`, `h_utci_shade_ge46`, `utci_h_classi`. **Esito:** non verificabile qui.

UTCI calcolato con `pythermalcomfort` (non reimplementato). Ingressi coerenti con la definizione: T, RH, vento a 10 m (limitato a 0.5-17 m/s) e Tmr. Con Tmr = T non c'e radiazione.

- Senza il sole il UTCI sottostima lo stress in pieno sole: va letto come UTCI all'ombra.
- `limit_inputs=False`: fuori dal dominio di validita (Tmr - T tra -30 e +70 K) il valore non diventa NaN e non e segnalato.
- Le classi di stress sono quelle standard UTCI; l'incertezza dell'approssimazione polinomiale rispetto al modello fisiologico non e propagata.

## Temperatura media radiante (Tmr)

**Indicatori:** `tmr_sun`, `tmr_shade`, `tmr_sun_max`, `h_tmr_sun_ge60`, `h_tmr_sun_ge70`. **Esito:** controllo numerico.

Formula a sei direzioni con fattori angolari 0.06 (alto, basso) e 0.22 (quattro laterali), da cui 0.5 (D + R) e 0.5 (Ld + Lu) nell'ipotesi di isotropia; fattore di proiezione per persona in piedi fp = 0.308 cos(el (0.998 - el^2/50000)); assorbimento 0.7, emissivita 0.97. I pesi e il fattore di proiezione sono quelli noti dalla letteratura (Thorsson et al. 2007) ma non sono stati riletti sulla fonte. Controllo numerico: mezzogiorno estivo (ghi 800, diffusa 150, diretta normale 700, elevazione 60 gradi, Ta 32 degC) -> Tmr 55.5 degC (Tmr - Ta circa 23 K); notte serena (Ta 20 degC) -> 10.7 degC (Tmr - Ta circa -9 K): entrambi plausibili e dentro il dominio UTCI.

- Nessun ostacolo (edifici, alberi): per canyon urbani servono modelli come SOLWEIG.
- Persona in piedi, assorbimento e emissivita fissi.
- La radiazione diffusa e quella riflessa dipendono dall'albedo e dalla temperatura della cella (`lu`, `refl`), non del sito.
- All'ombra l'ombra e un fattore di vista del cielo uniforme (`svf_shade` = 0.5): `refl` e `lu` non sono ridotti, probabile sovrastima di Tmr all'ombra (non quantificata).
- Radiazione dal dataset standard (circa 0.35-0.44 gradi) interpolata: nessuna informazione sub-cella.
- Convenzione temporale dei flussi: `offset_min` = +30 min per il Climate DT (`OFFSET_CLIMATE_DT`, ora che inizia al timestamp), -30 min per ERA5; il +30 deriva da una sola verifica su Roma, 1-5 luglio 2010.

## WBGT al sole

**Indicatori:** `wbgt_sun`, `wbgt_sun_max`, `h_wbgt_sun_ge28`, `h_wbgt_sun_ge31`. **Esito:** non verificabile qui.

Forma WBGT esterno = 0.7 Tnwb + 0.2 Tg + 0.1 Ta (come ISO 7243, norma non consultata) con Tnwb ~ Tw psicrometrico. Equazione del globo Tg^4 + c (Tg - Ta) = Tmr^4, con c = 1.1e8 v^0.6 / (eps D^0.4), nella forma della convezione forzata di ISO 7726 (norma non consultata): la risoluzione numerica reintroduce Tmr entro 0.1 degC per v = 0.5, 2, 5 m/s (Tmr = 55.6 degC).

- Il vento e quello a 10 m, mentre ISO 7726 usa quello all'altezza del globo (circa 1.1 m): piu vento = Tg piu bassa. Con Ta 32 degC e Tmr 55.6 degC, Tg vale 42.6, 38.1 e 35.9 degC per 0.5, 2 e 5 m/s (contributo a WBGT: 0.2 Tg, differenza fino a circa 1.3 K).
- Tnwb sostituito dal bulbo umido psicrometrico: sottostima l'effetto del sole sul bulbo umido naturale.
- Da usare per confronti relativi, non per limiti di esposizione lavorativa (verificare con un modello come Liljegren).

## UTCI al sole

**Indicatori:** `utci_sun`, `utci_shade_tmr`, `utci_sun_max`, `utci_shade_tmr_max`, `h_utci_sun_ge32`, `h_utci_sun_ge38`, `h_utci_shade_tmr_ge32`, `h_utci_shade_tmr_ge38`. **Esito:** non verificabile qui.

UTCI via `pythermalcomfort` con Tmr da radiazione: eredita la verifica di `tmr_sun` / `tmr_shade`.

- Eredita tutti i limiti di Tmr (nessun ostacolo, ombra uniforme, radiazione di cella interpolata).
- `limit_inputs=False`: i valori fuori dominio non sono segnalati e non e presente un rapporto sulle ore fuori dominio.
- I conteggi di ore sopra 32 e 38 degC sono molto sensibili al bias della radiazione e della temperatura del modello.

## Indicatori combinati sole/ombra

**Indicatori:** `h_utci_ge32`, `h_utci_ge38`, `h_wbgt_ge28`, `h_wbgt_ge31`. **Esito:** definizione di progetto.

Miscela lineare (1 - s) sole + s ombra delle ore sopra soglia, controllata sul codice. Non e una media fisica.

- La quota di ombra `ombra_pct` e un parametro d'ingresso unico per zona: non rappresenta la variazione nel tempo (ombra che si sposta) ne la differenza tra ombra di edifici e di alberi.
- Combinare linearmente conteggi di ore e un'approssimazione: la relazione reale tra ombra e ore di stress non e lineare.
- Quando manca uno dei due indicatori la chiave e esclusa e i pesi sono rinormalizzati, cambiando il significato dell'indice.

## Campi radiativi

**Indicatore:** `campi_radiativi`. **Esito:** controllo numerico.

Conversioni di segno e unita controllate sul codice (flussi netti -> componenti); il controllo Lu/(sigma skt^4) tra 0.7 e 1.3 e un controllo di segno, non una validazione.

- Le unita e l'intervallo di media dei flussi Climate DT non sono verificati sui dati.
- Risoluzione circa 0.35-0.44 gradi.
- Nessuna correzione del bias con ERA5 nella pipeline.

## Geometria solare

**Indicatore:** `geometria_solare`. **Esito:** controllo numerico.

Declinazione (Spencer): al 21 giugno 23.45 gradi (valore astronomico 23.44). Equazione del tempo di Spencer. Erbs: continua a kt = 0.22 (0.9802 e 0.9799) e a kt = 0.80 (0.1653 e 0.165).

- Precisione della posizione solare di circa 0.5 gradi: sufficiente per medie orarie, non per applicazioni di precisione.
- Con la diretta stimata da Erbs l'errore non e quantificato (`validate_tmr_decomposition` lo stima solo con ERA5).
- Geometria al punto medio dell'intervallo: dipende da `offset_min` (+30 min per il Climate DT, verificato solo su Roma, 1-5 luglio 2010).

## Variabili orarie di base

**Indicatori:** `rh`, `wind10`, `wdir`, `pr_mm_h`. **Esito:** controllo numerico.

Formule standard controllate sul codice: Magnus 17.62/243.12 (RH); vettore del vento; direzione meteorologica (270 - atan2(v, u)); conversione kg m-2 s-1 -> mm/h.

- Magnus sull'acqua anche sotto 0 degC.
- Le statistiche d'area della direzione vanno fatte sui campioni, non sulla media degli angoli.
- Unita e convenzione dei flussi di precipitazione non verificate sui dati.

## Indice di rischio H x E x V

**Indicatori:** `H_pericolo`, `E_esposizione`, `V_vulnerabilita`, `R_rischio`, `dR`, `ombra_frac`. **Esito:** definizione di progetto.

Struttura H x E x V coerente con il quadro concettuale del rischio come interazione di pericolo, esposizione e vulnerabilita; la media geometrica (con pavimento 0.02) e una scelta di aggregazione del progetto.

- Indice composito: l'ordinamento dipende da pesi, range e normalizzazioni, tutti segnaposto non calibrati.
- La media geometrica limita la compensazione tra componenti ma non elimina l'arbitrarieta; il pavimento 0.02 impedisce che un fattore nullo annulli il rischio.
- E e V sono costanti nel tempo: dR riflette solo la variazione del pericolo.
- Le normalizzazioni relative (min-max tra le zone) rendono i punteggi non confrontabili tra progetti diversi.
- Non e una probabilita ne un danno atteso: indice di screening.

## Sensibilita del rischio

**Indicatore:** `sensibilita_rischio`. **Esito:** definizione di progetto.

Monte Carlo sui pesi (lognormale, sigma 0.4, 500 estrazioni): procedura standard per l'analisi di sensibilita, controllata sul codice.

- Considera solo l'incertezza sui pesi, non quella sui range, sulle normalizzazioni, sui dati climatici o sulle soglie.
- La scelta di sigma = 0.4 e del seed e arbitraria.

## Differenze e statistiche per cella

**Indicatori:** `delta`, `statistiche_cella`. **Esito:** controllo numerico.

Differenza futuro - storico di medie su finestre; delta_pct omessa dove l'unita non e un rapporto.

- La variazione percentuale con base prossima a zero e instabile.
- Nessuna significativita statistica (test o intervalli).
