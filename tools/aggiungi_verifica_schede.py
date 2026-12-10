#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Aggiunge a ogni scheda indicatore (<nome>.md) le sezioni "Verifica scientifica" e "Limiti dell'approccio".

Uso:  python tools/aggiungi_verifica_schede.py indicatori
Idempotente: le schede che contengono gia "## Verifica scientifica" non vengono modificate.
Le chiavi senza regola vengono elencate alla fine (non vengono modificate).
"""
import sys
from pathlib import Path

GEN = [
    "Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.",
    "Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.",
    "Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.",
    "Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.",
]
DAILY = [
    "Massimi e minimi giornalieri sono ricavati da 24 valori istantanei orari: sottostimano gli estremi reali (nessuna misura sub-oraria).",
    "Il giorno e il giorno UTC, non quello locale: per l'Italia lo scarto e di 1-2 ore e il massimo diurno cade nello stesso giorno, ma per altre longitudini l'effetto puo essere maggiore e puo spezzare la notte tra due giorni.",
]
G = {}


def grp(name, esito, verifica, limiti, keys):
    for k in keys:
        G[k] = (esito, verifica, limiti)


V_SRC = "Verificata su fonte"
V_NUM = "Verificata con controllo numerico / coerenza interna"
V_NOT = "Non verificabile qui (norma o fonte non consultata)"
V_DEF = "Definizione di progetto (non e un indice standard)"

grp("temp", V_NUM, "Formula banale (media/massimo/minimo di serie giornaliere). Coerente con ETCCDI TXx, TNx, TNn, che pero sono definiti su base mensile: la versione annuale e un'aggregazione scelta dal progetto.",
    DAILY, ["tmean", "TXx", "TNx", "TNn"])
grp("etccdi_count", V_SRC, "Soglia e verso della disuguaglianza coincidono con la definizione ETCCDI (SU: TX > 25 degC; TR: TN > 20 degC; FD: TN < 0 degC), letta sulla pagina ETCCDI.",
    DAILY, ["summer_days", "tropical_nights", "frost_days"])
grp("count_other", V_DEF, "Conteggio con soglia di convenzione (30 e 35 degC): non e un indice ETCCDI. La procedura di conteggio e la stessa degli indici ETCCDI.",
    DAILY + ["La soglia fissa non tiene conto dell'adattamento locale (percentili del clima di riferimento)."], ["hot_days", "very_hot_days"])
grp("degree_days", V_DEF, "Formula standard dei gradi-giorno, somma dei superamenti rispetto a una base. Le basi (18 degC riscaldamento, 24 degC raffrescamento) sono scelte del progetto e non coincidono con le norme nazionali sul riscaldamento.",
    DAILY + ["Con la base di 24 degC `CDD` indica *Cooling Degree Days*: non confondere con il CDD ETCCDI (giorni asciutti consecutivi), che qui e `cdd_dry`.",
             "Temperatura media giornaliera = media di 24 valori orari, non (Tmax+Tmin)/2 come nella pratica di molte norme."], ["HDD", "CDD"])
grp("heatwave", V_DEF, "Algoritmo di conteggio di sequenze (`run_stats`) controllato leggendo il codice: un evento e contato al raggiungimento della lunghezza minima, i giorni in evento includono i giorni successivi. La definizione (Tmax > 35 degC per almeno 3 giorni) non e quella ETCCDI WSDI (>= 6 giorni con TX sopra il 90 percentile calendariale del 1961-1990).",
    DAILY + ["Soglia assoluta: in climi diversi 35 degC ha significato diverso; non e un indicatore di impatto sulla salute.",
             "Il calcolo anno per anno interrompe le sequenze al 31 dicembre (effetto trascurabile per eventi estivi).",
             "`heatwave_maxlen` include anche sequenze piu corte di 3 giorni."], ["heatwave_events", "heatwave_days", "heatwave_maxlen"])
grp("rh_wind_mean", V_NUM, "Medie/massimi di serie orarie; nessuna formula complessa.",
    ["La media annua dell'umidita relativa non e pesata per temperatura e non rappresenta il disagio da caldo-umido.", "Il vento e la media oraria di cella a 10 m: non e la raffica e non rappresenta il vento al suolo in ambiente urbano."], ["rh_mean", "wind_mean", "wind_max"])
grp("precip", V_SRC, "Definizioni confrontate con ETCCDI: Rx5day (somma su 5 giorni che termina nel giorno k) e R20mm (RR >= 20 mm) coincidono; CDD (RR < 1 mm) coincide con `cdd_dry`. Differenze: `prcptot` somma tutti i giorni, ETCCDI PRCPTOT solo i giorni con RR >= 1 mm; Rx1day e Rx5day sono mensili in ETCCDI, qui annuali.",
    ["La precipitazione e un flusso medio orario del modello (`avg_tprate`): unita e intervallo di media non verificati sui dati.",
     "La precipitazione di un modello a 5 km non risolve i temporali convettivi: le intensita estreme (Rx1day, giorni R20mm) sono tipicamente sottostimate.",
     "Il giorno UTC puo spezzare un evento di pioggia tra due giorni.",
     "Il calcolo anno per anno interrompe le sequenze asciutte al 31 dicembre."], ["prcptot", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "cdd_dry"])
grp("hours_T", V_DEF, "Conteggio delle ore con T >= soglia; procedura banale, soglie di convenzione.",
    ["Valore orario istantaneo del modello: un'ora alla volta, senza persistenza o durata minima.", "Non include effetti di umidita, vento o radiazione."], ["h_t2m_c_ge30", "h_t2m_c_ge35"])
grp("hi", V_SRC, "Coefficienti della regressione di Rothfusz, formula semplice di Steadman e correzioni (RH < 13% con 80 <= T <= 112 F: sottratta; RH > 85% con 80 <= T <= 87 F: aggiunta) confrontati con la pagina NWS/WPC: coincidono. Controllo numerico: T = 80, 90, 90, 100 F con RH = 40, 50, 70, 40% danno 79.6, 94.6, 105.9, 109.3 F, coerenti con i valori approssimativi della tabella NWS che ricordo (non riletti dalla fonte).",
    ["Definito per l'ombra e vento debole: non include radiazione.",
     "Regressione non valida per condizioni estreme oltre il campo dei dati di Steadman e non appropriata sotto circa 80 F (26.7 degC), dove si usa la formula semplice (fonte NWS/WPC).",
     "Le soglie di 32 e 39 degC sono scelte del progetto: non verificate rispetto alle categorie NWS."], ["heat_index", "heat_index_max", "h_heat_index_ge32", "h_heat_index_ge39"])
grp("humidex", V_NUM, "Formula di Masterton e Richardson con pressione di vapore da Td (5417.753, 273.16): per T = 30 degC e Td = 20 degC fornisce 37.6, coerente con le tabelle humidex canadesi (valore di riferimento da me ricordato, non riletto).",
    ["Non include radiazione ne vento.", "Calcolato con T e Td istantanee orarie del modello."], ["humidex"])
grp("twb", V_NUM, "Formula di Stull (2011) ricalcolata: T = 20 degC, RH = 50% fornisce 13.70 degC, in accordo con l'esempio dell'articolo che ricordo (13.7 degC, non riletto). Il campo di validita dichiarato (RH 5-99%, T -20..50 degC) e imposto in parte nel codice (RH limitata a 5-99%).",
    ["Valida alla pressione standard a livello del mare: la quota non e considerata.", "Errori maggiori con RH molto bassa e T alta (limite dichiarato da Stull).", "E un bulbo umido psicrometrico, non il bulbo umido naturale usato dal WBGT."], ["twb"])
grp("apparent", V_NUM, "Formula Steadman/BoM all'ombra AT = Ta + 0.33 e - 0.70 ws - 4.00 con e in hPa da RH e T: per 30 degC, RH 50%, 2 m/s fornisce 31.6 degC. Nessuna fonte consultata in questa verifica.",
    ["Versione senza radiazione.", "Usa il vento a 10 m: il modello originale impiega un vento riferito a un'altezza ridotta."], ["apparent_t"])
grp("wbgt_shade", V_NOT, "WBGT interno/all'ombra = 0.7 Tnwb + 0.3 Tg: nel codice Tnwb e sostituito dal bulbo umido psicrometrico di Stull e Tg da T. La norma ISO 7243 non e stata consultata.",
    ["Approssimazione senza radiazione e con Tnwb ~ Tw psicrometrico: non e una misura WBGT conforme a ISO 7243.", "Le soglie 28 e 31 degC sono di convenzione del progetto: non verificate rispetto ai limiti di esposizione lavorativa."], ["wbgt_shade", "wbgt_shade_max", "h_wbgt_shade_ge28", "h_wbgt_shade_ge31"])
grp("utci_shade", V_NOT, "UTCI calcolato con `pythermalcomfort` (non reimplementato). Ingressi coerenti con la definizione: T, RH, vento a 10 m (limitato a 0.5-17 m/s) e Tmr. Con Tmr = T non c'e radiazione.",
    ["Senza il sole il UTCI sottostima lo stress in pieno sole: va letto come UTCI all'ombra.",
     "`limit_inputs=False`: fuori dal dominio di validita (Tmr - T tra -30 e +70 K) il valore non diventa NaN e non e segnalato.",
     "Le classi di stress sono quelle standard UTCI; l'incertezza dell'approssimazione polinomiale rispetto al modello fisiologico non e propagata."], ["utci", "h_utci_shade_ge32", "h_utci_shade_ge38", "h_utci_shade_ge46", "utci_h_classi"])
grp("tmr", V_NUM, "Formula a sei direzioni con fattori angolari 0.06 (alto, basso) e 0.22 (quattro laterali), da cui 0.5 (D + R) e 0.5 (Ld + Lu) nell'ipotesi di isotropia; fattore di proiezione per persona in piedi fp = 0.308 cos(el (0.998 - el^2/50000)); assorbimento 0.7, emissivita 0.97. I pesi e il fattore di proiezione sono quelli noti dalla letteratura (Thorsson et al. 2007) ma non sono stati riletti sulla fonte. Controllo numerico: mezzogiorno estivo (ghi 800, diffusa 150, diretta normale 700, elevazione 60 gradi, Ta 32 degC) -> Tmr 55.5 degC (Tmr - Ta circa 23 K); notte serena (Ta 20 degC) -> 10.7 degC (Tmr - Ta circa -9 K): entrambi plausibili e dentro il dominio UTCI.",
    ["Nessun ostacolo (edifici, alberi): per canyon urbani servono modelli come SOLWEIG.",
     "Persona in piedi, assorbimento e emissivita fissi.",
     "La radiazione diffusa e quella riflessa dipendono dall'albedo e dalla temperatura della cella (`lu`, `refl`), non del sito.",
     "All'ombra l'ombra e un fattore di vista del cielo uniforme (`svf_shade` = 0.5): `refl` e `lu` non sono ridotti, probabile sovrastima di Tmr all'ombra (non quantificata).",
     "Radiazione dal dataset standard (circa 0.35-0.44 gradi) interpolata: nessuna informazione sub-cella.",
     "Convenzione temporale dei flussi (`offset_min` = -30 min) non verificata sui dati."], ["tmr_sun", "tmr_shade", "tmr_sun_max", "h_tmr_sun_ge60", "h_tmr_sun_ge70"])
grp("wbgt_sun", V_NOT, "Forma WBGT esterno = 0.7 Tnwb + 0.2 Tg + 0.1 Ta (come ISO 7243, norma non consultata) con Tnwb ~ Tw psicrometrico. Equazione del globo Tg^4 + c (Tg - Ta) = Tmr^4, con c = 1.1e8 v^0.6 / (eps D^0.4), nella forma della convezione forzata di ISO 7726 (norma non consultata): la risoluzione numerica reintroduce Tmr entro 0.1 degC per v = 0.5, 2, 5 m/s (Tmr = 55.6 degC).",
    ["Il vento e quello a 10 m, mentre ISO 7726 usa quello all'altezza del globo (circa 1.1 m): piu vento = Tg piu bassa. Con Ta 32 degC e Tmr 55.6 degC, Tg vale 42.6, 38.1 e 35.9 degC per 0.5, 2 e 5 m/s (contributo a WBGT: 0.2 Tg, differenza fino a circa 1.3 K).",
     "Tnwb sostituito dal bulbo umido psicrometrico: sottostima l'effetto del sole sul bulbo umido naturale.",
     "Da usare per confronti relativi, non per limiti di esposizione lavorativa (verificare con un modello come Liljegren)."], ["wbgt_sun", "wbgt_sun_max", "h_wbgt_sun_ge28", "h_wbgt_sun_ge31"])
grp("utci_sun", V_NOT, "UTCI via `pythermalcomfort` con Tmr da radiazione: eredita la verifica di `tmr_sun` / `tmr_shade`.",
    ["Eredita tutti i limiti di Tmr (nessun ostacolo, ombra uniforme, radiazione di cella interpolata).",
     "`limit_inputs=False`: i valori fuori dominio non sono segnalati e non e presente un rapporto sulle ore fuori dominio.",
     "I conteggi di ore sopra 32 e 38 degC sono molto sensibili al bias della radiazione e della temperatura del modello."], ["utci_sun", "utci_shade_tmr", "utci_sun_max", "utci_shade_tmr_max", "h_utci_sun_ge32", "h_utci_sun_ge38", "h_utci_shade_tmr_ge32", "h_utci_shade_tmr_ge38"])
grp("blend", V_DEF, "Miscela lineare (1 - s) sole + s ombra delle ore sopra soglia, controllata sul codice. Non e una media fisica.",
    ["La quota di ombra `ombra_pct` e un parametro d'ingresso unico per zona: non rappresenta la variazione nel tempo (ombra che si sposta) ne la differenza tra ombra di edifici e di alberi.",
     "Combinare linearmente conteggi di ore e un'approssimazione: la relazione reale tra ombra e ore di stress non e lineare.",
     "Quando manca uno dei due indicatori la chiave e esclusa e i pesi sono rinormalizzati, cambiando il significato dell'indice."], ["h_utci_ge32", "h_utci_ge38", "h_wbgt_ge28", "h_wbgt_ge31"])
grp("radfields", V_NUM, "Conversioni di segno e unita controllate sul codice (flussi netti -> componenti); il controllo Lu/(sigma skt^4) tra 0.7 e 1.3 e un controllo di segno, non una validazione.",
    ["Le unita e l'intervallo di media dei flussi Climate DT non sono verificati sui dati.", "Risoluzione circa 0.35-0.44 gradi.", "Nessuna correzione del bias con ERA5 nella pipeline."], ["campi_radiativi"])
grp("solar", V_NUM, "Declinazione (Spencer): al 21 giugno 23.45 gradi (valore astronomico 23.44). Equazione del tempo di Spencer. Erbs: continua a kt = 0.22 (0.9802 e 0.9799) e a kt = 0.80 (0.1653 e 0.165).",
    ["Precisione della posizione solare di circa 0.5 gradi: sufficiente per medie orarie, non per applicazioni di precisione.", "Con la diretta stimata da Erbs l'errore non e quantificato (`validate_tmr_decomposition` lo stima solo con ERA5).", "Geometria al punto medio dell'intervallo: dipende da `offset_min` non verificato."], ["geometria_solare"])
grp("basehourly", V_NUM, "Formule standard controllate sul codice: Magnus 17.62/243.12 (RH); vettore del vento; direzione meteorologica (270 - atan2(v, u)); conversione kg m-2 s-1 -> mm/h.",
    ["Magnus sull'acqua anche sotto 0 degC.", "Le statistiche d'area della direzione vanno fatte sui campioni, non sulla media degli angoli.", "Unita e convenzione dei flussi di precipitazione non verificate sui dati."], ["rh", "wind10", "wdir", "pr_mm_h"])
grp("risk", V_DEF, "Struttura H x E x V coerente con il quadro concettuale del rischio come interazione di pericolo, esposizione e vulnerabilita; la media geometrica (con pavimento 0.02) e una scelta di aggregazione del progetto.",
    ["Indice composito: l'ordinamento dipende da pesi, range e normalizzazioni, tutti segnaposto non calibrati.",
     "La media geometrica limita la compensazione tra componenti ma non elimina l'arbitrarieta; il pavimento 0.02 impedisce che un fattore nullo annulli il rischio.",
     "E e V sono costanti nel tempo: dR riflette solo la variazione del pericolo.",
     "Le normalizzazioni relative (min-max tra le zone) rendono i punteggi non confrontabili tra progetti diversi.",
     "Non e una probabilita ne un danno atteso: indice di screening."], ["H_pericolo", "E_esposizione", "V_vulnerabilita", "R_rischio", "dR", "ombra_frac"])
grp("sens", V_DEF, "Monte Carlo sui pesi (lognormale, sigma 0.4, 500 estrazioni): procedura standard per l'analisi di sensibilita, controllata sul codice.",
    ["Considera solo l'incertezza sui pesi, non quella sui range, sulle normalizzazioni, sui dati climatici o sulle soglie.", "La scelta di sigma = 0.4 e del seed e arbitraria."], ["sensibilita_rischio"])
grp("summary", V_NUM, "Differenza futuro - storico di medie su finestre; delta_pct omessa dove l'unita non e un rapporto.",
    ["La variazione percentuale con base prossima a zero e instabile.", "Nessuna significativita statistica (test o intervalli)."], ["delta", "statistiche_cella"])


def build(key):
    esito, ver, lim = G[key]
    lines = "\n".join(f"- {x}" for x in lim + GEN)
    return f"""

## Verifica scientifica

**Esito:** {esito}.

{ver}

## Limiti dell'approccio

{lines}
"""


def main():
    d = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    done, skipped, missing = 0, 0, []
    for p in sorted(d.glob("*.md")):
        key = p.stem
        if key == "INDICE":
            continue
        if key not in G:
            missing.append(key)
            continue
        t = p.read_text(encoding="utf-8")
        if "## Verifica scientifica" in t:
            skipped += 1
            continue
        p.write_text(t.rstrip() + build(key), encoding="utf-8")
        done += 1
    print(f"aggiornate {done}, gia presenti {skipped}, senza regola {missing}")


if __name__ == "__main__":
    main()
