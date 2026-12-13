# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Descrizioni in linguaggio chiaro di ogni valore, indice e sotto-indice del report (dizionario unico).

Ogni descrizione e di 1-3 frasi: cosa misura (con l'unita), come leggerlo (valori alti = piu o meno pericolo, esposizione, vulnerabilita) e perche conta per il caldo e il clima.
Il testo e riusato dalle schede del report, dalla sezione «Rischio per sotto-indice» e dalla mappa 7b (nota sotto l'etichetta dell'indicatore). Le soglie citate nei testi
coincidono con quelle delle formule del report (edh_report_methods) e con le etichette (edh_labels); test_descrizioni.py fallisce se un indicatore del report non ha descrizione
o se un numero del testo non compare nell'etichetta o nelle formule della stessa scheda.
Le chiavi sono quelle dei dati: indicatori annuali (edh_labels.BASE e h_<indice>_<condizione>_ge<soglia>), variabili orarie, colonne SI_* H E V R Z_* del rischio,
colonne mob_* della mobilita e sat_* delle osservazioni satellitari.
"""
import re


def _d(cosa, unita, lettura, perche):
    """Compone la descrizione: cosa misura (unita), come leggerlo, perche conta."""
    u = f" ({unita})" if unita else ""
    return f"{cosa}{u}. {lettura} {perche}"


# ---------------------------------------------------------------------------------------------------- indicatori annuali di clima
_CLIMA = {
    "tmean": ("Temperatura media dell'aria a 2 m, media su tutti i giorni dell'anno", "°C",
              "Valori più alti = clima più caldo in media.", "Un aumento della media sposta verso l'alto anche i giorni estremi e riduce il sollievo notturno."),
    "TXx": ("Temperatura massima più alta dell'anno (il giorno più caldo)", "°C", "Valori più alti = picchi di caldo più intensi.",
            "I picchi di caldo sono quelli che mettono più in difficoltà persone fragili, lavoratori all'aperto e reti energetiche."),
    "TNx": ("Temperatura minima più alta dell'anno (la notte più calda)", "°C", "Valori più alti = notti più calde.",
            "Se di notte non si rinfresca, il corpo e gli edifici non recuperano dal caldo del giorno."),
    "TNn": ("Temperatura minima più bassa dell'anno (la notte più fredda)", "°C", "Valori più alti = inverni meno rigidi; non indica un pericolo da caldo.",
            "Serve a leggere il clima nel suo insieme e il fabbisogno di riscaldamento."),
    "summer_days": ("Giorni dell'anno con temperatura massima sopra 25 °C", "giorni/anno", "Valori più alti = estate più lunga e calda.",
                    "È la soglia più bassa di caldo: indica quanto a lungo si vive con temperature diurne alte."),
    "hot_days": ("Giorni dell'anno con temperatura massima sopra 30 °C", "giorni/anno", "Valori più alti = più giorni di caldo marcato.",
                 "Oltre 30 °C aumentano i disagi all'aperto e la richiesta di raffrescamento."),
    "very_hot_days": ("Giorni dell'anno con temperatura massima sopra 35 °C", "giorni/anno", "Valori più alti = più giorni di caldo molto intenso.",
                      "Sono i giorni in cui il caldo è più pesante per anziani, bambini e malati cronici."),
    "tropical_nights": ("Notti dell'anno con temperatura minima sopra 20 °C", "notti/anno", "Valori più alti = più notti in cui non si rinfresca.",
                        "Le notti calde impediscono il recupero dal caldo del giorno."),
    "frost_days": ("Giorni dell'anno con temperatura minima sotto 0 °C", "giorni/anno", "Valori più bassi = meno gelo; non è un indicatore di pericolo da caldo.",
                   "Il calo dei giorni di gelo è un segnale del riscaldamento e cambia stagioni agricole e consumi."),
    "HDD": ("Gradi-giorno di riscaldamento: somma, sui giorni sotto 18 °C, della distanza dalla media giornaliera a 18 °C", "°C giorno",
            "Valori più alti = più bisogno di riscaldare; con il riscaldamento globale scendono.", "Serve a leggere la domanda di energia invernale, che in futuro cala."),
    "CDD": ("Gradi-giorno di raffrescamento: somma, sui giorni sopra 24 °C, della distanza della media giornaliera da 24 °C", "°C giorno",
            "Valori più alti = più bisogno di raffrescare.", "Misura la domanda di condizionamento estivo, che pesa su rete elettrica e costi delle famiglie."),
    "HDD_eurostat": ("Gradi-giorno di riscaldamento con la definizione Eurostat: 18 °C meno la media giornaliera, solo nei giorni con media fino a 15 °C", "°C giorno",
                     "Valori più alti = più bisogno di riscaldare.", "È la definizione usata nelle statistiche europee, utile per confrontare l'area con i dati ufficiali."),
    "CDD_eurostat": ("Gradi-giorno di raffrescamento con la definizione Eurostat: media giornaliera meno 21 °C, solo nei giorni con media da 24 °C", "°C giorno",
                     "Valori più alti = più bisogno di raffrescare.", "È la definizione europea della domanda di condizionamento, confrontabile con i dati ufficiali."),
    "heatwave_events": ("Numero di ondate di calore dell'anno, intese come almeno 3 giorni consecutivi con temperatura massima sopra 35 °C", "eventi/anno",
                        "Valori più alti = più episodi di caldo prolungato.", "Le ondate di calore mettono sotto stress la salute e i servizi."),
    "heatwave_days": ("Giorni dell'anno che fanno parte di un'ondata di calore (almeno 3 giorni consecutivi con massima sopra 35 °C)", "giorni/anno",
                      "Valori più alti = più giorni in condizioni di caldo prolungato.", "Misura la durata complessiva dell'esposizione al caldo estremo."),
    "heatwave_maxlen": ("Durata dell'ondata di calore più lunga dell'anno (almeno 3 giorni consecutivi con massima sopra 35 °C)", "giorni",
                        "Valori più alti = periodi di caldo più prolungati.", "Più dura l'ondata, meno l'organismo e le reti di servizio riescono a recuperare."),
    "rh_mean": ("Umidità relativa media dell'aria", "%", "Valori più alti = aria più umida; con il caldo l'umidità alta rende più difficile smaltire il calore.",
                "Insieme alla temperatura determina il caldo percepito e lo stress termico."),
    "wind_mean": ("Velocità media del vento a 10 m", "m/s", "Valori più alti = più ventilazione.", "Il vento aiuta a smaltire il calore, ma raffiche forti sono un pericolo per alberi e strutture."),
    "wind_max": ("Velocità oraria massima del vento a 10 m nell'anno", "m/s", "Valori più alti = raffiche più intense e più pericolo da vento.",
                 "Venti forti danneggiano alberi, tetti e infrastrutture e sono un rischio per le persone all'aperto."),
    "prcptot": ("Precipitazione totale dell'anno, su tutti i giorni", "mm", "Valori più alti = anno più piovoso; da leggere insieme all'evaporazione.",
                "La quantità di pioggia determina la disponibilità d'acqua e il rischio di siccità."),
    "prcptot_etccdi": ("Precipitazione totale dell'anno nei soli giorni piovosi (almeno 1 mm), definizione ETCCDI", "mm",
                       "Valori più bassi = anno più secco.", "Un calo della pioggia annua è un segnale di siccità e di minore ricarica delle falde."),
    "rx1day": ("Precipitazione massima in un solo giorno dell'anno", "mm", "Valori più alti = piogge brevi più intense.",
               "Le piogge giornaliere intense sono la causa tipica di allagamenti urbani."),
    "rx5day": ("Precipitazione massima in 5 giorni consecutivi dell'anno", "mm", "Valori più alti = periodi piovosi più abbondanti.",
               "Piogge abbondanti su più giorni saturano il suolo e aumentano il rischio di piene."),
    "wet_days": ("Giorni dell'anno con almeno 1 mm di precipitazione", "giorni/anno", "Valori più bassi = meno giorni di pioggia, piogge più concentrate.",
                 "Cambiare il numero di giorni piovosi modifica la distribuzione dell'acqua durante l'anno."),
    "heavy_rain_days": ("Giorni dell'anno con almeno 20 mm di precipitazione", "giorni/anno", "Valori più alti = più giorni di pioggia intensa.",
                        "Sono i giorni in cui è più probabile che il drenaggio urbano sia in difficoltà."),
    "cdd_dry": ("Periodo secco più lungo dell'anno: giorni consecutivi con meno di 1 mm", "giorni", "Valori più alti = periodi senza pioggia più lunghi.",
                "Periodi secchi lunghi aumentano siccità, stress del verde urbano e rischio incendi."),
    "heat_index_max": ("Valore massimo dell'anno dell'Heat Index, la temperatura che si avverte combinando caldo e umidità", "°C",
                       "Valori più alti = caldo percepito più forte.", "Con aria umida il corpo smaltisce meno calore: lo stesso caldo pesa di più."),
    "wbgt_shade_max": ("Valore massimo dell'anno del WBGT all'ombra, indice di stress da calore usato per il lavoro e lo sport", "°C",
                       "Valori più alti = maggiore stress termico anche all'ombra.", "È un riferimento per limitare attività fisica e lavoro all'aperto nelle ore calde."),
    "ID": ("Giorni dell'anno con temperatura massima sotto 0 °C (giorni di ghiaccio)", "giorni/anno", "Valori più bassi = inverni meno freddi; non indica un pericolo da caldo.",
           "Il calo dei giorni di ghiaccio è uno dei segnali più chiari del riscaldamento."),
    "GSL": ("Lunghezza della stagione di crescita: giorni tra il primo periodo di almeno 6 giorni con temperatura media sopra 5 °C e il primo periodo di almeno 6 giorni sotto 5 °C dopo il 1 luglio (emisfero Nord)", "giorni/anno",
            "Valori più alti = stagione vegetativa più lunga.", "Una stagione più lunga cambia colture e fioriture, ma può anticipare gli stress da caldo e da siccità."),
    "TXn": ("Temperatura massima più bassa dell'anno (il giorno più freddo in termini di massima)", "°C", "Valori più alti = inverni più miti.",
            "Misura gli estremi freddi, che si attenuano con il riscaldamento."),
    "TX10p": ("Quota di giorni con temperatura massima sotto il 10° percentile del clima di riferimento", "% dei giorni", "Valori più bassi = meno giorni insolitamente freddi.",
              "La riduzione dei giorni freddi è un segnale del riscaldamento."),
    "TN10p": ("Quota di notti con temperatura minima sotto il 10° percentile del clima di riferimento", "% dei giorni", "Valori più bassi = meno notti insolitamente fredde.",
              "La riduzione delle notti fredde è un segnale del riscaldamento."),
    "TX90p": ("Quota di giorni con temperatura massima sopra il 90° percentile del clima di riferimento", "% dei giorni", "Valori più alti = più giorni insolitamente caldi (10 % = situazione di riferimento).",
              "Mostra quanto i giorni caldi diventano più frequenti rispetto al passato."),
    "TN90p": ("Quota di notti con temperatura minima sopra il 90° percentile del clima di riferimento", "% dei giorni", "Valori più alti = più notti insolitamente calde (10 % = situazione di riferimento).",
              "Le notti calde riducono il recupero dal caldo del giorno."),
    "WSDI": ("Giorni in sequenze di almeno 6 giorni con temperatura massima sopra il 90° percentile", "giorni/anno", "Valori più alti = più periodi caldi prolungati.",
             "Misura quanto il caldo si presenta in episodi lunghi, più dannosi dei singoli giorni caldi."),
    "CSDI": ("Giorni in sequenze di almeno 6 giorni con temperatura minima sotto il 10° percentile", "giorni/anno", "Valori più bassi = meno periodi freddi prolungati.",
             "Serve a verificare la riduzione degli episodi di freddo, che accompagna il riscaldamento."),
    "DTR": ("Escursione termica giornaliera media: differenza tra temperatura massima e minima", "°C", "Valori più bassi = notti relativamente più calde rispetto al giorno.",
            "Un'escursione ridotta indica che di notte si rinfresca poco, quindi meno recupero dal caldo."),
    "R10mm": ("Giorni dell'anno con almeno 10 mm di precipitazione", "giorni/anno", "Valori più alti = più giorni di pioggia moderata o forte.",
              "Descrive la frequenza delle piogge significative per il drenaggio e per le riserve d'acqua."),
    "SDII": ("Intensità media della pioggia nei giorni piovosi: precipitazione totale divisa per i giorni con almeno 1 mm", "mm/giorno", "Valori più alti = piogge più intense quando piove.",
             "Piogge più intense a parità di totale aumentano il rischio di allagamenti."),
    "CWD": ("Periodo piovoso più lungo dell'anno: giorni consecutivi con almeno 1 mm", "giorni", "Valori più alti = periodi piovosi più lunghi.",
            "Periodi piovosi lunghi saturano il suolo e favoriscono le piene."),
    "R95pTOT": ("Precipitazione caduta nei giorni molto piovosi, sopra il 95° percentile dei giorni piovosi", "mm", "Valori più alti = più acqua portata dagli eventi intensi.",
                "Mostra quanta parte della pioggia arriva in eventi estremi."),
    "R99pTOT": ("Precipitazione caduta nei giorni estremamente piovosi, sopra il 99° percentile dei giorni piovosi", "mm", "Valori più alti = più acqua portata dagli eventi rarissimi.",
                "Sono gli eventi che più spesso causano allagamenti gravi."),
    "EHF_max": ("Valore massimo annuo dell'Excess Heat Factor, indice di ondata di calore che confronta le ultime 3 giornate con il clima del luogo", "°C²",
                "Valori più alti = ondata di calore più intensa.", "È un indice usato per valutare l'impatto delle ondate di calore sulla salute."),
    "EHF_giorni": ("Giorni compresi in almeno un periodo di 3 giorni con EHF positivo, cioè in ondata di calore secondo l'EHF", "giorni/anno", "Valori più alti = più giorni di caldo anomalo rispetto al clima locale.",
                   "Contare i giorni di ondata aiuta a stimare per quanto tempo la popolazione è sotto stress da caldo."),
    "EHF_severi": ("Giorni dell'anno con ondata di calore severa secondo l'EHF (indice pari o superiore all'85° percentile degli EHF positivi del periodo di riferimento)", "giorni/anno", "Valori più alti = più giorni di caldo severo.",
                   "Le ondate severe sono i periodi di caldo più anomalo rispetto al clima locale."),
    "EHF_estremi": ("Giorni dell'anno con ondata di calore estrema secondo l'EHF (indice pari o superiore a 3 volte l'85° percentile degli EHF positivi)", "giorni/anno", "Valori più alti = più giorni di caldo estremo.",
                    "Le ondate estreme mettono più sotto pressione salute e servizi."),
    "lancet_giorni": ("Giorni di ondata di calore secondo il Lancet Countdown: temperatura minima e massima entrambe sopra il 95° percentile", "giorni/anno", "Valori più alti = più giorni di caldo anomalo di giorno e di notte.",
                      "È la definizione del Lancet Countdown per monitorare l'esposizione al caldo."),
    "lancet_eventi": ("Numero di ondate di calore secondo il Lancet Countdown (sequenze di giorni con minima e massima sopra il 95° percentile)", "eventi/anno", "Valori più alti = più episodi di caldo anomalo.",
                      "Permette di confrontare l'area con gli indicatori del Lancet Countdown."),
    "et0_hargreaves": ("Evapotraspirazione di riferimento annua, stimata dalle temperature con il metodo Hargreaves-Samani: acqua che il suolo e le piante perderebbero con acqua sempre disponibile", "mm",
                       "Valori più alti = maggiore richiesta d'acqua dell'atmosfera.", "Con più caldo aumenta la richiesta d'acqua del verde e delle colture, anche a parità di pioggia."),
    "aridity_index": ("Indice di aridità annuale: precipitazione divisa per l'evapotraspirazione potenziale (P/ET0)", "senza unità", "Valori più bassi = clima più arido.",
                      "Un indice in calo significa meno acqua disponibile rispetto alla richiesta e più rischio di siccità."),
    "cwb": ("Bilancio idrico climatico annuo: precipitazione meno evapotraspirazione potenziale", "mm", "Valori più negativi = maggiore deficit d'acqua.",
            "Un bilancio negativo indica che la pioggia non basta a coprire la richiesta d'acqua."),
    "GDD_winkler": ("Gradi-giorno di crescita di Winkler: somma, da aprile a ottobre, di quanto la media giornaliera supera 10 °C", "°C giorno", "Valori più alti = stagione più calda per la vite.",
                    "Indica quali varietà e quali regioni viticole sono adatte, e quanto il clima si sposta verso condizioni più calde."),
    "winkler_class": ("Regione climatica di Winkler per la vite, da I (molto fresca) a V (molto calda), ricavata dai gradi-giorno di crescita", "classe I-V", "Classi più alte = clima più caldo per la vite.",
                      "Uno spostamento di classe segnala un cambiamento delle condizioni per la viticoltura."),
    "huglin": ("Indice eliotermico di Huglin, da aprile a settembre, che combina medie e massime e tiene conto della latitudine", "°C giorno", "Valori più alti = stagione più calda per la vite.",
               "Serve a valutare l'idoneità viticola e la maturazione dell'uva in un clima più caldo."),
    "aridity_class": ("Classe UNEP di aridità, ricavata dal rapporto tra precipitazione ed evapotraspirazione potenziale (iperarido, arido, semiarido, subumido secco, umido)", "classe",
                      "Classi più aride = meno acqua disponibile rispetto alla richiesta.", "Uno spostamento verso classi più aride segnala un rischio crescente di siccità."),
}

# indici bioclimatici e mensili (sviluppo_indici): BIO1-BIO19, aridità classica, stagioni e classi sulla climatologia di finestra
_T_ALTA = "Valori più alti = clima più caldo."
_P_ALTA = "Valori più alti = clima più piovoso."
_CLIMA.update({
    "BIO1": ("Temperatura media annua calcolata dalle medie mensili di massima e minima, come nelle variabili bioclimatiche WorldClim", "°C", _T_ALTA,
             "È la base di quasi tutte le classificazioni climatiche e dei modelli di distribuzione delle specie."),
    "BIO2": ("Escursione diurna media: differenza tra massima e minima, mediata sui mesi", "°C", "Valori più alti = giornate con forte differenza tra giorno e notte.",
             "Notti che si raffreddano poco riducono l'escursione e il recupero dal caldo."),
    "BIO3": ("Isotermalità: quanto l'escursione diurna pesa sull'escursione annua", "%", "Valori più alti = clima con escursione giornaliera simile a quella stagionale.",
             "Distingue climi oceanici e tropicali, più uniformi, da climi continentali."),
    "BIO4": ("Stagionalità della temperatura: deviazione standard delle temperature medie mensili", "°C", "Valori più alti = stagioni più contrastate.",
             "Indica quanto il clima passa da inverni freddi a estati calde."),
    "BIO5": ("Media della temperatura massima nel mese più caldo dell'anno", "°C", "Valori più alti = estati più calde.",
             "Descrive il caldo tipico del mese peggiore, più stabile del singolo picco giornaliero."),
    "BIO6": ("Media della temperatura minima nel mese più freddo dell'anno", "°C", "Valori più alti = inverni meno rigidi.",
             "Serve a leggere il freddo invernale e il fabbisogno di riscaldamento."),
    "BIO7": ("Escursione termica annua: differenza tra la massima del mese più caldo e la minima del mese più freddo", "°C", "Valori più alti = clima più continentale.",
             "Misura l'ampiezza del ciclo stagionale della temperatura."),
    "BIO8": ("Temperatura media dei tre mesi consecutivi più piovosi", "°C", "Valori più alti = piogge concentrate nella stagione calda.",
             "Indica se l'acqua arriva quando fa caldo o quando fa freddo."),
    "BIO9": ("Temperatura media dei tre mesi consecutivi più secchi", "°C", "Valori più alti = stagione secca calda, tipica dei climi mediterranei.",
             "Una stagione secca e calda aumenta lo stress idrico del verde."),
    "BIO10": ("Temperatura media dei tre mesi consecutivi più caldi", "°C", "Valori più alti = estate più calda.",
              "Descrive l'estate nel suo insieme, non solo i giorni estremi."),
    "BIO11": ("Temperatura media dei tre mesi consecutivi più freddi", "°C", "Valori più alti = inverni più miti.",
              "Descrive l'inverno nel suo insieme e il fabbisogno di riscaldamento."),
    "BIO12": ("Precipitazione annua: somma delle precipitazioni mensili", "mm", _P_ALTA, "È la disponibilità d'acqua di base per suolo, verde e colture."),
    "BIO13": ("Precipitazione del mese più piovoso dell'anno", "mm", "Valori più alti = mesi molto piovosi.", "Segnala la concentrazione delle piogge in pochi mesi."),
    "BIO14": ("Precipitazione del mese più secco dell'anno", "mm", "Valori più bassi = mesi quasi senza pioggia.", "Un mese molto secco indica una stagione di deficit idrico."),
    "BIO15": ("Stagionalità della precipitazione: coefficiente di variazione delle precipitazioni mensili", "%", "Valori più alti = piogge concentrate in pochi mesi.",
              "Piogge irregolari rendono più difficile la gestione dell'acqua."),
    "BIO16": ("Precipitazione dei tre mesi consecutivi più piovosi", "mm", "Valori più alti = stagione umida più intensa.", "Indica il volume d'acqua della stagione piovosa."),
    "BIO17": ("Precipitazione dei tre mesi consecutivi più secchi", "mm", "Valori più bassi = stagione secca più marcata.", "Misura la severità della stagione secca."),
    "BIO18": ("Precipitazione dei tre mesi consecutivi più caldi", "mm", "Valori più bassi = estate più secca.", "Poca pioggia nei mesi caldi aumenta lo stress idrico e il rischio di incendi."),
    "BIO19": ("Precipitazione dei tre mesi consecutivi più freddi", "mm", "Valori più alti = inverni più piovosi.", "Indica quanto le piogge si concentrano in inverno."),
    "demartonne": ("Indice di aridità di De Martonne: precipitazione annua divisa per la temperatura media più dieci gradi", "mm/°C", "Valori più bassi = clima più arido.",
                   "È un indice classico, usato per confrontare l'aridità con la letteratura climatologica e agronomica."),
    "lang": ("Pluviofattore di Lang: precipitazione annua divisa per la temperatura media", "mm/°C", "Valori più bassi = clima più arido.",
             "Non è definito con temperatura media non positiva; serve a classificare il clima per tipo di vegetazione."),
    "emberger_q2": ("Quoziente pluviotermico di Emberger: precipitazione rapportata all'escursione tra il mese più caldo e il più freddo", "senza unità",
                    "Valori più bassi = clima più arido.", "È l'indice classico dei bioclimi mediterranei."),
    "P_inverno": ("Precipitazione invernale: dicembre dell'anno precedente, gennaio e febbraio", "mm", "Valori più alti = inverno più piovoso.",
                  "Insieme alle altre stagioni definisce il regime pluviometrico."),
    "P_primavera": ("Precipitazione primaverile: marzo, aprile e maggio", "mm", "Valori più alti = primavera più piovosa.", "Conta per la ricarica del suolo prima dell'estate."),
    "P_estate": ("Precipitazione estiva: giugno, luglio e agosto", "mm", "Valori più bassi = estate più secca.", "Poca pioggia estiva si somma al caldo e aumenta lo stress idrico."),
    "P_autunno": ("Precipitazione autunnale: settembre, ottobre e novembre", "mm", "Valori più alti = autunno più piovoso.", "L'autunno piovoso è tipico dei regimi mediterranei."),
    "demartonne_class": ("Classe di De Martonne calcolata sulla climatologia mensile della finestra (da arido a estremamente umido)", "classe",
                         "Classi più aride = meno acqua rispetto al caldo.", "Uno spostamento verso classi più aride segnala un clima più secco."),
    "lang_class": ("Classe del pluviofattore di Lang sulla climatologia mensile della finestra (da desertico a perumido)", "classe",
                   "Classi più aride = vegetazione potenziale meno ricca.", "Collega il clima al tipo di vegetazione che può sostenere."),
    "emberger_class": ("Classe bioclimatica di Emberger del solo quoziente Q2 sulla climatologia della finestra (arido, semiarido, subumido, umido)", "classe",
                       "Classi più aride = bioclima più secco.", "Il climagramma completo, che usa anche la minima del mese più freddo, non è riprodotto."),
    "regime_pluviometrico": ("Regime pluviometrico: stagioni in ordine decrescente di precipitazione sulla climatologia della finestra", "tipo",
                             "Non è un punteggio: indica in quale stagione piove di più.", "Un cambio di regime indica uno spostamento stagionale delle piogge."),
})

# ---------------------------------------------------------------------------------------------------- variabili orarie e indici composti
_ORARIE = {
    "t2m_c": ("Temperatura dell'aria a 2 m, valori orari", "°C", "Valori più alti = più caldo.", "È la base di quasi tutti gli indicatori di caldo."),
    "rh": ("Umidità relativa dell'aria, valori orari", "%", "Valori più alti = aria più umida.", "Con il caldo l'umidità alta riduce la capacità del corpo di raffreddarsi sudando."),
    "wind10": ("Velocità del vento a 10 m, valori orari", "m/s", "Valori più alti = più ventilazione o più pericolo da vento forte.", "Il vento modula il caldo percepito e, se forte, danneggia alberi e strutture."),
    "pr_mm_h": ("Precipitazione oraria", "mm/h", "Valori più alti = piogge più intense.", "L'intensità oraria determina il carico sul drenaggio urbano."),
}
_INDICI_ORARI = {   # indice: (cosa e, unita, perche conta)
    "t2m_c": ("la temperatura dell'aria", "Più ore calde significano più tempo di esposizione al caldo."),
    "heat_index": ("l'Heat Index (caldo percepito, da temperatura e umidità)", "Con aria umida il corpo smaltisce meno calore: più ore sopra soglia significano più stress."),
    "humidex": ("l'Humidex (caldo percepito, da temperatura e umidità)", "Più ore sopra soglia significano più tempo con disagio da caldo umido."),
    "wbgt": ("il WBGT (indice di stress da calore per lavoro e sport)", "Più ore sopra soglia significano più tempo in cui l'attività fisica all'aperto è a rischio."),
    "utci": ("l'UTCI (temperatura percepita da una persona, da temperatura, vento, umidità e radiazione)", "Più ore sopra soglia significano più tempo di stress termico per chi è all'aperto."),
    "tmr": ("la temperatura media radiante (calore che arriva dal sole e dalle superfici)", "Più ore sopra soglia significano più tempo di forte irraggiamento sulle persone."),
    "apparent": ("la temperatura apparente (caldo percepito)", "Più ore sopra soglia significano più tempo con caldo percepito alto."),
}
_COND_TESTO = {"shade": "all'ombra", "sun": "al sole", "shade_tmr": "all'ombra con la radiazione dei dintorni", "sun_tmr": "al sole con la radiazione diretta"}

_HOURS = re.compile(r"h_(.+)_ge([0-9]+(?:[.][0-9]+)?)")
_MAX = re.compile(r"(.+)_max")


def _ore(key):
    """Descrizione di un conteggio orario h_<indice>[_<condizione>]_ge<soglia>; None se la chiave non ha questa forma."""
    m = _HOURS.fullmatch(str(key))
    if not m:
        return None
    body, thr = m.groups()
    for idx in sorted(_INDICI_ORARI, key=len, reverse=True):
        if body == idx or body.startswith(idx + "_"):
            rest = body[len(idx) + 1:]
            cond = _COND_TESTO.get(rest, rest.replace("_", " ")) if rest else ""
            cosa, perche = _INDICI_ORARI[idx]
            t = thr.replace(".", ",")
            return _d(f"Ore dell'anno in cui {cosa}{(' ' + cond) if cond else ''} raggiunge o supera {t} °C", "", "Valori più alti = più ore di caldo sopra questa soglia.", perche)
    return None


# ---------------------------------------------------------------------------------------------------- rischio: sotto-indici, H, E, V, R, componenti
_RISCHIO = {
    "H": ("Pericolo da caldo H: media pesata dei punteggi degli indicatori di caldo, nel modello a sotto-indici 0,60 per il caldo diurno e 0,40 per il caldo notturno (punteggio 0 = limite basso del range, 1 = limite alto, oltre 1 se lo supera)", "senza unità",
          "Valori più alti = più pericolo da caldo.", "È la componente climatica del rischio e cresce con il riscaldamento."),
    "E": ("Esposizione E: quanta popolazione e quante funzioni sensibili (ospedali, scuole, strutture per anziani) sono presenti nella zona", "0-1", "Valori più alti = più persone e servizi esposti.",
          "A parità di caldo, più persone esposte significano più danno potenziale."),
    "V": ("Vulnerabilità V: quanto la zona è meno capace di sopportare il caldo (popolazione anziana, superfici impermeabili, poco verde)", "0-1", "Valori più alti = zona più vulnerabile.",
          "Anziani, superfici scure e poco verde aumentano gli effetti del caldo sulle persone."),
    "R": ("Rischio R da caldo: combina pericolo H, esposizione E e vulnerabilità V (metodo predefinito: media geometrica, R = (H · E · V)^(1/3))", "senza unità", "Valori più alti = rischio più alto; è un indice di screening per confrontare le zone.",
          "Aiuta a capire dove il caldo avrà più probabilmente effetti, non misura danni."),
    "SI_caldo_diurno": ("Sotto-indice caldo diurno e comfort termico: media pesata dei punteggi di UTCI, WBGT, Heat Index, temperatura media radiante e massimi di caldo percepito", "senza unità",
                        "Valori più alti = più stress da caldo di giorno.", "Riguarda soprattutto chi lavora o si muove all'aperto nelle ore calde."),
    "SI_caldo_notturno": ("Sotto-indice caldo notturno e ondate di calore: media pesata dei punteggi di notti tropicali, giorni di ondata di calore, EHF, Lancet e notti calde", "senza unità",
                          "Valori più alti = meno recupero di notte e più giorni di caldo anomalo.", "Di notte e nei periodi prolungati il corpo recupera meno dal caldo."),
    "SI_precipitazioni": ("Sotto-indice precipitazioni intense: media pesata dei punteggi di pioggia massima in 1 e 5 giorni, giorni di pioggia intensa e precipitazione negli eventi estremi", "senza unità",
                          "Valori più alti = più pericolo da piogge intense; è un pericolo a parte e non entra nel rischio complessivo da caldo.", "Piogge intense causano allagamenti e interrompono servizi, soprattutto dove il suolo è impermeabilizzato."),
    "SI_siccita": ("Sotto-indice siccità e aridità: media pesata dei punteggi di periodo secco, precipitazione annua, indice di aridità, bilancio idrico e SPEI a 12 mesi (mesi secchi e minimo annuo)", "senza unità",
                   "Valori più alti = più pericolo di siccità; è un pericolo a parte e non entra nel rischio complessivo da caldo.", "La siccità riduce acqua disponibile e verde urbano, che a sua volta raffresca la città."),
    "SI_vento": ("Sotto-indice vento: punteggio della velocità massima oraria del vento a 10 m", "senza unità", "Valori più alti = più pericolo da vento forte; è un pericolo a parte e non entra nel rischio complessivo da caldo.",
                 "Il vento forte danneggia alberi e strutture ed espone persone e cose."),
    "SI_incendi": ("Sotto-indice pericolo di incendio: media pesata dei punteggi dei giorni con Fire Weather Index (FWI) di almeno 21,3 e del massimo stagionale del FWI, che misura il tempo e non la vegetazione da bruciare", "senza unità",
                   "Valori più alti = più pericolo meteorologico di incendio; è un pericolo a parte e non entra nel rischio complessivo da caldo.",
                   "Dove c'è vegetazione, il tempo caldo, secco e ventoso rende gli incendi più probabili e più difficili da controllare."),
    "SI_energia_raffrescamento": ("Sotto-indice descrittivo della domanda di raffrescamento, da gradi-giorno di raffrescamento", "senza unità", "Valori più alti = più domanda di condizionamento.",
                                  "È informativo: non entra nel rischio, ma indica la pressione sulla rete elettrica d'estate."),
    "SI_energia_riscaldamento": ("Sotto-indice descrittivo della domanda di riscaldamento, da gradi-giorno di riscaldamento", "senza unità", "Valori più alti = più domanda di riscaldamento.",
                                 "È informativo: non entra nel rischio, ma completa il quadro dei consumi energetici."),
    "SI_popolazione": ("Sotto-indice descrittivo della popolazione: densità di popolazione e quota di anziani", "senza unità", "Valori più alti = più persone esposte o fragili.",
                       "È informativo e aiuta a leggere dove si concentra la popolazione da proteggere."),
    "SI_servizi": ("Sotto-indice descrittivo dei servizi sensibili: ospedali, scuole e strutture per anziani presenti nella zona", "senza unità", "Valori più alti = più servizi sensibili.",
                   "È informativo: indica dove un'interruzione dei servizi per caldo avrebbe più effetti."),
    "SI_suolo_verde": ("Sotto-indice descrittivo di suolo e verde: impermeabilizzazione, verde e ombra della zona", "senza unità", "Valori più alti = più superfici impermeabili e meno verde e ombra.",
                       "Il suolo impermeabile accumula calore e il verde lo riduce con ombra ed evaporazione."),
    "SI_mobilita": ("Sotto-indice diagnostico di accessibilità e mobilità: offerta di strade, sosta, trasporto pubblico e ricarica elettrica nella zona", "0-1", "Valori più alti = più esposizione o meno capacità di muoversi.",
                    "Nel notebook (predefinito) il gruppo esposizione entra in E con peso 0,05 e quello di capacità in V con peso 0,10; serve anche a leggere quanto la zona dipende dall'auto e quanto raggiunge i servizi."),
    "Z_densita_ab_km2": ("Punteggio normalizzato della densità di popolazione, componente di esposizione E", "0-1", "Valori più alti = più abitanti per km².", "Più abitanti nella stessa area significano più persone esposte al caldo."),
    "Z_funzioni_sensibili": ("Punteggio normalizzato delle funzioni sensibili per km² (ospedali e strutture per anziani 1,5 per punto, scuole 1,0, divisi per l'area della zona; scala assoluta, limite alto nella tabella dei pesi), componente di esposizione E", "0-1", "Valori più alti = più servizi sensibili per km².",
                             "Dove sono presenti persone fragili o servizi essenziali un'emergenza da caldo ha più effetti."),
    "Z_anziani_pct": ("Punteggio normalizzato della quota di popolazione anziana, componente di vulnerabilità V", "0-1", "Valori più alti = più anziani.", "Gli anziani sopportano meno il caldo e hanno maggior rischio di complicazioni."),
    "Z_impermeabilizzazione_pct": ("Punteggio normalizzato della quota di suolo impermeabilizzato, componente di vulnerabilità V", "0-1", "Valori più alti = più superfici artificiali.", "Asfalto e cemento accumulano calore e riscaldano la zona."),
    "Z_verde_pct": ("Punteggio normalizzato della copertura di verde, componente di vulnerabilità V (direzione invertita: meno verde = punteggio più alto)", "0-1", "Valori più alti = meno verde.", "Il verde riduce la temperatura con l'ombra e l'evapotraspirazione."),
}

# ---------------------------------------------------------------------------------------------------- osservazioni satellitari
_SAT = {
    "sat_ndvi_estivo": ("NDVI estivo (mediana tra gli anni, nei giorni sereni di giugno-agosto) da Sentinel-2 a 10 m: indice di vegetazione verde", "senza unità", "Valori più alti = più vegetazione verde.",
                        "Più vegetazione significa più ombra ed evapotraspirazione, quindi meno caldo in superficie."),
    "sat_verde_ndvi_pct": ("Frazione di vegetazione ricavata dall'NDVI estivo, con soglie 0,2 e 0,8", "% dell'area", "Valori più alti = più copertura vegetale.",
                           "È una misura satellitare del verde utile a confrontare le zone."),
    "sat_lst_giorno_c": ("Temperatura della superficie al passaggio diurno del satellite Landsat 8-9 (circa 10:00-10:30 locali) in estate, valore al top dell'atmosfera senza correzione atmosferica", "°C", "Valori più alti = superfici più calde (non è la temperatura dell'aria).",
                         "Mostra le isole di calore di tetti, asfalto e suolo nudo."),
    "sat_lst_notte_c": ("Temperatura della superficie al passaggio notturno del satellite Sentinel-3 in estate, risoluzione 1 km", "°C", "Valori più alti = superfici che restano più calde di notte (non è la temperatura dell'aria).",
                        "Indica dove la città restituisce più calore di notte."),
    "sat_suhi_giorno_k": ("Differenza tra la temperatura superficiale diurna della zona e la media delle zone pesata per area", "K", "Valori positivi = zona più calda della media delle zone.",
                          "Evidenzia le zone che si scaldano di più a parità di clima."),
    "sat_suhi_notte_k": ("Differenza tra la temperatura superficiale notturna della zona e la media delle zone pesata per area", "K", "Valori positivi = zona che di notte resta più calda della media delle zone.",
                         "Evidenzia le zone che di notte restano più calde, cioè le isole di calore notturne."),
}

# ---------------------------------------------------------------------------------------------------- erba e acqua (edh_erba_acqua): (cosa, unita, lettura, perche)
_EA = {
    "erba_pct": ("Quota della zona coperta da erba (prati e vegetazione erbacea, anche temporanea) da Copernicus Herbaceous Cover a 10 m", "% dell'area", "Valori più alti = più prati.",
                 "I prati raffrescano la superficie con l'evaporazione ma danno poca ombra: contano meno degli alberi nel sotto-indice «suolo e verde»."),
    "acqua_pct": ("Quota della zona coperta da acqua (fiumi, laghi, canali, mare) da Copernicus High Resolution Water Layer a 10 m", "% dell'area", "Valori più alti = più acqua.",
                  "Le superfici d'acqua possono rinfrescare l'aria vicina; è un'informazione descrittiva e non entra nel rischio."),
    "acqua_dist_media_m": ("Distanza media dei punti della zona dal corpo idrico più vicino, con i punti oltre il raggio dichiarato contati come il raggio", "m", "Valori più bassi = acqua più vicina.",
                           "Più si è vicini all'acqua, più si può sentire il suo effetto rinfrescante; è un'informazione descrittiva."),
    "acqua_dist_min_m": ("Distanza minima tra la zona e il corpo idrico più vicino, entro il raggio dichiarato (0 se l'acqua è dentro la zona)", "m", "Valori più bassi = acqua più vicina; manca se non c'è acqua entro il raggio.",
                         "Indica se una zona ha un corpo idrico a portata di camminata; è un'informazione descrittiva."),
    "acqua_entro_raggio_pct": ("Quota della zona che dista meno del raggio dichiarato dal corpo idrico più vicino", "% dell'area", "Valori più alti = più area vicina all'acqua.",
                               "Mostra quanta parte della zona può avere un effetto rinfrescante dell'acqua vicina; è un'informazione descrittiva."),
}


# ---------------------------------------------------------------------------------------------------- terreno (edh_terreno): (cosa, unita, lettura, perche)
_TER = {
    "quota_media_m": ("Quota media del terreno della zona sul livello del mare, dal modello digitale del terreno (TINITALY 10 m in Italia, altrimenti Copernicus DEM)", "m", "Valori più alti = zona più in alto.",
                      "La temperatura scende di circa 6,5 °C ogni 1000 m, quindi una zona più alta è in media più fresca (informazione descrittiva)."),
    "pendenza_media_deg": ("Pendenza media del terreno della zona, in gradi (0 = piano, 45 = 100 %)", "gradi", "Valori più alti = terreno più ripido.",
                           "Un terreno ripido riceve il sole in modo molto diverso dal piano e fa scorrere l'aria (informazione descrittiva)."),
    "esposizione_sud_pct": ("Quota della zona che guarda a sud o a sud-ovest su un pendio di almeno 5 gradi", "% dell'area", "Valori più alti = più versanti rivolti al sole del pomeriggio.",
                            "I versanti a sud e sud-ovest ricevono più sole nelle ore calde e si scaldano di più (informazione descrittiva)."),
}


# ---------------------------------------------------------------------------------------------------- mobilita: (cosa, unita, lettura, perche)
_P = "Aiuta a leggere quanto la zona dipende dall'auto e quanto raggiunge servizi e luoghi freschi."
_MOB = {
    "area_km2": ("Area della zona", "km²", "Valori più alti = zona più estesa.", "Serve a trasformare i conteggi in densità confrontabili tra zone."),
    "strade_km": ("Lunghezza totale della rete stradale mappata", "km", "Valori più alti = più strade.", "Le strade asfaltate assorbono calore e portano traffico."),
    "strade_km_km2": ("Densità della rete stradale: chilometri di strada per km² di zona", "km/km²", "Valori più alti = più asfalto e traffico.", "L'asfalto scuro accumula calore e il traffico aggiunge calore e inquinanti."),
    "strade_principali_km": ("Lunghezza delle strade principali", "km", "Valori più alti = più grandi assi di traffico.", "Le strade principali concentrano traffico, calore e inquinamento."),
    "strade_locali_km": ("Lunghezza delle strade locali", "km", "Valori più alti = rete locale più estesa.", "Descrive la capillarità della rete e il suolo asfaltato."),
    "strade_ciclopedonali_km": ("Lunghezza dei percorsi ciclopedonali", "km", "Valori più alti = più alternative all'auto.", "Percorsi ciclopedonali ombreggiati aiutano a muoversi con meno calore."),
    "tpl_fermate_n": ("Numero di fermate del trasporto pubblico", "n", "Valori più alti = più punti di accesso al trasporto pubblico.", _P),
    "tpl_fermate_km2": ("Densità di fermate del trasporto pubblico", "n/km²", "Valori più alti = copertura più fitta.", _P),
    "tpl_bus_n": ("Numero di fermate di autobus", "n", "Valori più alti = più fermate bus.", _P),
    "tpl_tram_n": ("Numero di fermate del tram", "n", "Valori più alti = più fermate tram.", _P),
    "tpl_metro_n": ("Numero di fermate della metropolitana", "n", "Valori più alti = più accesso al trasporto rapido.", _P),
    "tpl_ferrovia_n": ("Numero di stazioni e fermate ferroviarie", "n", "Valori più alti = più accesso al treno.", _P),
    "tpl_cop300_pct": ("Quota dell'area entro 300 m da una fermata (soglia pedonale più severa)", "%", "Valori più alti = più area ben servita a piedi.", _P),
    "tpl_cop500_pct": ("Quota dell'area entro 500 m da una fermata", "%", "Valori più alti = più area ben servita.", _P),
    "tpl_cop500_rapido_pct": ("Quota dell'area entro 500 m da una fermata di tram, metropolitana o treno", "%", "Valori più alti = più area con trasporto rapido.", _P),
    "tpl_dist_centroide_m": ("Distanza del centro della zona dalla fermata più vicina", "m", "Valori più alti = fermata più lontana.", "Una fermata lontana costringe a camminare di più al caldo o a usare l'auto."),
    "tpl_partenze_ora": ("Partenze orarie del trasporto pubblico da dati GTFS dell'utente", "partenze/ora", "Valori più alti = servizio più frequente.", "La frequenza determina quanto il trasporto pubblico è un'alternativa reale."),
    "taxi_n": ("Numero di posteggi taxi", "n", "Valori più alti = più alternative all'auto privata.", "I taxi sono un'alternativa quando non si può camminare al caldo."),
    "taxi_posti_noti": ("Numero di posti taxi dichiarati", "n", "Valori più alti = più posti noti.", "Il conteggio è un minimo: i posti non dichiarati non sono contati."),
    "taxi_n_km2": ("Densità di posteggi taxi", "n/km²", "Valori più alti = più posteggi per km².", "Descrive la disponibilità di un'alternativa all'auto privata."),
    "sosta_parcheggi_n": ("Numero di parcheggi mappati", "n", "Valori più alti = più aree di sosta.", "Le aree di sosta sono superfici scure e impermeabili."),
    "sosta_parcheggi_con_capacity_n": ("Numero di parcheggi con capacità dichiarata", "n", "Valori più alti = dati più completi.", "Indica quanto il conteggio degli stalli è affidabile."),
    "sosta_stalli_noti": ("Stalli di sosta noti (minimo)", "n", "Valori più alti = più stalli noti.", "Gli stalli sono superfici impermeabili che accumulano calore; il numero è un minimo."),
    "sosta_stalli_noti_km2": ("Densità di stalli di sosta noti (minimo)", "n/km²", "Valori più alti = più superfici di sosta.", "Sosta densa significa più superfici scure e impermeabili."),
    "sosta_stalli_singoli_n": ("Numero di stalli mappati singolarmente", "n", "Valori più alti = più stalli mappati.", "Completa il conteggio degli stalli noti."),
    "ricarica_osm_n": ("Colonnine di ricarica elettrica da OpenStreetMap", "n", "Valori più alti = più colonnine mappate.", "La mobilità elettrica riduce calore e inquinanti locali dei motori termici."),
    "ricarica_osm_capacity_nota": ("Punti di ricarica dichiarati da OpenStreetMap", "n", "Valori più alti = più punti dichiarati.", "Il conteggio è un minimo: i punti non dichiarati non sono contati."),
    "ricarica_stalli_dedicati": ("Stalli dedicati alla ricarica", "n", "Valori più alti = più posti per ricaricare.", "Mostra la capacità di adattamento della mobilità elettrica."),
    "ricarica_pun_punti": ("Punti di ricarica nella Piattaforma Unica Nazionale (PUN)", "n", "Valori più alti = più punti di ricarica ufficiali.", "È la fonte ufficiale italiana della ricarica elettrica."),
    "ricarica_pun_stazioni": ("Stazioni di ricarica nella PUN", "n", "Valori più alti = più stazioni.", "Mostra la distribuzione delle stazioni di ricarica ufficiali."),
    "ricarica_pun_potenza_kw": ("Potenza complessiva dei punti di ricarica PUN", "kW", "Valori più alti = ricarica più potente.", "Descrive la capacità della rete di ricarica."),
    "ricarica_pun_fuori_servizio": ("Punti di ricarica PUN fuori servizio", "n", "Valori più alti = più punti non disponibili.", "Riduce la capacità effettiva della mobilità elettrica."),
    "ricarica_n": ("Colonnine di ricarica (fonti combinate)", "n", "Valori più alti = più colonnine.", "La mobilità elettrica riduce calore e inquinanti locali dei motori termici."),
    "ricarica_n_km2": ("Densità di colonnine di ricarica", "n/km²", "Valori più alti = più capacità di adattamento della mobilità elettrica.", "Meno motori termici significa meno calore e inquinanti locali."),
    "ricarica_fonte": ("Origine dei dati di ricarica usati per la zona (OpenStreetMap o PUN)", "testo", "Non è un punteggio: indica da dove vengono i conteggi.", "Serve a capire quanto affidare ai conteggi di ricarica."),
    "verde_pct": ("Copertura arborea della zona", "%", "Valori più alti = più alberi.", "Gli alberi danno ombra ed evapotraspirazione, che riducono il calore."),
    "impermeabilizzazione_pct": ("Quota di superficie impermeabilizzata della zona", "%", "Valori più alti = più superfici artificiali.", "Asfalto e cemento accumulano calore e aumentano il rischio di allagamento."),
}


def _componi(t):
    return _d(*t)


def _costruisci():
    d = {}
    for k, t in _CLIMA.items():
        d[k] = _componi(t)
    for k, t in _ORARIE.items():
        d[k] = _componi(t)
    for k, t in _RISCHIO.items():
        d[k] = _componi(t)
    for k, t in _SAT.items():
        d[k] = _componi(t)
    for k, t in _EA.items():
        d[k] = _componi(t)
    for k, t in _TER.items():
        d[k] = _componi(t)
    for k, t in _MOB.items():
        d["mob_" + k] = _componi(t)
    return d


# ---------------------------------------------------------------------------------------------------- SPI, SPEI e FWI (sviluppo_fasi_bc)
def _siccita_fwi():
    d = {}
    for p, nome, x in (("SPI", "SPI", "la sola precipitazione"), ("SPEI", "SPEI", "la precipitazione meno l'evapotraspirazione")):
        for n in (1, 3, 6, 12):
            sc = "1 mese" if n == 1 else f"{n} mesi"
            d[f"{p}{n}_min"] = _d(f"Valore più basso dell'anno dello {nome} a {sc}: confronta {x} degli ultimi {n} mesi con quella normale del periodo di riferimento", "senza unità",
                                  "Valori più negativi = siccità più forte; sotto −1 è siccità almeno moderata.",
                                  "Mostra quanto è stato secco il momento peggiore dell'anno rispetto al clima di riferimento." if n <= 3 else
                                  "Con accumuli lunghi segnala la siccità che pesa su falde, serbatoi e vegetazione.")
            d[f"{p}{n}_mesi_secchi"] = _d(f"Numero di mesi dell'anno in cui lo {nome} a {sc} è pari o inferiore a −1, cioè con siccità almeno moderata", "mesi/anno",
                                          "Valori più alti = più mesi di siccità.", "Nel periodo di riferimento ci si aspetta circa 2 mesi all'anno: valori molto più alti indicano un clima che si sta seccando.")
    d["FFMC_max"] = _d("Valore massimo della stagione dell'umidità del combustibile più fine (lettiera e rametti) a mezzogiorno, dal Fire Weather Index canadese", "senza unità, 0-101",
                       "Valori più alti = combustibile fine più secco e più facile da accendere.", "Dice quanto è facile che un'ignizione si inneschi.")
    d["DMC_max"] = _d("Valore massimo della stagione dell'umidità dello strato di humus a media profondità, dal Fire Weather Index canadese", "senza unità",
                      "Valori più alti = humus più secco.", "Misura il combustibile che alimenta incendi più intensi dopo settimane asciutte.")
    d["DC_max"] = _d("Valore massimo della stagione del codice di siccità, che descrive lo strato profondo del suolo organico, dal Fire Weather Index canadese", "senza unità",
                     "Valori più alti = siccità più profonda e prolungata.", "Indica gli incendi di lunga durata che sono difficili da spegnere.")
    d["ISI_max"] = _d("Valore massimo della stagione dell'indice di propagazione iniziale, che combina l'umidità del combustibile fine con il vento", "senza unità",
                      "Valori più alti = fuoco che si diffonde più in fretta.", "Aiuta a capire la rapidità con cui un incendio può avanzare.")
    d["BUI_max"] = _d("Valore massimo della stagione dell'indice di accumulo, cioè quanto combustibile secco è disponibile (da DMC e DC)", "senza unità",
                      "Valori più alti = più combustibile disponibile.", "Dice quanta vegetazione e humus possono bruciare in un incendio.")
    d["FWI_max"] = _d("Valore massimo della stagione del Fire Weather Index canadese a mezzogiorno, che stima l'intensità attesa del fronte di fuoco", "senza unità",
                      "Valori più alti = pericolo di incendio maggiore.", "È l'indice usato in Europa dal sistema EFFIS per il pericolo di incendio boschivo.")
    d["FWI_giorni_alto"] = _d("Giorni della stagione con pericolo di incendio alto o superiore, cioè Fire Weather Index di almeno 21,3 a mezzogiorno", "giorni/anno",
                              "Valori più alti = più giorni con condizioni favorevoli agli incendi.", "Mostra per quanti giorni servono più attenzione, divieti e presidio.")
    d["FWI_giorni_molto_alto"] = _d("Giorni della stagione con pericolo di incendio molto alto o superiore, cioè Fire Weather Index di almeno 38,0 a mezzogiorno", "giorni/anno",
                                    "Valori più alti = più giorni con incendi potenzialmente molto intensi.", "Sono i giorni in cui un incendio è più difficile da controllare.")
    return d


def _costruisci_tutto():
    d = _costruisci()
    d.update(_siccita_fwi())
    return d


DESCRIZIONI = _costruisci_tutto()


def descrizione(chiave):
    """Descrizione di un indicatore (chiave dei dati) o None. Gestisce anche i conteggi orari h_<indice>[_<condizione>]_ge<soglia> e le classi UTCI orarie utci_h_*."""
    k = str(chiave)
    if k in DESCRIZIONI:
        return DESCRIZIONI[k]
    if k.startswith("utci_h_"):
        import edh_climate as E
        for lo, hi, nome in E.UTCI_CLASSES:
            if k == "utci_h_" + nome.replace(" ", "_"):
                if lo == float("-inf"):
                    r = f"UTCI sotto {hi:g} °C"
                elif hi == float("inf"):
                    r = f"UTCI da {lo:g} °C in su"
                else:
                    r = f"UTCI da {lo:g} a {hi:g} °C"
                return _d(f"Ore dell'anno in classe di stress termico «{nome}» ({r}); l'UTCI è la temperatura percepita da una persona all'ombra, da temperatura, vento, umidità e radiazione", "",
                          "Per le classi di caldo valori più alti = più ore di stress da caldo; per le classi di freddo e «nessuno stress» sono un termine di confronto.",
                          "La distribuzione delle ore tra le classi mostra come cambia lo stress termico, non solo i picchi.")
    m = _MAX.fullmatch(k)
    if m:
        body = m.group(1)
        for idx in sorted(_INDICI_ORARI, key=len, reverse=True):
            if body == idx or body.startswith(idx + "_"):
                rest = body[len(idx) + 1:]
                cond = _COND_TESTO.get(rest, rest.replace("_", " ")) if rest else ""
                cosa, perche = _INDICI_ORARI[idx]
                return _d(f"Valore massimo dell'anno per {cosa}{(' ' + cond) if cond else ''}", "°C",
                          "Valori più alti = picchi di caldo più intensi.", "Il massimo mostra l'intensità del picco, non quante ore restano sopra una soglia.")
    return _ore(k)


def tutte_le_chiavi():
    """Chiavi fisse con descrizione (senza i conteggi orari generati dal modello)."""
    return list(DESCRIZIONI)


def frasi(testo):
    """Numero di frasi di una descrizione (separate da punto e spazio o punto finale)."""
    return len([s for s in re.split(r"(?<=[a-z0-9\)\.°²])\.(?:\s+|$)", testo.strip()) if s.strip()])


def aggiungi(doc, chiave, dimensione=9.5):
    """Aggiunge sotto il titolo di una scheda la descrizione in linguaggio chiaro (se esiste); restituisce il paragrafo o None."""
    t = descrizione(chiave)
    if not t:
        return None
    from docx.shared import Pt
    p = doc.add_paragraph(t)
    for r in p.runs:
        r.font.size = Pt(dimensione)
    p.paragraph_format.space_after = Pt(3)
    return p


def nota(chiave):
    """Descrizione breve per tooltip o nota della mappa 7b (la prima frase con unita e la lettura), o stringa vuota."""
    t = descrizione(chiave)
    return t or ""


ETICHETTE_RISCHIO = {"H": "Pericolo da caldo H", "E": "Esposizione E", "V": "Vulnerabilità V", "R": "Rischio R",
                     "Z_densita_ab_km2": "Densità di popolazione (componente di E)", "Z_funzioni_sensibili": "Funzioni sensibili (componente di E)",
                     "Z_anziani_pct": "Quota di anziani (componente di V)", "Z_impermeabilizzazione_pct": "Impermeabilizzazione (componente di V)",
                     "Z_verde_pct": "Verde (componente di V)"}


def etichetta_rischio(chiave):
    """Etichetta italiana di una chiave del rischio (H, E, V, R, componenti Z_* e sotto-indici SI_*)."""
    if chiave in ETICHETTE_RISCHIO:
        return ETICHETTE_RISCHIO[chiave]
    if chiave == "SI_mobilita":
        return "Accessibilità e mobilità"
    if chiave.startswith("SI_"):
        import edh_rischio_sottoindici as M
        nome = chiave[3:]
        for dic in (M.SOTTOINDICI, M.DESCRITTIVI, M.INFO):
            if nome in dic:
                return dic[nome][0] if isinstance(dic[nome], tuple) else dic[nome]
    if chiave.startswith("mob_"):
        import edh_mobilita as MB
        return MB.nome_colonna(chiave) or chiave
    return chiave


def aggiungi_elenco(doc, chiavi, intestazione, dimensione=9):
    """Aggiunge un elenco «etichetta: descrizione» per le chiavi che hanno descrizione; restituisce il numero di voci scritte."""
    from docx.shared import Pt
    voci = [(k, descrizione(k)) for k in chiavi]
    voci = [(k, t) for k, t in voci if t]
    if not voci:
        return 0
    p = doc.add_paragraph(intestazione)
    for r in p.runs:
        r.font.size = Pt(dimensione)
        r.bold = True
    for k, t in voci:
        p = doc.add_paragraph()
        r1 = p.add_run(etichetta_rischio(k) + ": ")
        r1.bold = True
        r2 = p.add_run(t)
        r1.font.size = r2.font.size = Pt(dimensione)
        p.paragraph_format.space_after = Pt(2)
    return len(voci)
