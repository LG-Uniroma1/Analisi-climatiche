# Struttura del manuale del software (`docs/MANUALE_SOFTWARE.docx`)

Bozza dell'11/12/2026. Il manuale si rigenera con `python3 tools/genera_manuale.py` (Markdown interno, conversione con pandoc in Word con equazioni native, poi impaginazione con python-docx). Tabelle dei parametri, pesi, range, formule del report e bibliografia sono lette dal codice (`edh_config`, `edh_rischio_sottoindici`, `edh_risk_norm`, `edh_report_methods`, `edh_bibliografia`), così il manuale non diverge dai valori in uso.

## Destinatari

- Tecnici e progettisti (urbanisti, ingegneri, architetti, uffici ambiente) che usano il notebook in Colab senza programmare: capitoli 1, 2, 5, 8 e appendici C e D.
- Revisori scientifici che devono capire e contestare il metodo: capitoli 4, 6, 7, 9, 10, 11 e appendice B.
- Chi mantiene il codice: capitolo 3 e appendice C (test).

## Scopo

Un solo documento che spieghi cosa fa lo strumento, come si avvia, quali parametri si possono cambiare e con quale effetto, come si calcola ogni numero (formule con simboli, unità e fonte), che cosa esce, e quanto ci si può fidare (ipotesi, semplificazioni, limiti, stato delle prove). Non sostituisce le schede in `indicatori/` né i documenti tecnici in `docs/`, a cui rimanda.

## Indice ragionato

| Capitolo | Contenuto | Utilità |
|---|---|---|
| Premessa e licenza | titolare, licenze (EUPL-1.2, CC BY 4.0), dati di terze parti, stato delle prove, come leggere il manuale | chiarisce subito cosa è provato e cosa no |
| 1 Introduzione | cos'è, a cosa serve e a cosa non serve, concetti chiave (pericolo, esposizione, vulnerabilità, rischio), flusso in una pagina | far capire in 10 minuti se lo strumento risponde alla domanda dell'utente |
| 2 Avvio rapido in Colab | Secrets (EDH_TOKEN, GH_TOKEN, CDSE_CLIENT_ID/SECRET, CLMS_SERVICE_KEY, ADS_API_KEY), configurazione minima, Esegui tutto, tempi, cosa controllare | primo calcolo senza leggere il resto |
| 3 Architettura software | moduli e responsabilità, schema del flusso dati, sezioni del notebook, cache, gestione della RAM, tracciabilità (manifest, performance), test | manutenzione, diagnosi, revisione del codice |
| 4 Dati di ingresso e fonti | clima (Climate DT, ERA5), ISTAT, funzioni sensibili, mobilità, Copernicus CLMS e ISPRA, Sentinel e Landsat, TINITALY e Copernicus DEM, CAMS, erba e acqua, edifici GBA; risoluzione, ripieghi e licenze | sapere da dove viene ogni numero e cosa si può pubblicare |
| 5 Configurazione | cella di configurazione e celle Avanzate: tabella completa (nome, significato, valori ammessi, predefinito, effetto) generata da `edh_config` | cambiare parametri con consapevolezza |
| 6 Indicatori climatici e formule | variabili di base, soglie, gradi-giorno (anche Eurostat), Heat Index, Humidex, bulbo umido, temperatura apparente, WBGT, UTCI, Tmr, globo, geometria solare, Erbs e CAMS kd(kt), sole/ombra, ETCCDI, EHF, Lancet, ET0 e aridità UNEP, Winkler e Huglin, correzione di quota, QDM, NDVI, emissività e LST, ombre, aggregazioni | formule con simboli, unità e fonte per la revisione |
| 7 Modello di rischio | struttura a sotto-indici, normalizzazioni, H, E, V, mobilità, combinazione, scala oltre la saturazione e classi, pesi e range predefiniti (dal codice), metodi dei pesi, sensibilità, calibrazione, esempio numerico | capire e discutere il risultato principale |
| 8 Output | celle e uscite, mappe 7, 7b, 7c, 9, Excel, report Word e sue sezioni, ZIP, file JSON e CSV, performance.json | trovare e leggere i risultati |
| 9 Ipotesi e semplificazioni | elenco per tema | evitare interpretazioni sbagliate |
| 10 Limiti e validazione | cosa è provato in sandbox, in Colab, non provato; validazione ERA5; punti aperti | dichiarare l'affidabilità |
| 11 Riferimenti | normativa europea e nazionale e letteratura dal registro `edh_bibliografia` (con DOI o URL) | tracciabilità delle fonti |
| Appendici | A glossario; B catalogo completo delle formule del report; C elenco dei test; D risoluzione dei problemi; E licenze dei dati | consultazione rapida |

## Indice realizzato (11/12/2026)

Il manuale generato segue l'indice ragionato: Premessa e licenza; 1 Introduzione allo strumento; 2 Avvio rapido in Colab; 3 Architettura del software; 4 Dati di ingresso e fonti; 5 Configurazione; 6 Indicatori climatici e formule; 7 Modello di rischio; 8 Output; 9 Ipotesi e semplificazioni; 10 Limiti e validazione; 11 Riferimenti normativi e scientifici; appendici A Glossario, B Catalogo delle formule del report, C Test del software, D Risoluzione dei problemi, E Licenze dei dati. Si rigenera con `python3 tools/genera_manuale.py` (Python ≥ 3.12 e pandoc; con `--pdf` e `--png` anche il rendering con LibreOffice per il controllo visivo). Le figure riprese da esempi sono in `docs/manuale_figure/` e sono ottenute con dati sintetici.
