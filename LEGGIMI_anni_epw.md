# Anni tipo, anni estremi ed EPW

Moduli: `edh_weather_years.py` (validazione, anno tipo semplificato, anno estremo, esportazione EPW), `edh_tmy_sandia.py` (persistenza, raccordo dei mesi, lettore di controllo `check_epw`) e il notebook `anni_climatici_epw_edh.ipynb`.

## Input richiesto
- Tabella ORARIA gia estratta: l'estrazione da Earth Data Hub non e inclusa.
- Indice con fuso orario esplicito (UTC), istanti di INIZIO ora; `stamp='end'` se sono istanti di fine ora.
- Mappatura colonne e unita esplicita (T in K o degC, pressione in Pa o hPa, radiazione in W/m2, J/m2 su UN'ora o Wh/m2, vento in m/s, UR in %, direzione in gradi). Nulla viene dedotto.
- Servono ghi, dni, dhi e infrared dello stesso intervallo orario. IFS-NEMO high non ha la radiazione: servono ERA5 o IFS-NEMO standard (nomi e unita da verificare sui dati).
- Almeno 10 anni civili completi in ora locale standard. Valori mancanti o fuori range generano un errore, non un riempimento.

## Funzioni principali
- `from_mapping`, `normalize_time`, `validate`, `complete_years`.
- `typical_year` (FS pesata semplificata) e `typical_year_sandia` (con persistenza e raccordo a rampa).
- `extreme_year` (caldo o freddo, un anno reale intero, giorno bisestile rimosso).
- `export_epw` (8760 righe, 35 campi, JSON di QA e CSV dei timestamp sorgente) e `check_epw` (lettore indipendente).

## Limiti da tenere presenti
- Non sono TMY ne ISO 15927-4 certificati: il metodo Sandia e un'interpretazione (FS pesata al posto dei nove indici, raccordo a rampa al posto del curve fitting). Radiazione e infrarosso non vengono raccordati.
- Gli anni estremi sono anni reali, non periodi di ritorno.
- Gli EPW non sono validati con EnergyPlus; non contengono design day. `check_epw` non e EnergyPlus.
- La chiusura della radiazione usa una geometria solare approssimata (tolleranza sul 95 percentile: 100 W/m2).
- I test (`test_results_anni_epw.csv`, `test_results_tmy_sandia.csv`) usano solo dati sintetici. I 32 controlli di `edh_weather_years` sono stati eseguiti su una copia con docstring abbreviate (stessa logica). Nessun dato EDH reale e stato usato e il notebook non e stato eseguito in Colab.
