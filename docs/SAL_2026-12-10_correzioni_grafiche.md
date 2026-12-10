# SAL 10/12/2026: correzioni grafiche delle mappe

Ramo `sviluppo`. Codice in `edh_figure.py` (usato da tutte le mappe e dai grafici a barre per zona).

## Fatto
- Nomi di zona con trattino basso (Roma_Colosseo, Rocca_di_Papa) mostrati con spazi sulle mappe, nei grafici a barre e nelle tabelle dei valori per zona (`edh_figure.nome_zona`); gli identificatori nei dati non cambiano.
- Etichette delle zone: se due si sovrappongono, escono dalla mappa o coprono un altro testo, si spostano nel posto libero più vicino (sopra, sotto, a lato, a distanze crescenti) con una linea guida sottile e un punto sulla zona; si tolgono solo se non c'è posto. Le etichette sono testi dell'asse, quindi `controlla_testi` le verifica come ogni altro testo (sovrapposizioni tra nomi, con la scala e fuori dalla figura).
- Scala dei colori: numeri «belli» (passi 1, 2, 2,5, 5 per 10^k, `MaxNLocator`) e, quando gli estremi vengono dai dati, estremi tondi che includono il minimo e il massimo reali (`edh_figure.scala_tonda`; esempio: 36,9-707,9 diventa 0-800 con tick 0, 200, 400, 600, 800). Applicato alle mappe di indicatori per zona, alle mappe di campi del clima e alle mappe del tema esposizione quando la scala è presa dai dati; le scale fissate dal progetto (0-1, 0-100 %, scala del pericolo) non cambiano.
- Test: `test_figure.py` (scala tonda, barra, nome zona, etichette spostate, limiti della mappa invariati).
