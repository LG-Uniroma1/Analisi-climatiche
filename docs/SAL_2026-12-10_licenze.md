# SAL 10/12/2026 - Licenze

Base 4cefacb (sviluppo = main). Decisione del titolare: codice EUPL-1.2, contenuti CC BY 4.0, titolare Luca Gugliermetti. Dettagli e dipendenze in `docs/LICENZE.md`.

1. Struttura REUSE 3.3: `LICENSES/` (EUPL-1.2, CC-BY-4.0, LicenseRef-IODL-2.0), `LICENSE` (nota + EUPL-1.2 integrale), `LICENSE-IT.txt` (versione italiana ufficiale; fuori da `LICENSES/` perché `reuse lint` rifiuta nomi non SPDX), `REUSE.toml`. `reuse lint` passa.
2. Intestazione SPDX in tutti i `.py` (anno 2026: tutti i commit sono del 2026), cella «Licenza e titolare» nei tre notebook, `README.md` con licenze, citazione e dati di terze parti, `CITATION.cff`.
3. Report Word: colophon, riga a piè di pagina e autore del file (`edh_licenza.py`, `test_licenza.py`).
4. `tools/verifica_licenze.py` classifica le licenze delle dipendenze secondo l'appendice dell'art. 5 EUPL: 165 pacchetti, nessuno incompatibile, nessuno da verificare, 2 con MPL-2.0 (in appendice).

Da decidere o riverificare: GlobalBuildingAtlas (CC BY-NC 4.0, solo uso non commerciale) e termini DestinE (nessuna ridistribuzione dei dati originali); licenza del file xlsx del Ministero della Salute (IODL 2.0 sul portale, CC BY 4.0 in una fonte secondaria); PUN CC BY 4.0 non riverificata sul portale.

Provato in sandbox: test sintetici, `reuse lint`, esecuzione dello strumento nell'ambiente di prova (non Colab). Non provato: Colab, valutazione legale.
