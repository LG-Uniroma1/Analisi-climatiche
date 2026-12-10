# tmr_shade: Temperatura media radiante all'ombra

| Campo | Valore |
|---|---|
| Nome nel codice | `tmr_shade` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `mean_radiant_temperature(shade=True)` |
| Variabili di ingresso | come tmr_sun + t2m |

## Definizione

Tmr con riduzione per fattore di vista del cielo `svf` (default 0.5).

## Procedura di calcolo

1. Ld' = svf Ld + (1 - svf) 0.95 sigma T^4.
2. D' = svf D; diretta = 0.
3. Stessa formula di `tmr_sun` con questi termini.

Formula sintetica: `come tmr_sun con Ld', D', BNI = 0`

## Ipotesi e limiti

- L'ombra e uniforme (`svf_shade`), non una geometria reale.
- `refl` e `lu` non sono ridotti: probabile sovrastima di Tmr all'ombra (non quantificata).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formula a sei direzioni con fattori angolari 0.06 (alto, basso) e 0.22 (quattro laterali), da cui 0.5 (D + R) e 0.5 (Ld + Lu) nell'ipotesi di isotropia; fattore di proiezione per persona in piedi fp = 0.308 cos(el (0.998 - el^2/50000)); assorbimento 0.7, emissivita 0.97. I pesi e il fattore di proiezione sono quelli noti dalla letteratura (Thorsson et al. 2007) ma non sono stati riletti sulla fonte. Controllo numerico: mezzogiorno estivo (ghi 800, diffusa 150, diretta normale 700, elevazione 60 gradi, Ta 32 degC) -> Tmr 55.5 degC (Tmr - Ta circa 23 K); notte serena (Ta 20 degC) -> 10.7 degC (Tmr - Ta circa -9 K): entrambi plausibili e dentro il dominio UTCI.

## Limiti dell'approccio

- Nessun ostacolo (edifici, alberi): per canyon urbani servono modelli come SOLWEIG.
- Persona in piedi, assorbimento e emissivita fissi.
- La radiazione diffusa e quella riflessa dipendono dall'albedo e dalla temperatura della cella (`lu`, `refl`), non del sito.
- All'ombra l'ombra e un fattore di vista del cielo uniforme (`svf_shade` = 0.5): `refl` e `lu` non sono ridotti, probabile sovrastima di Tmr all'ombra (non quantificata).
- Radiazione dal dataset standard (circa 0.35-0.44 gradi) interpolata: nessuna informazione sub-cella.
- Convenzione temporale dei flussi (`offset_min` = -30 min) non verificata sui dati.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
