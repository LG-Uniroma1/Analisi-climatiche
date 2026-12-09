# SAL 09/12/2026 - rapporto di validazione ERA5 nel report

Ramo `sviluppo`. Provato solo con due rapporti sintetici (`edh_validazione.valida`, 12 anni): nessun rapporto reale, nessun dato EDH.

## Che cosa e stato fatto

- `build_report(..., validazione=None)` (in `edh_report_layout` e `edh_report`): `None` cerca il rapporto `edh_validazione/1` nelle cartelle di output (come prima), un dict o un percorso (file JSON o cartella) lo legge dal percorso indicato. Parametro avanzato del notebook: `VALIDAZIONE_PERCORSO` (vuoto = cartelle di output). Se il percorso e indicato ma non valido non si usa nessun altro rapporto e lo si dichiara.
- «Limiti dell'approccio», sezione «Bias del modello»: area e anni validati, bias medio di Tmax/Tmin/Tmedia, rapporto tra deviazione standard interannuale del modello e di ERA5 (solo se valutabile), correlazione della stagionalita mensile della precipitazione, numero di avvisi nelle schede, stato della QDM (attiva o non attiva).
- Schede degli indici a soglia assoluta (`summer_days`, `hot_days`, `very_hot_days`, `tropical_nights`, `frost_days`, `ID`, `wet_days`): avviso quando lo scarto relativo dei giorni sopra soglia tra modello ed ERA5 supera il 25 % in valore assoluto (soglia dichiarata, scelta di progetto). Non c'e avviso se in ERA5 i giorni sono meno di 1 all'anno (percentuale instabile). Con QDM attiva l'avviso dice che lo scarto e quello del modello prima della correzione.
- Sotto-indice precipitazioni: avviso se la correlazione della stagionalita e sotto 0,5 (soglia dichiarata, scelta di progetto).
- Senza rapporto: dichiarazione esplicita e nessun giudizio; resta il riferimento su Roma gia presente, marcato come comunicato dal proprietario.

## Limiti

- Le soglie del rapporto (ad esempio Tmax >= 30) corrispondono per variabili continue a quelle degli indici (Tmax > 30); l'avviso lo dichiara. Gli indici orari (UTCI, WBGT, Heat Index) non sono nel rapporto giornaliero e non hanno avviso.
- `out["qdm"]` non e valorizzato dalla pipeline attuale: la QDM risulta attiva solo se chi chiama il report lo imposta; il report non puo verificare da solo se i valori mostrati sono corretti.
- Nel notebook la cella 13 (validazione) viene dopo la cella del report: alla prima esecuzione il report non trova ancora il rapporto; va rigenerato dopo la cella 13 oppure va indicato `VALIDAZIONE_PERCORSO`.
- Il rapporto sintetico non e un rapporto reale: le soglie del 25 % e di 0,5 non sono calibrate.
