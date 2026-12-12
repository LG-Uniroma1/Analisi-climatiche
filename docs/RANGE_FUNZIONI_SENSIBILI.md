<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Scala assoluta delle funzioni sensibili (11/12/2026)

## Decisione
Il punteggio delle funzioni sensibili (componente di E, peso 0,5) non è più un minimo-massimo tra le zone: è una scala assoluta

```
funzioni_sensibili_km2(zona) = ( 1,5 n_ospedali + 1,0 n_scuole + 1,5 n_strutture_anziani ) / area_zona_km2
z = clip( funzioni_sensibili_km2 / hi , 0 , 1 )          lo = 0,  hi = 16,5   (RANGE_FUNZIONI_SENSIBILI)
```

Vale sempre, anche con una sola zona; il punteggio di una zona non dipende dalle altre. `NORM_RELATIVA_DEGENERE` non ha più effetto sul modello predefinito e non è più nel notebook (la normalizzazione `relative` resta in `edh_risk_norm` solo per specifiche esplicite).

## Perché per km² e non per 1000 abitanti
- È coerente con la densità di popolazione (ab/km²), l'altra componente di E: una zona con più strutture sullo stesso suolo ha più funzioni esposte al caldo.
- Non richiede la popolazione (che può mancare o essere stimata) e usa solo la geometria della zona (area in UTM).
- Limite noto: la densità dipende dalla scala spaziale. Il limite alto è stato calcolato su celle di 1 km²; con zone di pochi ettari un solo punto basta a saturare (il report e il notebook avvisano sotto 0,1 km², senza cambiare il valore); con zone grandi (quartieri, municipi) i valori sono medie più basse. Per zone molto più grandi o più piccole di qualche km² il limite alto va riconsiderato (`RANGE_FUNZIONI_SENSIBILI`).

## Come è stato ricavato il limite alto
Riproducibile con `tools/range_funzioni_sensibili.py` (rete e duckdb; non fa parte dei test). Celle quadrate di 1 km² entro 6 km dal centro di Roma, Milano e Napoli (336 celle in totale, comprese quelle vuote), grandezza = funzioni pesate per km² come sopra.

- Scuole e strutture per anziani: Overture Maps Places, release 2026-11-18.0, fissata nello strumento (nota del 12/12/2026: il notebook ora usa `OVERTURE_RELEASE = "auto"`, cioè l'ultima release; con una release più recente i conteggi possono cambiare e il limite alto andrebbe ricalcolato) ([documentazione](https://docs.overturemaps.org/guides/places/)), con i filtri di `edh_overture` (confidenza ≥ 0,5, scuole generiche con nome da scuola). Le scuole sono pubbliche e private; strutture per anziani = `retirement_home` e `assisted_living_facility`.
- Ospedali: righe dell'elenco ufficiale del Ministero della Salute, strutture di ricovero attive al 01/10/2026 ([pagina](https://www.salute.gov.it/new/it/banche-dati/elenco-aziende-sanitarie-locali-e-strutture-di-ricovero/), file in `data/salute/`), dei comuni di Roma (058091), Milano (015146) e Napoli (063049), abbinate per nome (somiglianza ≥ 0,6, `edh_salute.somiglianza_nome`) a un punto Overture di categoria ospedale per averne la posizione. Overture da solo conta troppi punti (498 «hospital» a Roma entro 7 km: ambulatori e cliniche), quindi non è usato come elenco.
- Anagrafe MIM degli edifici scolastici (stessa fonte di `edh_facilities`): scaricata e controllata (CSV 2024/25, indirizzi senza coordinate), non usata per il limite perché richiederebbe di geocodificare migliaia di indirizzi; le scuole sono quelle di Overture.

Risultati (funzioni pesate per km², celle di 1 km²):

| Città | scuole | ospedali abbinati | strutture anziani | mediana | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|---|---|
| Roma | 751 | 56 | 106 | 6,0 | 14,0 | 16,2 | 20,9 | 24,0 |
| Milano | 643 | 27 | 96 | 5,2 | 14,0 | 16,9 | 20,9 | 21,5 |
| Napoli | 425 | 24 | 78 | 2,0 | 11,5 | 15,7 | 26,4 | 43,5 |
| Tutte | 1819 | 107 | 280 | 4,5 | 13,5 | 16,5 | 21,5 | 43,5 |

`hi` = 95° percentile di tutte le celle = 16,5 funzioni pesate per km²: valore di saturazione dichiarato, non un limite normativo. Con celle di 500 m il p95 sale a 22,0 e con celle di 2 km scende a 12,5 (dipendenza dalla scala, vedi sopra).

## Limiti
- Overture non è un elenco ufficiale e non è completo; gli ospedali abbinati sono un minimo (a Roma 56 delle 97 righe ufficiali del comune cadono entro 7 km con nome abbinato); i valori di `hi` sono quindi plausibilmente sottostimati di poco.
- Il campione è il centro di tre grandi città: per zone rurali la scala è molto sotto saturazione (punteggi bassi), come atteso per una scala assoluta.
- Capacità e occupazione delle strutture non sono note.
- Non provato in Colab né con i dati EDH reali.

## Caso P01 (Roma, Municipio I)
Dal report della prima prova: 168 570 abitanti e 8 599 ab/km² ⇒ area ≈ 19,60 km² (168 570 / 8 599). Funzioni pesate: 198 scuole + 1,5 × 10 ospedali + 1,5 × 20 strutture per anziani = 243. Funzioni per km² = 243 / 19,60 = 12,40; punteggio = 12,40 / 16,5 = 0,751. Con densità 8 599 ab/km² (punteggio 0,860 su 0-10000), E = 0,5 × 0,860 + 0,5 × 0,751 = 0,805. Prima (una sola zona, componente esclusa): E = 0,860.
