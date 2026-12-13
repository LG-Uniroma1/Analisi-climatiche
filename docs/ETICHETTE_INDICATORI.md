# Nomi leggibili degli indicatori e classi per cella

Decisione del proprietario (9/12): nessun identificativo tecnico (`heatwave_events`, `rh_mean`, `h_utci_*`, ...) nelle parti visibili all'utente.

## Regole

- Ogni indicatore ha un nome italiano con unità e, per le soglie, il valore soglia: per esempio «Ore con UTCI all'ombra ≥ 32 °C», «Ore con temperatura dell'aria ≥ 30 °C», «Ore con WBGT all'ombra ≥ 28 °C». Il formato delle soglie usa il segno «≥» (prima «da … in su»).
- Funzioni in `edh_labels.py`: `indicator_label(chiave)` (nome), `indicator_label_unit(chiave, unita)` (nome con unità tra parentesi quadre), `indicator_tech(chiave)` (identificativo tecnico, solo per le note di metodo). Le colonne di zona (`zone_id`, `popolazione`, `densita_ab_km2`, ...) e le colonne `mob_*` della mobilità hanno nomi propri (`edh_mobilita.nome_colonna`, `unita_colonna`).
- L'identificativo tecnico compare solo come nota secondaria: nella sezione «Formule e metodi» del report (riga «Indicatori nel report: Nome (identificativo)»), nel foglio Excel `Codici_indicatori` (colonne nome, unità, identificativo tecnico) e nei file GeoPackage (nomi di campo).

## Dove si applica

Titoli, assi e legende delle figure (`edh_export`, `edh_climate.plot_annual`, `edh_gridmap`, `edh_mappe_esposizione`, `edh_plain`), selettore e legenda della 7b, schede e testi del report (`edh_report*`), fogli Excel (Stat, Delta, annuali, Zone, Rischio, orarie), `sintesi_indicatori.csv` e `statistiche_per_cella.csv`. `export_excel(..., nomi_leggibili=True)` è il predefinito; `False` restituisce i vecchi identificativi (compatibilità).

Test: `test_etichette_indicatori.py` fallisce se una variabile presente in `ind_h`/`indici_nuovi` (compresi i `h_*` e i UTCI) non ha etichetta italiana, se unità o soglie mancano, se l'Excel predefinito contiene identificativi e se le figure del report mostrano identificativi fuori dalle note di metodo.

## Non coperto

Intestazioni di colonna generiche in snake_case dei fogli Excel (`periodo`, `unita_spaziale`, `dev_std`, ...), nomi di campo del GeoPackage, colonne di rischio dei CSV `rischio_*.csv` e le formule nelle schede di metodo (dove l'identificativo è ammesso come nota secondaria).

## Classi per cella: regione Winkler e classe UNEP di aridità

La classe si calcola sempre sulla media di finestra della cella (GDD medio per Winkler; rapporto P/ET0 delle medie, cioè (cwb medio + ET0 medio)/ET0 medio, per l'aridità) e mai come media di classi. Limiti UNEP in `edh_indici_nuovi.UNEP_LIMITI = (0,05; 0,20; 0,50; 0,65)` (iperarido, arido, semiarido, subumido secco, umido); la classificazione UNEP è definita su medie di 30 anni, qui si usano finestre di 20 anni: indicativa.

- Report: scheda propria «Classe UNEP di aridità» (come la regione Winkler) con mappa a classi storico/futuro (`classi_unep.png`), legenda a classi e tabella delle frequenze (% dell'area, celle pesate con cos lat) e classe sulla media d'area.
- 7b: due variabili nel selettore, «Regione Winkler» (famiglia accumulo termico stagionale) e «Classe UNEP di aridità» (famiglia aridità e bilancio idrico). Storico e futuro mostrano la classe di ogni cella con la scala a classi; la differenza è il numero di classi di cambiamento. La statistica scelta (minimo, massimo, mediana, media) non si applica e lo dice la legenda, che riporta anche le frequenze di classe.
- CSV `indici_nuovi_classi.csv`: frequenze e classe sulla media per entrambe le classificazioni.

## Indici bioclimatici, aridità classica, stagioni e indici mensili (13/12/2026)

- Nomi in `edh_indici_clima.ETICHETTE` (con unità in `UNITA`; «mm/°C» per De Martonne e Lang, adimensionale per il quoziente di Emberger) e nomi brevi in `NOMI_BREVI`. Le variabili bioclimatiche tengono il codice WorldClim davanti al nome («BIO12: precipitazione annua»), perché è il nome con cui sono note; nelle etichette non compaiono altri codici BIO (il testo in chiaro di `edh_plain` li espanderebbe).
- Classi `demartonne_class`, `lang_class`, `emberger_class` e `regime_pluviometrico` in `edh_indici_clima.CLASSI_DERIVATE` (nome, classi, variabile di base) e in `edh_labels.CLASSI_DERIVATE`: calcolate sulla climatologia di finestra della cella o dell'area, mai come media di classi.
- Indici mensili: nome «<indice mensile>, <mese>» da `edh_indici_clima.nome_mensile` (per esempio «Precipitazione totale mensile, marzo»), usato da `edh_labels.var_label` per le chiavi `tm_mese_MM` e `pr_mese_MM` della 7b; nell'Excel il foglio `Indici_mensili` ha colonne mese, nome del mese, indicatore e unità.
