# humidex: Humidex

| Campo | Valore |
|---|---|
| Nome nel codice | `humidex` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `humidex` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Indice canadese di disagio da caldo-umido.

## Procedura di calcolo

1. e = 6.11 exp(5417.753 (1/273.16 - 1/(273.15 + Td))).
2. humidex = T + 0.5555 (e - 10).

Formula sintetica: `H = T + (5/9)(e - 10)`

## Ipotesi e limiti

- Non include radiazione ne vento.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Humidex, EnergyPlus Engineering Reference](https://bigladdersoftware.com/epx/docs/24-2/engineering-reference/resilience-metrics.html)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formula di Masterton e Richardson con pressione di vapore da Td (5417.753, 273.16): per T = 30 degC e Td = 20 degC fornisce 37.6, coerente con le tabelle humidex canadesi (valore di riferimento da me ricordato, non riletto).

## Limiti dell'approccio

- Non include radiazione ne vento.
- Calcolato con T e Td istantanee orarie del modello.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
