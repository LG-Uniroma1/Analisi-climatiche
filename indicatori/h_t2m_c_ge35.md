# h_t2m_c_ge35: Ore con T >= 35 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_t2m_c_ge35` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Numero di ore dell'anno con t2m_c >= 35.

## Procedura di calcolo

1. T oraria = `t2m` - 273.15 (degC).
2. Conteggio delle ore con t2m_c >= 35 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['t2m_c']`.

Formula sintetica: `ore = sum_h [ t2m_c >= 35 ]`

## Ipotesi e limiti

- Soglia di convenzione.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
