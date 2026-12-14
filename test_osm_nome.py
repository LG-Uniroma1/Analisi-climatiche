# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_osm_nome e ripiego «ricerca per nome su OpenStreetMap» di edh_salute: risposte Overpass simulate (nessuna rete).
Casi: abbinamento corretto, ambiguo, lontano, comune diverso; nodo e area della stessa struttura; cache, specchi e limite d'area; ordine di localizzazione
(coordinate manuali, indirizzo, Overture, OSM per nome); posizioni duplicate con indirizzi diversi; report e mappe («da verificare»)."""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_osm_nome as ON
import edh_salute as S

ROMA = "058091"
M_LAT = 1 / 111195.0           # gradi di latitudine per metro


def _el(i, nome, lat, lon, tipo="node", **tags):
    t = {"amenity": "hospital", "name": nome}
    t.update({k.replace("_", ":"): v for k, v in tags.items()})
    e = {"type": tipo, "id": i, "tags": t}
    if tipo == "node":
        e.update(lat=lat, lon=lon)
    else:
        e["center"] = {"lat": lat, "lon": lon}
    return e


def _osm(*els):
    return ON.parse({"elements": list(els)})


def _riga(nome, lat=np.nan, lon=np.nan, comune="ROMA", cap="00191"):
    return pd.DataFrame([{"nome": nome, "comune": comune, "cap": cap, "lat_rif": lat, "lon_rif": lon}])


def test_normalizza_nome():
    assert ON.normalizza_nome("I.D.I. - FONDAZIONE LUIGI MARIA MONTI") == "idi luigi maria monti"
    assert ON.normalizza_nome("CASA DI CURA VILLA DEL ROSARIO") == "villa rosario"
    assert ON.normalizza_nome("Ospedale Sandro Pertini S.p.A.") == "sandro pertini"
    assert ON.normalizza_nome("Policlinico Gemelli srl") == "gemelli"
    assert ON.normalizza_nome("Casa di Cura Città di Roma") == "citta roma"
    assert ON.somiglianza("CASA DI CURA VILLA DEL ROSARIO", "Villa del Rosario") == 100.0
    # una sola parola in comune: niente 100 per i nomi contenuti nell'altro
    assert ON.somiglianza("CASA DI CURA VILLA DEL ROSARIO", "Villa") < 85
    assert ON.somiglianza("I.D.I. - FONDAZIONE LUIGI MARIA MONTI", "IDI") < 85
    assert ON.somiglianza("I.D.I. - FONDAZIONE LUIGI MARIA MONTI", "Istituto Dermopatico dell'Immacolata - Fondazione Luigi Maria Monti") >= 85
    assert ON.somiglianza("CASA DI CURA VILLA DEL ROSARIO", "Casa di cura Villa Fulvia") < 85


def test_difflib_equivale_a_token_set():
    assert ON._token_set_ratio_difflib("villa rosario", "villa rosario roma") == 100.0
    assert ON._token_set_ratio_difflib("a b", "c d") < 50


def test_query_e_parse():
    q = ON.query((41.8, 12.4, 41.9, 12.5))
    assert 'nwr["amenity"~"^(hospital|clinic)$"](41.8,12.4,41.9,12.5)' in q
    assert 'nwr["healthcare"~"^(hospital|clinic|centre)$"](41.8,12.4,41.9,12.5)' in q and q.endswith("out center tags;")
    d = _osm(_el(1, "Villa del Rosario", 41.95, 12.48), _el(2, "Villa del Rosario", 41.9501, 12.4801, tipo="way", addr_city="Roma"),
             {"type": "node", "id": 3, "lat": 41.9, "lon": 12.5, "tags": {"amenity": "clinic"}})       # senza nome: scartato
    assert list(d["osm_id"]) == ["node/1", "way/2"] and d["citta"].iloc[1] == "Roma" and d["lat"].iloc[1] == 41.9501


def test_abbinamento_corretto_e_stesso_luogo():
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48), _el(2, "Casa di Cura Villa del Rosario", 41.95 + 60 * M_LAT, 12.48, tipo="way"),
               _el(3, "Villa Fulvia", 41.85, 12.55))
    e = ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO"), osm).iloc[0]
    assert e["esito"] == "abbinato" and e["osm_id"] in ("node/1", "way/2") and e["sim"] == 100.0   # nodo e area a 60 m: stesso luogo, non ambiguo


def test_abbinamento_ambiguo():
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48), _el(2, "Villa del Rosario", 41.87, 12.52))     # due luoghi distinti a circa 9 km
    e = ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO"), osm).iloc[0]
    assert e["esito"] == "ambiguo" and pd.isna(e["osm_id"]) and "distacco" in e["motivo"]
    # con distacco nullo si prende comunque il migliore (parametro configurabile)
    assert ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO"), osm, distacco=0).iloc[0]["esito"] == "ambiguo"   # pari merito: ancora ambiguo
    osm2 = _osm(_el(1, "Villa del Rosario", 41.95, 12.48), _el(2, "Villa Rosaria Clinic", 41.87, 12.52))
    assert ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO"), osm2).iloc[0]["esito"] == "abbinato"


def test_abbinamento_lontano_dalla_via():
    osm = _osm(_el(1, "Villa del Rosario", 41.95 + 2000 * M_LAT, 12.48))
    e = ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO", 41.95, 12.48), osm).iloc[0]
    assert e["esito"] == "lontano" and "500 m" in e["motivo"]
    e2 = ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO", 41.95, 12.48), osm, distanza_max_m=3000).iloc[0]
    assert e2["esito"] == "abbinato" and 1900 < e2["dist_m"] < 2100


def test_abbinamento_comune_diverso_e_cap():
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48, addr_city="Fiumicino"))
    assert ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO"), osm).iloc[0]["esito"] == "comune_diverso"
    osm2 = _osm(_el(1, "Villa del Rosario", 41.95, 12.48, addr_city="Roma", addr_postcode="00100"))
    assert ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO", cap="00191"), osm2).iloc[0]["esito"] == "comune_diverso"
    osm3 = _osm(_el(1, "Villa del Rosario", 41.95, 12.48, addr_city="Roma", addr_postcode="00191"))
    assert ON.abbina(_riga("CASA DI CURA VILLA DEL ROSARIO", cap="00191"), osm3).iloc[0]["esito"] == "abbinato"


def test_elemento_usato_una_volta():
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48))
    righe = pd.concat([_riga("CASA DI CURA VILLA DEL ROSARIO"), _riga("VILLA DEL ROSARIO")], ignore_index=True)
    e = ON.abbina(righe, osm)
    assert list(e["esito"]) == ["abbinato", "ambiguo"]


class _Risp:
    def __init__(self, code, data=None):
        self.status_code, self._d = code, data

    def json(self):
        if self._d is None:
            raise ValueError("html")
        return self._d


class _Sess:
    def __init__(self, risposte):
        self.risposte, self.chiamate = list(risposte), []

    def post(self, url, data=None, timeout=None):
        self.chiamate.append((url, data["data"]))
        return self.risposte.pop(0)


def _zone():
    return gpd.GeoDataFrame({"zone_id": [1]}, geometry=[box(12.47, 41.94, 12.49, 41.96)], crs=4326)


def test_scarica_specchi_e_cache(tmp_path):
    data = {"elements": [_el(1, "Villa del Rosario", 41.95, 12.48)], "osm3s": {"timestamp_osm_base": "2026-12-01T00:00:00Z"}}
    s = _Sess([_Risp(502), _Risp(200, None), _Risp(200, data)])        # 502 dal primo, HTML dal secondo, poi JSON dal primo al secondo tentativo
    df, info = ON.scarica(_zone(), cache_dir=tmp_path, urls=("https://a/api", "https://b/api"), session=s, pause=0.0)
    assert len(df) == 1 and info["url"] == "https://a/api" and not info["da_cache"] and len(s.chiamate) == 3
    assert "out center tags" in s.chiamate[0][1]
    s2 = _Sess([])
    df2, info2 = ON.scarica(_zone(), cache_dir=tmp_path, urls=("https://a/api",), session=s2)
    assert len(df2) == 1 and info2["da_cache"] and s2.chiamate == []
    assert list((tmp_path / "servizi" / "overpass").glob("overpass_*.json"))


def test_scarica_riquadro_grande_non_e_rifiutato_ma_diviso_in_tessere(tmp_path):
    grande = gpd.GeoDataFrame({"zone_id": [1]}, geometry=[box(12.0, 41.5, 13.0, 42.5)], crs=4326)
    s = _Sess([_Risp(200, {"elements": []})] * 200)
    df, info = ON.scarica(grande, cache_dir=tmp_path, session=s, pause=0.0, max_area_km2=1000, max_tessere=2, pausa_tessere=0.0)
    assert len(s.chiamate) == 2 and info["tessere"]["parziale"] and len(info["tessere"]["tessere_mancanti"]) > 0 and len(df) == 0


# ---------------------------------------------------------------- integrazione con edh_salute
def _xlsx(tmp_path):
    righe = [("1", "CASA DI CURA VILLA DEL ROSARIO", "VIA FLAMINIA VECCHIA 499", "00191"),
             ("2", "I.D.I. - FONDAZIONE LUIGI MARIA MONTI", "VIA MONTI DI CRETA 104", "00167"),
             ("3", "OSPEDALE SAN CARLO DI NANCY", "VIA AURELIA 275", "00165"),
             ("4", "CASA DI CURA ALFA", "VIA BETA 1", "00100"),
             ("5", "CASA DI CURA GAMMA", "VIA DELTA 9", "00100")]
    d = pd.DataFrame({"Codice struttura": [r[0] for r in righe], "Denominazione struttura": [r[1] for r in righe], "Indirizzo": [r[2] for r in righe],
                      "CAP": [r[3] for r in righe], "Comune": "ROMA", "Codice Comune": ROMA, "Sigla provincia": "RM", "Descrizione tipo struttura": "t"})
    p = tmp_path / "r.xlsx"
    d.to_excel(p, index=False, startrow=1)
    return p


def _geo(q):
    if "275" in q:
        return [{"lat": 41.90, "lon": 12.45}]
    if q.startswith("VIA DELTA,"):                                               # GAMMA: trovata solo con la via (posizione parziale)
        return [{"lat": 41.92, "lon": 12.46}]
    return []


def test_ospedali_ufficiali_ripiego_osm(tmp_path):
    p = _xlsx(tmp_path)
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48),                                  # abbinato per nome
               _el(2, "IDI", 41.89, 12.40),                                                # sola sigla: non basta
               _el(3, "Casa di cura Gamma", 41.92 + 200 * M_LAT, 12.46),                   # vicino alla via: abbinato
               _el(4, "Casa di cura Alfa", 41.88, 12.50, addr_city="Fiumicino"))           # altro comune
    gdf, st = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, osm_strutture=osm, oggi="2026-12-12",
                                   coordinate_manuali={"3": (41.901, 12.451)})
    assert st["stato"] == "ok"
    met = dict(zip(gdf["nome"], gdf["metodo_localizzazione"]))
    assert met == {"OSPEDALE SAN CARLO DI NANCY": "manuale", "CASA DI CURA VILLA DEL ROSARIO": "osm_nome", "CASA DI CURA GAMMA": "osm_nome"}
    dv = dict(zip(gdf["nome"], gdf["da_verificare"]))
    assert dv["CASA DI CURA VILLA DEL ROSARIO"] and dv["CASA DI CURA GAMMA"] and not dv["OSPEDALE SAN CARLO DI NANCY"]
    r = gdf[gdf["nome"] == "OSPEDALE SAN CARLO DI NANCY"].geometry.iloc[0]
    assert (r.y, r.x) == (41.901, 12.451)                                                   # coordinate manuali prima di tutto
    assert "da verificare" in gdf[gdf["nome"] == "CASA DI CURA GAMMA"]["fonte_dato"].iloc[0]
    o = st["osm_per_nome"]
    assert o["stato"] == "ok" and o["n_cercate"] == 4 and o["n_abbinate"] == 2
    assert {d["nome"]: d["esito"] for d in o["non_abbinate"]} == {"I.D.I. - FONDAZIONE LUIGI MARIA MONTI": "non_trovato", "CASA DI CURA ALFA": "comune_diverso"}
    assert st["non_localizzate"] == ["CASA DI CURA ALFA", "I.D.I. - FONDAZIONE LUIGI MARIA MONTI"]
    assert {d["nome"] for d in st["localizzate_per_nome_osm"]} == {"CASA DI CURA VILLA DEL ROSARIO", "CASA DI CURA GAMMA"}
    assert st["metodi_localizzazione"] == {"osm_nome": 2, "manuale": 1}
    assert any("da verificare" in n for n in st["note"])
    # senza ripiego: le stesse righe restano non localizzate (e GAMMA con la sola via)
    g0, s0 = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, osm_strutture=osm, osm_nome=False, oggi="2026-12-12")
    assert "osm_nome" not in set(g0["metodo_localizzazione"]) and len(s0["non_localizzate"]) == 3


def test_ripiego_osm_overture_ha_la_precedenza(tmp_path):
    p = _xlsx(tmp_path)
    ov = gpd.GeoDataFrame({"categoria": ["ospedale"], "nome": ["Casa di Cura Villa del Rosario"], "overture_id": ["ov1"]},
                          geometry=[Point(12.481, 41.951)], crs=4326)
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48))
    gdf, st = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, overture=ov, osm_strutture=osm)
    r = gdf[gdf["nome"] == "CASA DI CURA VILLA DEL ROSARIO"].iloc[0]
    assert r["metodo_localizzazione"] == "overture" and not r["da_verificare"]


def test_ripiego_osm_posizione_duplicata_esclusa(tmp_path):
    p = _xlsx(tmp_path)
    # l'elemento OSM di ALFA cade a 10 m da SAN CARLO (indirizzo diverso): posizione sospetta, esclusa come le altre
    osm = _osm(_el(4, "Casa di cura Alfa", 41.90 + 10 * M_LAT, 12.45))
    gdf, st = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, osm_strutture=osm)
    assert "CASA DI CURA ALFA" in st["geo_sospette"] and "CASA DI CURA ALFA" not in set(gdf["nome"])
    g2, _ = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, osm_strutture=osm, include_sospette=True)
    assert bool(g2.loc[g2["nome"] == "CASA DI CURA ALFA", "geo_sospetta"].iloc[0])


def test_ripiego_osm_senza_zone_e_errore_overpass(tmp_path):
    p = _xlsx(tmp_path)
    _, st = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo)                 # niente zone e niente osm_strutture: nessuna rete, stato errore dichiarato
    assert st["osm_per_nome"]["stato"] == "errore" and "zone" in st["osm_per_nome"]["note"][0]
    _, st2 = S.ospedali_ufficiali(ROMA, zones=_zone(), path=p, geocoder=_geo,
                                  osm_kwargs=dict(session=_Sess([_Risp(503)]), urls=("https://a/api",), retries=1, cache_dir=tmp_path))
    assert st2["osm_per_nome"]["stato"] == "errore" and "Overpass" in st2["osm_per_nome"]["note"][0]


def test_report_e_mappe_da_verificare(tmp_path):
    import matplotlib
    import edh_mappe_esposizione as ME
    import edh_mappe_punti as MP
    import edh_report_sections as RS
    import edh_figure as F
    p = _xlsx(tmp_path)
    osm = _osm(_el(1, "Villa del Rosario", 41.95, 12.48))
    gdf, st = S.ospedali_ufficiali(ROMA, path=p, geocoder=_geo, osm_strutture=osm)
    righe = RS.ospedali_localizzazione_lines({"ospedali_ministero": st})
    testo = " ".join(righe)
    assert "Da verificare" in testo and "CASA DI CURA VILLA DEL ROSARIO" in testo and "I.D.I. - FONDAZIONE LUIGI MARIA MONTI" in testo
    assert "nome su OpenStreetMap 1" in testo
    pf = ME.punti_funzioni(gdf)
    assert pf["da_verificare"].sum() == 1
    saved = matplotlib.rcParams.copy()
    try:
        out = MP.png_categoria(pf, None, "Ospedali", "#d62728", tmp_path / "o.png", basemap=False)
        m = F.leggi_meta(out)
        assert m["punti_da_verificare"] == 1 and any("da verificare" in v for v in m["voci"])
    finally:
        matplotlib.rcParams.update(saved)
        import matplotlib.pyplot as plt
        plt.close("all")


@pytest.mark.parametrize("modifica,messaggio", [
    ({"OSM_NOME_SOGLIA": 0}, "OSM_NOME_SOGLIA"),
    ({"OSM_NOME_DISTANZA_M": -1}, "OSM_NOME_DISTANZA_M"),
    ({"OSM_NOME_DISTACCO": -1}, "OSM_NOME_DISTACCO"),
    ({"OSPEDALI_OSM_NOME": "si"}, "OSPEDALI_OSM_NOME"),
    ({"COORDINATE_MANUALI_OSPEDALI": {"120118": (41.9,)}}, "COORDINATE_MANUALI_OSPEDALI"),
])
def test_avanzate_5b_controlla_i_parametri_del_ripiego(modifica, messaggio):
    import edh_config as CFG
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate", "USER_AGENT": "edh-test (nome.cognome@ente.it)"}
    CFG.completa(ns)
    ns.update(modifica)
    with pytest.raises(ValueError, match="Avanzate – sezione 5b") as e:
        CFG.applica(ns, "5b", mostra=False)
    assert messaggio in str(e.value)
    ns2 = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate", "USER_AGENT": "edh-test (nome.cognome@ente.it)"}
    CFG.completa(ns2)
    assert ns2["OSPEDALI_OSM_NOME"] is True and ns2["OSM_NOME_SOGLIA"] == 85 and ns2["COORDINATE_MANUALI_OSPEDALI"] == {}
    CFG.applica(ns2, "5b", mostra=False)                 # i predefiniti passano
