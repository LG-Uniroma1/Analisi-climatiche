# SAL 11/12/2026: report e notebook orientati all'adattamento climatico

Ramo `sviluppo`. Richiesta approvata dal proprietario: report e notebook raccolgono gli «elementi per l'adattamento ai cambiamenti climatici». Il metodo non cambia: il rischio (pericolo × esposizione × vulnerabilità, schema IPCC) resta lo strumento di calcolo.

## Fatto
- **Titolo predefinito.** «Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto». Vale per `REPORT_TITLE` nel notebook, `build_report` di `edh_report` ed `edh_report_layout`, copertina, README e manuale del notebook.
- **Manifest.** Il titolo va nel manifest alla chiave `report` (`edh_adattamento.aggiorna_manifest`, dopo il salvataggio del report). Le altre chiavi non cambiano e `pesi_rischio.json` e i nomi dei file restano invariati.
- **Cornice.**
  - Il capitolo «Rischio per zona: analisi finale» diventa «Criticità per l'adattamento», con un sottotitolo che spiega il calcolo con pericolo, esposizione e vulnerabilità.
  - Le celle 6d e 7 del notebook hanno titoli corrispondenti. Nomi di variabili e parametri invariati. Le celle Avanzate, generate da `edh_config`, non sono toccate.
  - La premessa normativa e la sintesi esecutiva sono riscritte nell'ottica dell'adattamento. Citano il PNACC (decreto n. 434 del 21/12/2023) e l'Appendice A del regolamento delegato (UE) 2021/2139 con i suoi tre passi: screening dei pericoli, valutazione del rischio e della vulnerabilità, valutazione delle soluzioni.
  - La sintesi esecutiva elenca gli assi d'area con valore futuro più alto e con aumento maggiore, e le famiglie d'intervento corrispondenti. Le frasi seguono regole fisse.
- **Bibliografia.**
  - `n_pnacc` e `n_tass_del` erano già presenti.
  - Aggiunti `n_pnacc_az` (PNACC, Allegato IV «Database delle azioni», file xlsx del MASE) e `n_tass_app` (PDF dell'Appendice A, EU Taxonomy Compass). Entrambi sono citati nella premessa.
- **Nuovo modulo `edh_adattamento.py`.** Si inserisce dopo la valutazione riassuntiva, in una sezione non numerata.
  - Radar con 12 assi, storico e futuro sovrapposti, letti dalle colonne già calcolate:
    - pericoli: `SI_caldo_diurno`, `SI_caldo_notturno`, `SI_precipitazioni`, `SI_siccita`, `SI_vento`, `SI_energia_raffrescamento`;
    - componenti: `Z_impermeabilizzazione_pct`, `Z_verde_pct`, `Z_anziani_pct`, `Z_funzioni_sensibili`;
    - accessibilità e mobilità: `SI_mobilita`;
    - isola di calore: `sat_suhi_giorno_k` / `sat_suhi_notte_k`, su scala fissa dichiarata: 0 K vale 0, 3 K o più vale 1, valori negativi 0; si usa il maggiore tra diurno e notturno.
  - Gli assi senza dato sono «n.d.»: nessun punto, mai zero.
  - C'è un radar d'area, media pesata per area; la SUHI d'area è n.d. perché per costruzione è un'anomalia rispetto alla media d'area. In più un radar per zona, fino a 6 zone ordinate per R futuro, con 2 × 2 pannelli per figura.
  - Il vecchio radar dei sotto-indici resta in `edh_report_riepilogo` (parametro `radar=True` predefinito), ma i builder lo spengono.
  - Tabella «Criticità e famiglie d'intervento»: valori d'area storico e futuro, variazione, evidenza (i 3 assi con valore futuro più alto e i 3 con aumento maggiore), famiglie d'intervento e codici delle azioni del PNACC. È dichiarata orientativa, di screening e non progettuale.
  - Tabella «Pericoli dell'elenco UE: coperti / parzialmente / non coperti»: i 28 pericoli della sezione II dell'Appendice A, con nome originale e indicatori del progetto. Risultato: 2 coperti, 11 parzialmente coperti, 15 non coperti.
- **Test.** `test_adattamento.py`, con 12 test, è in TEST_FILES (cella c27a88c15). Copre il titolo predefinito, gli assi n.d., la scala SUHI, la media d'area, il radar senza testi sovrapposti, la tabella degli interventi, la tabella dei pericoli, la sezione nel documento, i riferimenti, il manifest e la sintesi. I test che cercavano «Rischio per zona» ora cercano «Criticità per l'adattamento».

## Fonti verificate (lette l'11/12/2026)
- PNACC: https://climadat.isprambiente.it/pnacc/. Approvato con decreto n. 434 del 21/12/2023.
- PNACC, Allegato IV «Database delle azioni»: https://www.mase.gov.it/portale/documents/d/guest/pnacc_iv_allegato_database-azioni-xlsx.
  - Contenuto: 361 azioni, foglio LISTA_MISURE, colonna «ID 13/07».
  - Codici usati, con titolo, settore e tipo verificati sul file: IU002, IU007, IU008, IU009, IU010, IU014, IU015, TU003, TU008, SA002, SA004, SA005, SA007, SA008, EN001, RI010, RI017, RI018, TR003, TR009, TT009.
  - Nessuna azione specifica per i materiali ad alta riflettanza o per la protezione dal vento in ambito urbano: la tabella lo dichiara e rimanda solo ad azioni generali.
- Appendice A: https://ec.europa.eu/sustainable-finance-taxonomy/assets/documents/TCE%20Appendix%20A.pdf. Sezione I: i tre passi. Sezione II: tabella dei pericoli cronici e acuti; secondo la nota 190 l'elenco non è esaustivo.

## Provato (sandbox, dati sintetici)
- Test mirati, nessuna suite completa per indicazione del proprietario.
- Report compatto sintetico, 6 zone e SUHI sintetica, convertito in PDF con LibreOffice: ispezionate copertina, valutazione riassuntiva, quadro dell'adattamento con i radar, tabella degli interventi, tabella dei pericoli UE e sintesi esecutiva.

## Non provato
Colab, dati EDH reali, dati Sentinel reali per la SUHI. La scala fissa 0-3 K e l'associazione tra assi, famiglie e codici PNACC sono scelte di progetto, senza una fonte che le prescriva. Il `MANUALE_SOFTWARE.docx` non è stato rigenerato.
