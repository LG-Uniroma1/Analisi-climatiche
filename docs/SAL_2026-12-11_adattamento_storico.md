<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: EUPL-1.2 -->
# SAL 2026-12-11 — Tabella «Criticità e famiglie d'intervento»: storico delle componenti costanti

Correzione richiesta dopo il SAL `SAL_2026-12-11_adattamento.md`.

- Per le componenti costanti tra i periodi (esposizione e vulnerabilità: isola di calore da satellite, suolo impermeabile, carenza di verde, popolazione anziana, funzioni sensibili, accessibilità) la colonna **Storico** mostra il valore (uguale al futuro) invece di «=»; la colonna **Variazione** resta «costante».
- Nelle tabelle di `edh_adattamento` i valori numerici (e «n.d.») sono allineati a destra con la stessa regola di `edh_report._table` (`_NUMERICO`); i testi restano a sinistra.
- Test: `test_adattamento.py` verifica Storico = Futuro per le componenti costanti e l'allineamento delle colonne Storico/Futuro/Variazione.

Stato: provato in sandbox (test mirati `test_adattamento.py`, `test_report_layout.py`: 24 passati; report sintetico rigenerato e pagina ispezionata). Non provato in Colab.
