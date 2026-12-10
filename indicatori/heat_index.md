# heat_index: Heat Index (NWS)

| Campo | Valore |
|---|---|
| Nome nel codice | `heat_index` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `heat_index_nws` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Temperatura apparente NWS da temperatura e umidita relativa.

## Procedura di calcolo

1. T in F.
2. simple = 0.5 (T + 61 + 1.2 (T - 68) + 0.094 RH).
3. Se (simple + T)/2 >= 80 F si usa la regressione di Rothfusz (9 coefficienti).
4. Correzione sottrattiva se RH < 13% e 80 <= T <= 112 F; correzione additiva se RH > 85% e 80 <= T <= 87 F.
5. Risultato riconvertito in degC.

Formula sintetica: `HI = -42.379 + 2.049 T + 10.143 RH - 0.2248 T RH - 6.838e-3 T^2 - 5.482e-2 RH^2 + 1.229e-3 T^2 RH + 8.528e-4 T RH^2 - 1.99e-6 T^2 RH^2 (T in F)`

## Ipotesi e limiti

- Definito per condizioni all'ombra e vento debole; non include radiazione.
- Meno affidabile fuori dal dominio di regressione (T < circa 26.7 degC / 80 F).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [NWS/WPC, equazione dell'Heat Index](https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml); [Rothfusz 1990, NWS SR 90-23](https://www.weather.gov/media/ffc/ta_htindx.PDF)

## Verifica scientifica

**Esito:** Verificata su fonte.

Coefficienti della regressione di Rothfusz, formula semplice di Steadman e correzioni (RH < 13% con 80 <= T <= 112 F: sottratta; RH > 85% con 80 <= T <= 87 F: aggiunta) confrontati con la pagina NWS/WPC: coincidono. Controllo numerico: T = 80, 90, 90, 100 F con RH = 40, 50, 70, 40% danno 79.6, 94.6, 105.9, 109.3 F, coerenti con i valori approssimativi della tabella NWS che ricordo (non riletti dalla fonte).

## Limiti dell'approccio

- Definito per l'ombra e vento debole: non include radiazione.
- Regressione non valida per condizioni estreme oltre il campo dei dati di Steadman e non appropriata sotto circa 80 F (26.7 degC), dove si usa la formula semplice (fonte NWS/WPC).
- Le soglie di 32 e 39 degC sono scelte del progetto: non verificate rispetto alle categorie NWS.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
