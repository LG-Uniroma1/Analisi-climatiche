# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Premessa del report Word: quadro normativo e finalita del documento (circa mezza pagina-una pagina), prima della sezione 1.

Il testo e fisso (nessun modello linguistico) e rimanda alla parte «Normativa europea e nazionale» della sezione Riferimenti con etichette [N1...] e [D1...]
(edh_bibliografia). Ogni voce di normativa e delle fonti dati e citata almeno una volta qui: test_bibliografia.py lo verifica. Non e un parere giuridico:
le norme sono sintetizzate in modo prudente e ogni affermazione e riferita a un documento verificato il 09/12/2026 (vedi docs/BIBLIOGRAFIA.md).
"""
from docx.shared import Pt
import edh_bibliografia as B

TITOLO = "Premessa: quadro normativo e finalità del documento"


def paragrafi():
    """Elenco di (stile, testo): stile 'p' paragrafo, 'b' elenco puntato, 'n' nota in corsivo piccolo."""
    N = B.numerazione([])
    c = lambda *k: "[" + ", ".join(N[x] for x in k) + "]"
    return [
        ("p", "Perché servono elementi per l'adattamento. La Normativa europea sul clima fissa l'obiettivo vincolante della neutralità climatica e chiede progressi continui nella capacità di adattamento, nella resilienza e nella riduzione della vulnerabilità "
              f"{c('n_clima')}; la strategia dell'UE di adattamento ne traduce l'indirizzo in azioni {c('n_adatt')}. Per gli investimenti, il regolamento sulla Tassonomia e il principio di non arrecare un danno significativo (DNSH) {c('n_tass')} "
              "rimandano, per l'adattamento, ai criteri generici dell'appendice A del regolamento delegato (UE) 2021/2139, che richiedono un esame dei pericoli fisici legati al clima, la valutazione del rischio climatico e della vulnerabilità "
              f"e, se necessario, soluzioni di adattamento fondate su proiezioni climatiche {c('n_tass_del')}; la stessa appendice elenca i pericoli cronici e acuti (temperatura, vento, acqua, massa solida) da esaminare {c('n_tass_app')}. In Italia la Guida operativa DNSH della Ragioneria generale dello Stato, riferita al PNRR, recepisce questo impianto {c('n_dnsh')}; "
              f"il Piano nazionale di adattamento ai cambiamenti climatici (PNACC), approvato con decreto n. 434 del 21 dicembre 2023, definisce il quadro nazionale dell'adattamento {c('n_pnacc')} e raccoglie nell'Allegato IV la banca dati delle azioni, con codici, settori e tipi di misura {c('n_pnacc_az')}; per gli effetti del caldo sulla salute il Ministero della Salute pubblica il piano nazionale di prevenzione e le linee di indirizzo {c('n_salute')}. "
              f"La direttiva sulla prestazione energetica nell'edilizia considera il clima e l'adattamento nelle misure sugli edifici {c('n_epbd')}."),
        ("p", "Come risponde il documento. Il report raccoglie gli elementi per l'adattamento del progetto seguendo i tre passi dell'appendice A: esame dei pericoli (con la tabella dei pericoli dell'elenco UE coperti, parzialmente coperti e non coperti), "
              "valutazione del rischio e della vulnerabilità (le criticità per l'adattamento per zona) e prima valutazione delle soluzioni (famiglie d'intervento con i codici delle azioni del PNACC, indicazioni orientative e non progettuali). "
              "Il metodo è lo schema del rischio dell'IPCC (rischio = pericolo × esposizione × vulnerabilità), usato come strumento di screening quantitativo a scala di zona, costruito con le componenti del rischio climatico: "
              "il pericolo climatico storico e futuro (indicatori di temperatura, precipitazione, comfort termico, siccità e aridità, con differenza futuro-storico), l'esposizione (popolazione e funzioni sensibili), "
              "la vulnerabilità (età, suolo, verde, capacità di adattamento), i sotto-indici per pericolo e il rischio complessivo, l'accessibilità e la mobilità (offerta di trasporto pubblico, taxi e ricarica) "
              "e le osservazioni satellitari (indice di vegetazione e temperatura superficiale da Sentinel-2, Landsat e Sentinel-3). Formule, riferimenti bibliografici e limiti sono nelle appendici; "
              "dove una formula è una scelta del progetto senza fonte, il testo lo dichiara."),
        ("p", f"Dati e licenze. I dati aperti sono riutilizzati secondo la direttiva sull'apertura dei dati {c('n_psi')} e il D.Lgs. 200/2021 {c('n_dlgs200')}; i dati Copernicus seguono la politica dei dati libera e aperta del regolamento sul programma spaziale {c('n_spazio')} "
              f"e le condizioni di licenza del regolamento delegato (UE) n. 1159/2013 {c('n_gmes')}; i dati censuari ISTAT discendono dal Censimento permanente {c('n_censimento')}. "
              f"Attribuzioni: OpenStreetMap con licenza ODbL {c('d_osm', 'd_odbl')}, ISTAT con licenza CC BY 4.0 {c('d_istat', 'd_ccby')}, dati Sentinel {c('d_copernicus', 'd_cdse')}, impermeabilizzazione Copernicus HRL tramite API CLMS {c('d_clms')}, copertura erbacea e corpi idrici Copernicus (HER e High Resolution Water Layer) {c('d_clms_policy')}, quota costruita per l'emissività dalla densità di impermeabilizzazione Copernicus HRL 2024 {c('d_clms_imd')}, dal consumo di suolo ISPRA/SNPA 2024 con licenza CC BY 4.0 {c('d_ispra_consumo')} e, come ripiego, dalle classi di copertura del suolo ESA WorldCover {c('d_worldcover')}, terreno TINITALY 1.1 dell'INGV con licenza CC BY 4.0 {c('d_tinitaly', 'tarquini2007', 'tarquini2012', 'favalli2017')} e, come ripiego, Copernicus DEM {c('d_copdem')}, Landsat {c('d_landsat')}, radiazione solare CAMS (se usata) {c('d_cams', 'd_cams_licenza')}, sfondi cartografici Esri {c('d_esri')}, punti di ricarica PUN {c('d_pun')}, "
              f"dati climatici Climate DT di Destination Earth tramite Earth Data Hub {c('d_destine', 'd_edh')}, rianalisi ERA5 per la validazione {c('d_era5')}, "
              f"altezze degli edifici GlobalBuildingAtlas {c('d_gba')}, luoghi Overture Maps {c('d_overture')} (release scelta dal catalogo STAC {c('d_overture_stac')}), elenco degli ospedali del Ministero della Salute {c('d_salute')}."),
        ("p", "Limiti. Il documento è uno screening comparativo: usa un solo modello e uno scenario, celle di circa 5 km, indici di sintesi con pesi preimpostati non calibrati e osservazioni satellitari non omogenee con il modello. "
              "Non sostituisce la valutazione del rischio climatico e della vulnerabilità richiesta dalle norme citate, che richiede analisi specialistiche sul sito e sull'attività, non costituisce dichiarazione di conformità alla Tassonomia o al principio DNSH "
              "né parere legale. L'elenco completo delle norme, con estremi e collegamenti ufficiali, è nella sezione Riferimenti, parte «Normativa europea e nazionale»."),
    ]


def citazioni_usate():
    """Etichette citate nel testo della premessa (per i test)."""
    import re
    return set(re.findall(r"\b([ND]\d+)\b", " ".join(t for _, t in paragrafi())))


def add_premessa(doc):
    """Aggiunge la premessa dopo l'indice: titolo di livello 1 non numerato (la numerazione dinamica delle sezioni non cambia)."""
    doc.add_heading(TITOLO, 1)
    for stile, t in paragrafi():
        p = doc.add_paragraph()
        titolo, _, resto = t.partition(". ")
        r = p.add_run(titolo + ". "); r.bold = True; r.font.size = Pt(10)
        r2 = p.add_run(resto); r2.font.size = Pt(10)
        p.paragraph_format.space_after = Pt(6)
    doc.add_page_break()
