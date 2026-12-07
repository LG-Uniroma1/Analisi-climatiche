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
