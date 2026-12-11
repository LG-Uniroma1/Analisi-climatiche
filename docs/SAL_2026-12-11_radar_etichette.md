# SAL 11/12/2026: etichette del radar delle criticità per l'adattamento

Ramo `sviluppo`. Correzione del radar a 12 assi di `edh_adattamento.figure_radar` (report e figura del manuale `docs/manuale_figure/radar_adattamento.png`): etichette che si toccavano («Accessibilità e mobilità (n.d.)» con «Caldo diurno», «Caldo diurno» con «Caldo notturno»), titolo del pannello d'area a capo, grigio n.d. troppo chiaro.

- Asse iniziale ruotato di mezzo passo (15°): nessuna etichetta è centrata in alto o in basso e le due etichette in alto stanno ai lati opposti della verticale.
- Allineamento orizzontale secondo l'angolo (`ha` = left a destra, right a sinistra, center sulla verticale); allineamento verticale in alto/in basso solo per gli assi vicini alla verticale; distanza radiale fissa di 9 punti dal bordo (`DISTANZA_ETICHETTE_PT`).
- Etichette brevi su due righe bilanciate (campo `etichetta` in `ASSI`; il campo `breve` resta per tabelle e metadati); «n.d.» su una riga propria, in grigio scuro `#4D4D4D` (contrasto circa 8,5:1 su bianco).
- Titolo del pannello d'area: «Area di studio» con sottotitolo piccolo «media pesata per area» (i titoli in `pannelli()` e nei metadati non cambiano). Altezza per riga di pannelli 8,0 cm.
- Controllo automatico `controlla_etichette`: problemi di `edh_figure.controlla_testi` più coppie di testi più vicine di 2 punti; il numero va nei metadati della figura (`problemi_etichette`).
- Test: `test_adattamento.py::test_radar_etichette_senza_collisioni` (1, 3 e 7 zone, 60 e 150 dpi): nessuna collisione, allineamento secondo l'angolo, titolo su una riga, contrasto n.d. ≥ 4,5:1.
- `docs/manuale_figure/radar_adattamento.png` rigenerata dal report sintetico (area di studio e tre zone, 145 dpi). `MANUALE_SOFTWARE.docx` non rigenerato qui.

Stato: provato in sandbox (test mirati `test_adattamento.py`, `test_report_layout.py`, `test_report_riepilogo.py`: 40 passati; report sintetico rigenerato e pagine dei radar ispezionate). Non provato in Colab.
