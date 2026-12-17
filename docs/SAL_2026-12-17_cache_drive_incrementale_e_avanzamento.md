<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 17/12/2026: copia incrementale della cache su Drive, celle 6-1 e 13-1, avanzamento

Ramo `sviluppo`, base `6e36f6d` (= `main`).

## Il difetto

Caso reale: con `CACHE_SU_DRIVE = True` la copia su Drive avveniva solo a fine estrazione. Il runtime di Colab e stato ricreato durante le 6 ore e la cache e passata da circa 980 MB a 135 MB: il lavoro era perso.

## Cosa cambia

1. **Copia incrementale** (`edh_cache_drive.py`, ganci in `edh_cache.py`): ogni file `.nc` scritto (anno, statico, punto) e messo in coda e copiato da thread di sfondo, senza rallentare il download. Garanzie: nome temporaneo, `os.replace` con ripiego su `shutil.move`, verifica della dimensione, mai due copie dello stesso file, errori solo avviso (dopo 8 errori di fila la copia si sospende, la pipeline continua). Scansione periodica (60 s) dei file non ancora in coda; attesa della coda a fine estrazione e nella cella 12.
2. **Ripristino prima del piano**: cella 2, dopo il montaggio, stampa «[drive] ripristinati N file da Drive»; `edh_cache.piano` lo richiama se non e avvenuto. Un montaggio fallito e un avviso e non si riprova.
3. **Cosa si copia**: tutti i `.nc` della cache EDH (griglia fine, radiazione standard `std/`, ERA5, `era5rad/`, punti), `quota_serie/**/*.json` e, con `CACHE_DRIVE_DATI = True` (nuovo, Avanzate 2), `DATI_DIR` (cache Sentinel con PU, CAMS, OSM, ISTAT) con limiti 500 MB per file e 3000 MB in tutto. **Non si copia**: `indice_cache.json` (da ricostruire), `_viste`, `_quarantena`, temporanei e nascosti, `OUTDIR`.
4. **Celle 6-1 e 13-1** (`edh_scarico.py`): solo download, stesso piano e stesse variabili della 6 e della 13 (riuso di `edh_cache.piano` e `_scarica_blocchi`; `extract(..., solo_scarico=True)` e `extract_standard(..., solo_scarico=True)` si fermano dopo i download), riavviabili, RAM minima, copia su Drive dopo ogni anno. Nessun parametro nuovo (la cella separata sostituisce `SOLO_SCARICO`).
5. **Avanzamento** (`edh_avanzamento.py`): per i download, anni su totali per blocco, MB, velocita media, tempo residuo dalla media degli anni completati, percentuale e totale; anche con download in parallelo. In Colab riga che si aggiorna, altrove righe a intervalli di almeno 30 s. Per le fasi, callback `progresso` dell'`ExecutionRecorder` (`edh_performance.py`, contatori `pianifica/avanza/conta`): lettura per anno N/M, indicatori, correzione di quota, albedo, radiazione, rischio, esportazione, con percentuale e tempo, nelle celle 6, 6d e 13.
6. Notebook: 82 -> 84 celle (id unici, nessun output).

## Cosa e provato

- Test con dati sintetici e `google.colab` simulato: `test_cache_drive.py`, `test_cache_drive_incrementale.py` (copia durante l'estrazione, interruzione a meta con file parziali, ripresa, ripristino prima del piano, radiazione standard, `DATI_DIR` con limiti, cella 2 reale con runtime nuovo e montaggio fallito), `test_avanzamento.py` (formati dei messaggi, stampa interattiva e non interattiva, recorder, piano 6-1/13-1 uguale a quello della sezione 6, zero download dopo la 6-1, interruzione e ripresa, parallelo, risultati identici con e senza avanzamento).
- Suite completa con `--timeout 600`: vedi il riepilogo nel messaggio di consegna.

## Cosa NON e provato

- Colab reale, Drive reale (velocita, quote, atomicita di `os.replace` su FUSE), Earth Data Hub reale.
- La resa grafica della riga che si aggiorna (`\r`) nella cella Colab.
- Precisione del tempo residuo: e la media degli anni completati, non una previsione.
- I MB sono la dimensione non compressa dei dati letti, non i byte di rete ne del file su disco.
- Nessun thread di battito: la riga si aggiorna al completamento di un anno, non a tempo.
