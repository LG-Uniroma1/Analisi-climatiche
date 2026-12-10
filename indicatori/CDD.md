# CDD: Gradi-giorno di raffrescamento

| Campo | Valore |
|---|---|
| Nome nel codice | `CDD` |
| Categoria | annuale |
| Unita | degC giorno/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Somma annua degli eccessi della temperatura media giornaliera rispetto a 24 degC.

## Procedura di calcolo

1. Tmedia giornaliera (giorno UTC).
2. Per ogni giorno: max(Tmedia - 24, 0).
3. Somma sull'anno.

Formula sintetica: `CDD = sum_d max(Tmean_d - 24, 0)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Attenzione al nome: qui CDD = *Cooling Degree Days* (base `THR['cdd_base']` = 24 degC). Non e il CDD ETCCDI (*Consecutive Dry Days*), che in questo codice si chiama `cdd_dry`.
- Definizione del progetto, diversa da Eurostat: la versione Eurostat e [`CDD_eurostat`](CDD_eurostat.md).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Formula standard dei gradi-giorno, somma dei superamenti rispetto a una base. Le basi (18 degC riscaldamento, 24 degC raffrescamento) sono scelte del progetto e non coincidono con le norme nazionali sul riscaldamento.

## Limiti dell'approccio

- Massimi e minimi giornalieri sono ricavati da 24 valori istantanei orari: sottostimano gli estremi reali (nessuna misura sub-oraria).
- Il giorno e il giorno UTC, non quello locale: per l'Italia lo scarto e di 1-2 ore e il massimo diurno cade nello stesso giorno, ma per altre longitudini l'effetto puo essere maggiore e puo spezzare la notte tra due giorni.
- Con la base di 24 degC `CDD` indica *Cooling Degree Days*: non confondere con il CDD ETCCDI (giorni asciutti consecutivi), che qui e `cdd_dry`.
- Temperatura media giornaliera = media di 24 valori orari, non (Tmax+Tmin)/2 come nella pratica di molte norme.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
