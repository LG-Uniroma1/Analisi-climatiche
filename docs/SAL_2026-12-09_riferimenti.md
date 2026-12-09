# SAL 09/12/2026 - formule, riferimenti, normativa e premessa del report

## Fatto

- Registro bibliografico unico `edh_bibliografia.py` (53 voci di letteratura, 13 norme, 9 fonti dati e licenze), formato uniforme, DOI risolti con Crossref e pagine ufficiali raggiunte; strumento `tools/verifica_riferimenti.py` (`--scrivi` genera `docs/BIBLIOGRAFIA.md`).
- `edh_report_methods.py`: 30 gruppi e 105 formule, ciascuna con tag (riferimento, «scelta di progetto» o «definizione elementare»); nuovi gruppi opzionali Sentinel, mobilita e QDM, mostrati solo se la sezione corrispondente e nel report; il testo delle formule e riallineato al codice (elenco delle discrepanze in `docs/FORMULE.md`).
- Bibliografia del report in tre parti: letteratura [n], «Normativa europea e nazionale» [N1-N13], fonti dei dati e licenze [D1-D9].
- Premessa «quadro normativo e finalita del documento» (`edh_report_normativa.py`) dopo l'indice, sezione non numerata, con rimandi [N#] e [D#].
- `test_bibliografia.py` (aggiunto a `TEST_FILES`, sezione 14 del notebook).
- Codice: `edh_sentinel.py` (emissività da NDVI come in Sobrino et al. 2004; il verde da NDVI conserva le soglie di progetto 0,2 e 0,8), notebook solo per `TEST_FILES`.

## Normativa

Inclusa: Reg. (UE) 2021/1119; COM(2021) 82; Reg. (UE) 2020/852; Reg. delegato (UE) 2021/2139 (appendice A); Circolare RGS n. 22 del 14/5/2024 (Guida DNSH); Dir. (UE) 2024/1275; Dir. (UE) 2019/1024 e D.Lgs. 200/2021; Reg. (UE) 2021/696 (art. 53); Reg. delegato (UE) n. 1159/2013; PNACC (DM MASE n. 434 del 21/12/2023); linee di indirizzo del Ministero della Salute; L. 205/2017 art. 1 commi 227-237 (Censimento permanente).

Esclusa: Dir. 2007/2/CE INSPIRE e D.Lgs. 32/2010 (il software non produce metadati o servizi INSPIRE); D.Lgs. 36/2023 (il report non e uno strumento di appalto); ESRS E1 / Reg. delegato (UE) 2023/2772 (non verificato, non usato).

## Provato e non provato

- Provato in sandbox: test sintetici, DOI e pagine raggiunti con rete il 09/12/2026, EUR-Lex risponde 202 ai client automatici (estremi letti da fonti ufficiali con browser/lettura pagina), testo dei documenti Word costruiti dai test.
- Non provato: Colab; dati EDH reali; testi ISO 7243 e ISO 7726 (a pagamento); Spencer 1971, Sonntag 1990 e Huglin 1978 senza link; licenza PUN non riletta; licenze dati EDH/DestinE/ERA5 non incluse tra le fonti dati.
- Premessa: sintesi prudente delle norme, non e un parere giuridico.
