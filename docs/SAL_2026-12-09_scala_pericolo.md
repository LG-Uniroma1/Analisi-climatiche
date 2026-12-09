# SAL 09/12/2026 - scala del pericolo oltre la saturazione

## Fatto

- Nuovo modulo `edh_scala_pericolo.py`: punteggio di un indicatore di pericolo = max(0, (x - lo)/(hi - lo)) senza massimo a 1, con tetto tecnico `PERICOLO_CAP = 3,0` (scelta di progetto, parametro avanzato); `PERICOLO_OLTRE_SATURAZIONE = True` (predefinito); con `False` il punteggio e troncato a 1 come prima.
- Modello multi (sotto-indici di pericolo, R dei sotto-indici) e modello legacy (`_hazard_score`, `compute_risk_abs`, `edh_risk_calibration`): usano la stessa funzione. E, V, mobilita, informativi (energia, popolazione, servizi, suolo) e le matrici dei metodi di pesatura (entropia, CRITIC, Monte Carlo) restano in [0, 1].
- Classi nuove per H, sotto-indici e R: fino a 1 le cinque esistenti; (1; 1,25] alto (oltre il range), (1,25; 1,5] severo, (1,5; 2] estremo, > 2 critico. Barre colore e mappe statiche con scala fino al massimo osservato (arrotondato a 0,25, al piu 2,5) e linea a 1.
- Coerenza R = f(H, E, V): E, V in [0, 1], H fino a 3: geometrico R <= 3^(1/3) = 1,44; prodotto R <= 3; somma R <= 1,67. Formule in `docs/FORMULE.md` e nel report.
- Modulatore LST: H' limitato a PERICOLO_CAP invece di 1.
- Report: formule e assunzioni aggiornate; avviso automatico per indicatore (quota di zone o celle con valore oltre il range, punteggio massimo, tetto) con suggerimento della calibrazione, che resta opzionale.
- Notebook: due parametri avanzati nella cella di configurazione (`PERICOLO_OLTRE_SATURAZIONE`, `PERICOLO_CAP`), `test_scala_pericolo.py` in `TEST_FILES`.

## Provato e non provato

- Provato in sandbox: test sintetici (`test_scala_pericolo.py`, test del modello multi e legacy aggiornati), suite completa.
- Non provato: Colab, dati EDH reali.
- La mappa per cella 7b mostra i valori degli indicatori e non i punteggi: non cambia.

## Scelte aperte

- Tetto 3,0 e soglie delle classi oltre 1 sono scelte di progetto (soglie decise dall'utente, tetto proposto).
- Con valori oltre il range i risultati cambiano rispetto alle versioni precedenti (a parita di dati H e R possono superare 1); per riprodurre i vecchi risultati: `PERICOLO_OLTRE_SATURAZIONE = False`.
