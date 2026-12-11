# Verifica scientifica delle formule

Data: 28/11/2026. Codice di riferimento: branch `main`, commit `16f0b23`. La verifica e fatta sul codice e sul testo delle schede degli indicatori. Il file `tools/aggiungi_verifica_schede.py` aggiunge alle schede esistenti le sezioni "Verifica scientifica" e "Limiti dell'approccio".

## Metodo e livelli di verifica

| Livello | Significato |
|---|---|
| Verificata su fonte | Formula o definizione confrontata con il testo della fonte consultata in questa verifica |
| Controllo numerico | Ricalcolo con valori d'esempio e confronto con valori di riferimento o con la coerenza interna |
| Non verificabile qui | Norma o articolo non consultati (ISO 7243, ISO 7726, Thorsson et al. 2007, polinomio UTCI) |
| Definizione di progetto | Soglia o aggregazione scelta dal progetto, non standard |

## Esiti

| Formula | Esito | Dettaglio |
|---|---|---|
| Heat Index NWS | Verificata su fonte | Coefficienti di Rothfusz, formula semplice di Steadman, condizioni e correzioni coincidono con la pagina NWS/WPC. Valori numerici (80/40%, 90/50%, 90/70%, 100/40% F): 79.6, 94.6, 105.9, 109.3 F, coerenti con la tabella NWS ricordata (non riletta) |
| SU, TR, FD, R20mm, CDD (giorni asciutti), Rx5day | Verificata su fonte | Soglie e versi delle disuguaglianze coincidono con le definizioni ETCCDI |
| PRCPTOT | Differenza dallo standard | Qui somma tutti i giorni; ETCCDI somma solo i giorni con RR >= 1 mm |
| TXx, TNx, TNn, Rx1day, Rx5day | Differenza dallo standard | ETCCDI li definisce mensili; qui sono annuali |
| Ondate di calore | Definizione di progetto | Tmax > 35 degC per >= 3 giorni; non e WSDI (>= 6 giorni sopra il 90 percentile del 1961-1990) |
| Humidex | Controllo numerico | 30 degC con Td 20 degC: 37.6 |
| Bulbo umido di Stull | Controllo numerico | T 20 degC, RH 50%: 13.70 degC (esempio dell'articolo ricordato, non riletto) |
| Temperatura apparente (BoM, ombra) | Controllo numerico | 30 degC, RH 50%, 2 m/s: 31.6 degC. Nessuna fonte consultata |
| Magnus (RH da T e Td) | Non verificabile qui | Coefficienti 17.62/243.12 standard, nessuna fonte consultata |
| Declinazione e equazione del tempo (Spencer) | Controllo numerico | 21 giugno: 23.45 gradi contro 23.44 |
| Erbs (frazione diffusa) | Controllo numerico | Continua nei punti di raccordo (kt 0.22 e 0.80) |
| Tmr (persona in piedi) | Controllo numerico | Mezzogiorno estivo 55.5 degC (Ta 32); notte serena 10.7 degC (Ta 20) |
| Globo (ISO 7726, convezione forzata) | Controllo numerico | Equazione invertita con Tmr ritrovata entro 0.1 degC; norma non consultata |
| WBGT esterno 0.7 Tnwb + 0.2 Tg + 0.1 Ta | Non verificabile qui | ISO 7243 non consultata; Tnwb sostituito da Tw psicrometrico |
| UTCI | Non verificabile qui | Calcolato da `pythermalcomfort`, non reimplementato |
| Indice di rischio (H x E x V, media geometrica, pavimento 0.02) | Definizione di progetto | Aggregazione scelta dal progetto |

## Differenze dagli standard da tenere presenti

1. `CDD` e *Cooling Degree Days* (base 24 degC); il CDD ETCCDI e `cdd_dry`.
2. `prcptot` non coincide con PRCPTOT ETCCDI.
3. Gli estremi annuali di temperatura e precipitazione sono annuali, non mensili.
4. Le ondate di calore usano una soglia assoluta, non percentili.

## Limiti piu rilevanti

- **Estremi giornalieri da valori orari istantanei:** sottostimano Tmax e sovrastimano Tmin, quindi i conteggi sopra soglia (SU, hot_days, TR) sono biasati in un verso non quantificato.
- **Giorno UTC:** non il giorno locale.
- **Vento a 10 m nel globo (WBGT al sole):** ISO 7726 usa il vento all'altezza del globo. Con Ta 32 degC e Tmr 55.6 degC, Tg vale 42.6, 38.1 e 35.9 degC per 0.5, 2, 5 m/s; l'effetto su WBGT (0.2 Tg) arriva a circa 1.3 K.
- **Tmr:** nessun ostacolo, ombra uniforme (`svf_shade` 0.5: diretta nulla, diffusa e `ld` ridotte con svf, `ld` mescolata con 0.95 sigma Ta^4) con `refl` e `lu` non ridotti all'ombra, radiazione di cella interpolata da 0.35-0.44 gradi, convenzione temporale non verificata.
- **UTCI:** `limit_inputs=False`, quindi le ore fuori dominio non sono segnalate.
- **Rischio:** pesi, range e normalizzazioni segnaposto; E e V costanti nel tempo; indice di screening, non probabilita.
- **Generali:** un modello e uno scenario, finestre di 20 anni senza significativita, nessuna correzione del bias, nessun dato Earth Data Hub reale.

## Non fatto in questa verifica

- Lettura delle norme ISO 7243 e ISO 7726 e dell'articolo di Thorsson et al. (2007).
- Confronto con dati osservati (stazioni) o con ERA5.
- Test numerico del polinomio UTCI.
