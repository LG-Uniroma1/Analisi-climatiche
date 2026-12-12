<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 12/12/2026: sezioni ISTAT fittizie escluse da popolazione e densità

Ramo `sviluppo`, partenza da `83292c6`. Decisione del proprietario dopo il run reale di P01 (Roma).

## Problema
La sezione ISTAT `SEZ21` = 8888801 (`COD_TIPO_S` 100, senza tetto e senza fissa dimora) cade vicino al Campidoglio: 6 825 residenti, 5 807 famiglie, 0 abitazioni, 0 edifici, 900 m², cioè 7,6 milioni di ab/km² e circa il 4 % della popolazione di P01 (168 570).

## Cosa è cambiato
- `edh_istat.py`: parametro `sezioni_fittizie` (`escludi` predefinito, `mantieni` = comportamento precedente). Fittizia = `SEZ21` con prefisso `88888` (7 cifre) o `999999`, oppure `COD_TIPO_S` == 100. Il prefisso è a 5 cifre perché la sezione osservata, 8888801, non comincia per 888888 (la nota ISTAT cita 8888881-8888889).
- Riepilogo per zona e totale (sezioni, residenti, famiglie, quota dell'area), nel notebook (sezione 5), nel report (tabella di provenienza, limiti e sezione «Dati di esposizione e vulnerabilità») e nel manifest (`sezioni_istat`).
- Controllo generale senza esclusioni: avviso per sezioni con più di 100 000 ab/km² o con residenti ma `EDI21` = 0 o `ABI21` = 0 (colonne assunte come indicato dal proprietario; se mancano il controllo è saltato e dichiarato).
- Notebook: `SEZIONI_FITTIZIE` nelle Avanzate della sezione 5; test in `test_istat.py`; `docs/FORMULE.md` sezione 8.1; `docs/MANUALE_NOTEBOOK.md`; generatore del manuale (capitolo 4.2).

## Provato e non provato
Provati con dati sintetici i test mirati (istat, config, notebook, margini, metadata, report, open data, mappe, autodata, pipeline). Non provati: dati ISTAT reali, Colab, nomi delle colonne `EDI21`, `ABI21`, `COD_TIPO_S` e formato di `SEZ21` nello shapefile reale (formato visto solo nel run P01).

## Fonti
[Nota informativa sezioni di censimento 2021](https://www.istat.it/wp-content/uploads/2023/06/Nota-Informativa-sezioni-censimento-2021.pdf), [Basi territoriali 2021](https://www.istat.it/wp-content/uploads/2024/07/Nota-informativa-Basi-territoriali-2021.pdf), [metadati COD_TIPO_S](https://www.istat.it/storage/sezioni-censimento/Pdf/M99-META21.pdf), [Nota metodologica 2023](https://www.istat.it/wp-content/uploads/2025/12/Nota-Metodologica-sezioni-censimento-2023_6marzo2026.pdf).
