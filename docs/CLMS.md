# Impermeabilizzazione Copernicus HRL (API CLMS)

Modulo `edh_clms.py`, test `test_clms.py` (risposte HTTP simulate). Sezione Avanzate «5» del notebook.

## Flusso

1. Credenziale: Secret Colab `CLMS_SERVICE_KEY` con il contenuto intero del JSON della service key di EU Login. Non viene mai stampata; gli errori sono ripuliti da chiave, identificativi e token.
2. Token: JWT RS256 firmato con la chiave privata, scambiato con `@@oauth2-token` (token riusato e rinnovato su 401 o a scadenza).
3. Ricerca: `@search` per titolo «Imperviousness Density 2024» (esclusi change, classified, built-up; ambiguità = errore; override con `CLMS_DATASET_UID`).
4. Richiesta: `POST @datarequest_post` con BoundingBox dell'area, formato GeoTIFF, risoluzione `CLMS_RISOLUZIONE` (10m o 100m).
5. Attesa: polling di `@datarequest_search` con timeout `CLMS_TIMEOUT_MIN` (predefinito 30 minuti); allo scadere il TaskID resta nell'indice e la volta successiva si riprende senza nuova richiesta.
6. Download e cache: file in `DATI_DIR/clms/`, indice `clms_indice.json` con chiave (anno, risoluzione, bbox, uid); un file già scaricato non viene mai riscaricato.
7. Controllo del raster (copertura dell'area, valori 0-100 più 254/255) e media zonale 0-100 (254/255 esclusi).

## Ripiego e dichiarazione

Se manca il Secret, il servizio non risponde, scade il tempo o il raster non copre l'area, il flusso non si interrompe: usa il proxy ISPRA/SNPA 2024 (consumo di suolo). Il report dichiara lo stato (`copernicus` o `ispra`, con motivo) nella tabella di provenienza e nei limiti. I due valori non sono confrontabili.

## Da verificare con il servizio reale

- Ordine del BoundingBox: il testo della documentazione indica [N, E, S, W], l'esempio numerico è [W, N, E, S]; il codice usa l'ordine dell'esempio (parametro `ORDINE_BBOX`) e rifiuta un raster che non copre l'area.
- Titolo e UID del dataset 2024 (il portale rispondeva 503 durante lo sviluppo).
- Limiti di area e numero di richieste del servizio.

Fonti: [autenticazione](https://eea.github.io/clms-api-docs/authentication.html), [download](https://eea.github.io/clms-api-docs/download.html), [guida M2M](https://land.copernicus.eu/en/how-to-guides/how-to-download-spatial-data/how-to-download-m2m).
