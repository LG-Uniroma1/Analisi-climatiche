# campi_radiativi: Campi radiativi (ghi, refl, ld, lu, toa, dirh, skt_c, tcc)

| Campo | Valore |
|---|---|
| Nome nel codice | `campi_radiativi` |
| Categoria | orario derivato (con il sole) |
| Unita | W m-2 (skt_c in degC, tcc adimensionale) |
| Modulo e funzione | edh_radiation.py, `radiation_fields` |
| Variabili di ingresso | avg_sdswrf, avg_sdlwrf (obbligatori); avg_snswrf, avg_snlwrf, avg_tdswrf, avg_sdirswrf, skt, tcc (opzionali) |

## Definizione

Campi radiativi dal dataset standard del Climate DT, portati sulla griglia fine (`to_fine_grid`).

## Procedura di calcolo

1. ghi = avg_sdswrf (>= 0); refl = avg_sdswrf - avg_snswrf; ld = avg_sdlwrf; lu = avg_sdlwrf - avg_snlwrf; toa = avg_tdswrf; dirh = avg_sdirswrf; skt_c = skt - 273.15.
2. Controllo di segno: mediana di Lu/(sigma skt^4) deve stare in (0.7, 1.3), altrimenti avviso.
3. Interpolazione lineare sulla griglia fine (o nearest se la griglia standard ha < 2 celle per asse) e riallineamento temporale nearest entro 31 minuti.

Formula sintetica: `vedi `proc``

## Ipotesi e limiti

- Flussi medi orari: convenzione sull'intervallo di media non verificata (`check_solar_timing`).
- Risoluzione circa 0.35-0.44 gradi: l'interpolazione non crea informazione.
- Nessuna correzione del bias con ERA5 nella pipeline (la funzione `correct_radiation`, mai collegata, e stata rimossa il 09/12/2026; recupero: `git show 28e019d:edh_radiation.py`).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Conversioni di segno e unita controllate sul codice (flussi netti -> componenti); il controllo Lu/(sigma skt^4) tra 0.7 e 1.3 e un controllo di segno, non una validazione.

## Limiti dell'approccio

- Le unita e l'intervallo di media dei flussi Climate DT non sono verificati sui dati.
- Risoluzione circa 0.35-0.44 gradi.
- Nessuna correzione del bias con ERA5 nella pipeline.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
