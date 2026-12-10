# geometria_solare: Geometria solare e separazione diretta/diffusa (cosz, elev, kt, dirh, dif, bni)

| Campo | Valore |
|---|---|
| Nome nel codice | `geometria_solare` |
| Categoria | orario derivato (con il sole) |
| Unita | adimensionale / gradi / W m-2 |
| Modulo e funzione | edh_radiation.py, `solar_geometry`, `cos_zenith`, `split_direct_diffuse` |
| Variabili di ingresso | ghi, toa/dirh, time, lat, lon |

## Definizione

Coseno dello zenit, elevazione, indice di chiarezza, componente diretta orizzontale, diffusa e diretta normale.

## Procedura di calcolo

1. Tempo = timestamp + `offset_min`: metà dell'intervallo di media. Nella pipeline +30 min per il Climate DT (`OFFSET_CLIMATE_DT`, ora che inizia al timestamp) e -30 min per ERA5 (`OFFSET_ERA5`); -30 resta il valore predefinito delle funzioni di basso livello di `edh_radiation`.
2. Declinazione (serie di Fourier), equazione del tempo, angolo orario da longitudine.
3. cosz = sin(lat) sin(dec) + cos(lat) cos(dec) cos(ha); elev = asin(cosz).
4. kt = ghi / toa (o ghi / (1361 E0 cosz)); se `dirh` e presente la diretta e quella, altrimenti diffusa = Erbs(kt) x ghi.
5. bni = dirh / cosz limitata a 1.2 x 1361.

Formula sintetica: `bni = dirh / cosz; dif = ghi - dirh`

## Ipotesi e limiti

- Di giorno solo se cosz > 0.05.
- Modello di Erbs per la diffusa se manca la diretta: errore non quantificato (`validate_tmr_decomposition` lo stima solo con ERA5).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Declinazione (Spencer): al 21 giugno 23.45 gradi (valore astronomico 23.44). Equazione del tempo di Spencer. Erbs: continua a kt = 0.22 (0.9802 e 0.9799) e a kt = 0.80 (0.1653 e 0.165).

## Nota del 10/12/2026: frazione diffusa locale da CAMS

Con la sezione 5g (`docs/CAMS.md`) la curva di Erbs puo essere sostituita da una curva kd(kt) calibrata su dati orari CAMS (`edh_radiation.KD_FN`, `kd_personalizzata`); senza chiave ADS resta Erbs. Non provato con dati CAMS reali.

## Limiti dell'approccio

- Precisione della posizione solare di circa 0.5 gradi: sufficiente per medie orarie, non per applicazioni di precisione.
- Con la diretta stimata da Erbs l'errore non e quantificato (`validate_tmr_decomposition` lo stima solo con ERA5).
- Geometria al punto medio dell'intervallo: dipende da `offset_min` non verificato.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
