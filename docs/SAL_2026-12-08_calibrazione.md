# SAL del 08/12/2026, calibrazione dei range dei sotto-indici (ramo `sviluppo`)

Punto di partenza: `7a5dad0` (main = sviluppo). Nessun push su `main`, nessun force push. Il legacy (`edh_calibrate_range`, cella 6b-2) non cambia. Dettagli e tabella delle decisioni: `docs/CALIBRAZIONE_SOTTOINDICI.md`.

## Commit

| Commit | Contenuto |
|---|---|
| `8f694be` | `edh_calibra_sottoindici.py` (decisioni, quantili su celle terrestri, ripiego, quota, saturazione), `run_risk_multi(calibrazione, applica_calibrati)`, dichiarazione in `pesi_rischio.json`, manifest, tabella dei pesi, CSV e report; `test_calibra_sottoindici.py` (28 test) |
| `7f0cf59` | Notebook (53 celle): `CAL_SOTTOINDICI`, `CAL_PARZIALI`, `CAL_QUOTA_MAX_M`, cella 6c2, 6d con rischio dei range alternativi, test in `TEST_FILES` |
| `c8915b3` | `docs/CALIBRAZIONE_SOTTOINDICI.md` |

## Esito
Calibrabili: ore UTCI 32 e 38, WBGT 28 e 31, indice di calore 32, notti tropicali, giorni di ondata, giorni di pioggia intensa, rx1day, rx5day, giorni asciutti consecutivi. Parziali: EHF, Lancet, Tmr sopra 60, vento massimo. Non calibrabili: TN90p, R95pTOT, aridità UNEP, bilancio idrico, precipitazione totale, massimi annui di indice di calore e WBGT, energia. Suite completa: 748 passati, 3 saltati, 0 falliti (834 s).

## Scelte da confermare
Limite basso a zero per i conteggi (invece di q05); limite alto del vento non sotto 17,2 m/s; soglia di quota 500 m; ampiezza minima 10% del segnaposto; parziali inclusi per impostazione predefinita nel notebook.

## Non provato
Colab, dati EDH reali, distribuzioni reali (zero-inflate, quota), validità scientifica dei range come soglie. Difetto del legacy, non corretto: `climate_samples` non applica la maschera terra.
