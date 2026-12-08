"""Test di edh_mobilita con dati sintetici e valori calcolati a mano (nessuna rete)."""
import math
import re
import zipfile

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_mobilita as M

LAT0, LON0 = 41.900, 12.500
DLAT = 0.009                       # ~1,0008 km
DLON = 0.01208                     # ~1,0 km a 41,9 gradi nord


def zona(zid, i=0, j=0):
    return {"zone_id": zid, "geometry": box(LON0 + j * DLON, LAT0 + i * DLAT, LON0 + (j + 1) * DLON, LAT0 + (i + 1) * DLAT)}


@pytest.fixture
def zone2():
    return gpd.GeoDataFrame([zona("A", 0, 0), zona("B", 0, 1)], crs=4326)


def centro(i=0, j=0, dx_m=0.0, dy_m=0.0):
    return (LON0 + (j + 0.5) * DLON + dx_m / 1000 * DLON, LAT0 + (i + 0.5) * DLAT + dy_m / 1000 * DLAT / 1.0008)


def nodo(i, tags, pos):
    lon, lat = pos
    return {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": tags}


def via(i, tags, p0, p1):
    return {"type": "way", "id": i, "tags": tags, "geometry": [{"lat": p0[1], "lon": p0[0]}, {"lat": p1[1], "lon": p1[0]}]}


# ---------------------------------------------------------------- tag
def test_num_mai_zero_per_dato_mancante():
    assert M._num("12") == 12.0 and M._num("3,5") == 3.5
    for x in (None, "", "yes", "12;8", "circa 10"):
        assert math.isnan(M._num(x))
    assert M._somma_socket({"socket:type2": "2", "socket:chademo": "1", "socket:type2:output": "22 kW"}) == 3.0
    assert math.isnan(M._somma_socket({"socket:type2": "yes"}))


@pytest.mark.parametrize("tags,modo", [
    ({"highway": "bus_stop"}, "bus"), ({"railway": "tram_stop"}, "tram"), ({"railway": "subway_entrance"}, "metro"),
    ({"railway": "station"}, "ferrovia"), ({"railway": "station", "station": "subway"}, "metro"), ({"railway": "halt"}, "ferrovia"),
    ({"public_transport": "platform", "bus": "yes"}, "bus"), ({"public_transport": "platform", "tram": "yes"}, "tram"),
    ({"public_transport": "platform"}, None), ({"amenity": "bench"}, None)])
def test_modo_fermata(tags, modo):
    assert M.modo_fermata(tags) == modo


def test_classificazione():
    c = M.classifica_elemento
    assert c({"amenity": "charging_station"}) == "ricarica_osm"
    assert c({"amenity": "charging_station", "motorcar": "no"}) is None
    assert c({"amenity": "parking_space", "parking_space": "charging"}) == "stallo_ricarica"
    assert c({"amenity": "parking"}) == "parcheggio" and c({"amenity": "parking_space"}) == "stallo" and c({"amenity": "taxi"}) == "taxi"
    assert c({"highway": "bus_stop"}) == "tpl_bus" and c({"shop": "bakery"}) is None


# ---------------------------------------------------------------- parse
def test_parse_punti_capacity_non_nota_e_nan():
    el = [nodo(1, {"amenity": "parking", "capacity": "100"}, centro()), nodo(2, {"amenity": "parking"}, centro(dx_m=50)),
          nodo(3, {"amenity": "charging_station", "socket:type2": "2", "socket:chademo": "1"}, centro(dx_m=100)),
          nodo(4, {"amenity": "parking_space", "parking_space": "charging"}, centro(dx_m=150)),
          {"type": "way", "id": 5, "tags": {"amenity": "taxi", "capacity": "3"}, "center": {"lat": LAT0 + 0.004, "lon": LON0 + 0.006}},
          {"type": "way", "id": 6, "tags": {"amenity": "taxi"}}]            # senza coordinate: scartato
    g = M.parse_punti(el).set_index("osm_id")
    assert len(g) == 5 and g.loc["n1", "capacity"] == 100 and math.isnan(g.loc["n2", "capacity"])
    assert g.loc["n3", "capacity"] == 3 and g.loc["n4", "capacity"] == 1 and g.loc["w5", "capacity"] == 3
    assert len(M.parse_punti([])) == 0 and len(M.parse_strade([])) == 0


# ---------------------------------------------------------------- indicatori
def test_strade_km_per_gruppo_e_densita(zone2):
    x = LON0 + 0.5 * DLON
    el = [via(1, {"highway": "residential"}, (x, LAT0), (x, LAT0 + DLAT)),                       # 1,0008 km tutta in A
          via(2, {"highway": "primary"}, (LON0, LAT0 + 0.5 * DLAT), (LON0 + 2 * DLON, LAT0 + 0.5 * DLAT)),   # attraversa A e B: ~1 km in ciascuna
          via(3, {"highway": "cycleway"}, (x, LAT0), (x, LAT0 + DLAT / 2)),
          via(4, {"highway": "footway"}, (x, LAT0), (x, LAT0 + DLAT))]                         # footway non fa parte delle classi
    s = M.parse_strade(el)
    assert set(s["classe"]) == {"residential", "primary", "cycleway"}
    t = M.indicatori_zone(zone2, strade=s)
    assert t.loc["A", "strade_locali_km"] == pytest.approx(1.0008, rel=0.01)
    assert t.loc["A", "strade_principali_km"] == pytest.approx(1.0, rel=0.02) and t.loc["B", "strade_principali_km"] == pytest.approx(1.0, rel=0.02)
    assert t.loc["A", "strade_ciclopedonali_km"] == pytest.approx(0.5, rel=0.02)
    assert t.loc["B", "strade_locali_km"] == 0.0
    assert t.loc["A", "strade_km"] == pytest.approx(2.5, rel=0.02)
    assert t.loc["A", "strade_km_km2"] == pytest.approx(2.0, rel=0.03)          # (1,0 + 1,0) km su ~1 km2: senza la ciclabile
    assert t["tpl_fermate_n"].isna().all() and t["taxi_n"].isna().all()           # punti non interrogati: NaN, non 0


def test_fermate_dedupe_e_copertura_a_mano(zone2):
    c = centro()
    uno = M.parse_punti([nodo(1, {"highway": "bus_stop"}, c)])
    t = M.indicatori_zone(zone2, punti=uno)
    # cerchio di 300 m al centro del quadrato di ~1 km: pi*0,09 = 0,2827 km2; di 500 m: pi*0,25 = 0,7854 km2 (tocca i lati)
    assert t.loc["A", "tpl_cop300_pct"] == pytest.approx(28.3, abs=0.8)
    assert t.loc["A", "tpl_cop500_pct"] == pytest.approx(78.5, abs=1.5)
    assert t.loc["A", "tpl_dist_centroide_m"] < 5 and t.loc["A", "tpl_fermate_n"] == 1 and t.loc["B", "tpl_fermate_n"] == 0
    assert t.loc["B", "tpl_cop300_pct"] == 0 and t.loc["B", "tpl_cop500_pct"] < 1          # la fermata e a 500 m dal bordo: B resta scoperta (non e un dato mancante)
    # duplicati (palina e piattaforma a 10 m) e fermata distinta a 400 m
    tre = M.parse_punti([nodo(1, {"highway": "bus_stop"}, c), nodo(2, {"public_transport": "platform", "bus": "yes"}, centro(dy_m=10)),
                         nodo(3, {"highway": "bus_stop"}, centro(dx_m=400)), nodo(4, {"railway": "tram_stop"}, centro(dx_m=-200))])
    t3 = M.indicatori_zone(zone2, punti=tre)
    assert t3.loc["A", "tpl_bus_n"] == 2 and t3.loc["A", "tpl_tram_n"] == 1 and t3.loc["A", "tpl_fermate_n"] == 3
    assert t3.loc["A", "tpl_fermate_km2"] == pytest.approx(3.0, rel=0.02)


def test_zero_dopo_richiesta_riuscita_e_nan_se_non_interrogato(zone2):
    vuoto = M.parse_punti([])
    t = M.indicatori_zone(zone2, punti=vuoto)
    assert (t["tpl_fermate_n"] == 0).all() and (t["taxi_n"] == 0).all() and (t["ricarica_osm_n"] == 0).all()
    assert (t["sosta_stalli_noti"] == 0).all()                    # nessun parcheggio mappato: 0 posti noti
    assert t["taxi_posti_noti"].isna().all() and t["ricarica_osm_capacity_nota"].isna().all()   # senza strutture i posti non sono definiti
    t2 = M.indicatori_zone(zone2, punti=vuoto, osm_ok=False)       # tessere mancanti: gli zeri non sono affidabili
    assert t2["tpl_fermate_n"].isna().all() and t2["taxi_n"].isna().all() and t2["tpl_cop300_pct"].isna().all()
    t3 = M.indicatori_zone(zone2)
    assert t3.drop(columns=["area_km2", "ricarica_fonte"]).isna().all().all()
    assert t3["area_km2"].between(0.95, 1.05).all()


def test_sosta_minimo_noto(zone2):
    el = [nodo(1, {"amenity": "parking", "capacity": "100"}, centro()), nodo(2, {"amenity": "parking", "capacity": "50"}, centro(dx_m=100)),
          nodo(3, {"amenity": "parking"}, centro(dx_m=200)), nodo(4, {"amenity": "parking", "capacity": "30", "access": "private"}, centro(dx_m=250)),
          nodo(5, {"amenity": "parking"}, centro(j=1)), nodo(6, {"amenity": "parking_space"}, centro(dy_m=50)), nodo(7, {"amenity": "parking_space"}, centro(dy_m=60))]
    t = M.indicatori_zone(zone2, punti=M.parse_punti(el))
    assert t.loc["A", "sosta_parcheggi_n"] == 3 and t.loc["A", "sosta_parcheggi_con_capacity_n"] == 2     # il privato non conta
    assert t.loc["A", "sosta_stalli_noti"] == 150 and t.loc["A", "sosta_stalli_noti_km2"] == pytest.approx(150, rel=0.03)
    assert t.loc["A", "sosta_stalli_singoli_n"] == 2                                                        # separati, non sommati
    assert t.loc["B", "sosta_parcheggi_n"] == 1 and math.isnan(t.loc["B", "sosta_stalli_noti"])             # c'e un parcheggio ma senza capacity: non 0


def test_ricarica_osm_pun_e_fonte(zone2):
    el = [nodo(1, {"amenity": "charging_station", "capacity": "4"}, centro()), nodo(2, {"amenity": "charging_station", "socket:type2": "2", "socket:chademo": "1"}, centro(dx_m=100)),
          nodo(3, {"amenity": "parking_space", "parking_space": "charging"}, centro(dy_m=100)), nodo(4, {"parking_space": "charging", "amenity": "parking_space"}, centro(dy_m=120)),
          nodo(5, {"amenity": "parking", "capacity": "40", "capacity:charging": "5"}, centro(dx_m=-100))]
    osm = M.parse_punti(el)
    t = M.indicatori_zone(zone2, punti=osm)
    assert t.loc["A", "ricarica_osm_n"] == 2 and t.loc["A", "ricarica_osm_capacity_nota"] == 7 and t.loc["A", "ricarica_stalli_dedicati"] == 7
    assert t.loc["A", "ricarica_fonte"] == "OpenStreetMap" and t.loc["A", "ricarica_n"] == 2 and math.isnan(t.loc["A", "ricarica_pun_punti"])
    pun = M.normalizza_pun([
        {"lat": LAT0 + 0.0045, "lon": centro()[0], "potenza_w": 22000, "stato": "Attivo", "n_connettori": 1},
        {"lat": LAT0 + 0.0045, "lon": centro()[0], "potenza_w": 22000, "stato": "Non Attivo", "n_connettori": 1},     # stessa stazione, secondo EVSE
        {"lat": LAT0 + 0.0030, "lon": centro()[0], "potenza_w": 50000, "stato": "Attivo", "corrente": "DC"},
        {"lat": LAT0 + 0.0030, "lon": centro()[0], "potenza_w": None, "stato": None}])                                # potenza sconosciuta: non 0
    t2 = M.indicatori_zone(zone2, punti=osm, pun=pun)
    assert t2.loc["A", "ricarica_pun_punti"] == 4 and t2.loc["A", "ricarica_pun_stazioni"] == 2
    assert t2.loc["A", "ricarica_pun_potenza_kw"] == 94 and t2.loc["A", "ricarica_pun_fuori_servizio"] == 1
    assert t2.loc["A", "ricarica_fonte"] == "PUN" and t2.loc["A", "ricarica_n"] == 2 and t2.loc["A", "ricarica_osm_n"] == 2        # mai sommate
    assert t2.loc["B", "ricarica_pun_punti"] == 0 and t2.loc["B", "ricarica_pun_potenza_kw"] != t2.loc["B", "ricarica_pun_potenza_kw"]   # senza punti la potenza e NaN


def test_taxi(zone2):
    el = [{"type": "node", "id": 1, "lat": LAT0 + 0.003, "lon": LON0 + 0.005, "tags": {"amenity": "taxi", "capacity": "3"}},
          {"type": "node", "id": 2, "lat": LAT0 + 0.004, "lon": LON0 + 0.005, "tags": {"amenity": "taxi"}}]
    t = M.indicatori_zone(zone2, punti=M.parse_punti(el))
    assert t.loc["A", "taxi_n"] == 2 and t.loc["A", "taxi_posti_noti"] == 3 and math.isnan(t.loc["B", "taxi_posti_noti"]) and t.loc["B", "taxi_n"] == 0


def test_verde_e_impermeabilizzazione_collegati_senza_punteggio(zone2):
    z = zone2.assign(verde_pct=[12.5, 30.0], impermeabilizzazione_pct=[60.0, np.nan])
    t = M.indicatori_zone(z, punti=M.parse_punti([]))
    assert list(t["verde_pct"]) == [12.5, 30.0] and math.isnan(t.loc["B", "impermeabilizzazione_pct"])


# ---------------------------------------------------------------- PUN e CSV
def test_normalizza_pun_scarta_coordinate_non_valide():
    g = M.normalizza_pun({"punti": [{"lat": 41.9, "lon": 12.5, "potenza_w": 7400}, {"lat": None, "lon": 12.5}, {"lat": 0, "lon": 0}, {"lat": "x", "lon": 12.5},
                                    {"lat": 41.9, "lon": 12.5, "potenza_w": 0}]})
    assert len(g) == 2 and g["potenza_kw"].iloc[0] == 7.4 and math.isnan(g["potenza_kw"].iloc[1])
    assert len(M.normalizza_pun({"features": [{"properties": {"potenza_kw": 11}, "geometry": {"coordinates": [12.5, 41.9]}}]})) == 1
    assert len(M.normalizza_pun([])) == 0


def test_csv_utente_con_virgola_decimale(tmp_path):
    p = tmp_path / "pun.csv"
    p.write_text("latitudine;longitudine;potenza_kw;n_connettori\n41,9;12,5;22;2\n41,91;12,51;;1\n;12,5;7;1\n", encoding="utf-8")
    g = M.carica_pun_csv(p)
    assert len(g) == 2 and g.attrs["scartati"] == 1 and g["potenza_kw"].iloc[0] == 22 and math.isnan(g["potenza_kw"].iloc[1]) and set(g["fonte"]) == {"CSV utente"}
    q = tmp_path / "x.csv"
    q.write_text("a;b\n1;2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="lat e lon"):
        M.carica_pun_csv(q)


def test_pun_cache_e_fallimento_non_e_zero(tmp_path, zone2):
    chiamate = []

    def fetch(url):
        chiamate.append(url)
        if url.endswith("000002.json"):
            raise RuntimeError("HTTP 429")
        return {"_snapshot_date": "2026-12-08", "punti": [{"lat": 41.9, "lon": 12.5, "potenza_w": 22000, "stato": "Attivo"}]}
    g, i = M.scarica_pun(["000001", "000002"], cache_dir=tmp_path, fetch=fetch, pausa=0, stampa=False)
    assert i["scaricati"] == 1 and len(i["errori"]) == 1 and not i["complete"] and len(g) == 1 and i["snapshot"] == "2026-12-08"
    n = len(chiamate)
    g2, i2 = M.scarica_pun(["000001"], cache_dir=tmp_path, fetch=fetch, pausa=0, stampa=False)
    assert i2["da_cache"] == 1 and len(chiamate) == n                                  # seconda richiesta: zero download
    g3, i3 = M.scarica_pun(["000001"], cache_dir=tmp_path, fetch=fetch, pausa=0, riscarica=True, stampa=False)
    assert i3["scaricati"] == 1 and len(chiamate) == n + 1
    assert M.codici_istat_zone(gpd.GeoDataFrame({"pro_com": [58091, "58091", 1272], "geometry": [Point(0, 0)] * 3})) == ["001272", "058091"]
    assert M.codici_istat_zone(zone2) == []


# ---------------------------------------------------------------- GTFS
def test_gtfs_partenze_a_mano(tmp_path):
    z = tmp_path / "g.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\nS1,Uno,41.9045,12.506\nS2,Due,41.95,12.6\n")
        f.writestr("trips.txt", "trip_id,service_id,route_id\nt1,FER,r\nt2,FER,r\nt3,WE,r\n")
        f.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                                   "FER,1,1,1,1,1,0,0,20260101,20261231\nWE,0,0,0,0,0,1,1,20260101,20261231\n")
        f.writestr("stop_times.txt", "trip_id,stop_id,departure_time,stop_sequence\nt1,S1,08:10:00,1\nt2,S1,08:40:00,1\nt3,S1,09:00:00,1\nt1,S1,20:00:00,2\nt1,S2,25:10:00,3\n")
    g = M.gtfs_partenze(z).set_index("stop_id")
    assert g.loc["S1", "partenze_ora"] == pytest.approx(2 / 12) and g.loc["S2", "partenze_ora"] == 0.0 and g.attrs["giorno"] in ("monday", "tuesday", "wednesday", "thursday", "friday")
    zone = gpd.GeoDataFrame([zona("A")], crs=4326)
    t = M.indicatori_zone(zone, punti=M.parse_punti([]), gtfs=g.reset_index())
    assert t.loc["A", "tpl_partenze_ora"] == pytest.approx(2 / 12)
    t0 = M.indicatori_zone(zone, punti=M.parse_punti([]))
    assert math.isnan(t0.loc["A", "tpl_partenze_ora"])                                   # senza GTFS la frequenza non e nota
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as f:
        f.writestr("stops.txt", "stop_id\n")
    with pytest.raises(ValueError, match="manca"):
        M.gtfs_partenze(tmp_path / "x.zip")


# ---------------------------------------------------------------- cache OSM a tessere
class Post:
    def __init__(self, rotte=()):
        self.q = []
        self.rotte = set(rotte)

    def __call__(self, query):
        self.q.append(query)
        m = re.search(r"\(([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)\)", query)
        s, w = float(m.group(1)), float(m.group(2))
        if (round(s, 2), round(w, 2)) in self.rotte:
            raise RuntimeError("HTTP 504")
        tipo = "strade" if "out tags geom" in query else "punti"
        if tipo == "strade":
            el = [{"type": "way", "id": 1, "tags": {"highway": "residential"}, "geometry": [{"lat": 41.9, "lon": 12.5}, {"lat": 41.901, "lon": 12.5}]}]   # id uguale in ogni tessera
        else:
            el = [{"type": "node", "id": 10, "lat": 41.904, "lon": 12.505, "tags": {"amenity": "taxi"}}]
        return {"elements": el, "osm3s": {"timestamp_osm_base": "2026-12-08T00:00:00Z"}}


def test_cache_tessere_nessun_riscarico(tmp_path, zone2):
    p = Post()
    ep, es, i = M.scarica_osm(zone2, cache_dir=tmp_path, post=p, pausa=0, stampa=False)
    assert i["tessere"] == 4 and i["scaricate"] == 8 and i["da_cache"] == 0 and len(p.q) == 8 and i["complete"]
    assert len(ep) == 1 and len(es) == 1                                           # elementi duplicati tra tessere eliminati
    # stessa richiesta due volte = zero download
    p2 = Post()
    _, _, i2 = M.scarica_osm(zone2, cache_dir=tmp_path, post=p2, pausa=0, stampa=False)
    assert len(p2.q) == 0 and i2["da_cache"] == 8
    # area ridotta = zero download
    piccola = gpd.GeoDataFrame([{"zone_id": "p", "geometry": box(LON0 + 0.004, LAT0 + 0.002, LON0 + 0.008, LAT0 + 0.006)}], crs=4326)
    _, _, i3 = M.scarica_osm(piccola, cache_dir=tmp_path, post=p2, pausa=0, stampa=False)
    assert len(p2.q) == 0 and i3["scaricate"] == 0
    # area allargata a est = solo le tessere nuove (una colonna di 2 tessere x 2 tipi)
    larga = gpd.GeoDataFrame([{"zone_id": "l", "geometry": box(LON0, LAT0, LON0 + 0.06, LAT0 + DLAT)}], crs=4326)
    _, _, i4 = M.scarica_osm(larga, cache_dir=tmp_path, post=p2, pausa=0, stampa=False)
    assert i4["scaricate"] == len(p2.q) and 0 < len(p2.q) < i4["tessere"] * 2
    # senza strade: nessuna richiesta aggiuntiva (le tessere dei punti sono gia in cache)
    p3 = Post()
    _, es3, _ = M.scarica_osm(zone2, cache_dir=tmp_path, post=p3, pausa=0, con_strade=False, stampa=False)
    assert es3 is None and len(p3.q) == 0
    # file corrotto: rigenerato solo quello
    f = sorted((tmp_path / "servizi" / "overpass").glob("overpass_mob_punti_*"))[0]
    f.write_text("{non json", encoding="utf-8")
    p4 = Post()
    _, _, i5 = M.scarica_osm(zone2, cache_dir=tmp_path, post=p4, pausa=0, stampa=False)
    assert len(p4.q) == 1 and i5["scaricate"] == 1
    # RISCARICA=True: ignora la cache
    p5 = Post()
    M.scarica_osm(zone2, cache_dir=tmp_path, post=p5, pausa=0, riscarica=True, stampa=False)
    assert len(p5.q) == 8


def test_tessera_fallita_non_vale_zero(tmp_path, zone2):
    ep, es, i = M.scarica_osm(zone2, cache_dir=tmp_path, post=Post(rotte=[(41.85, 12.45)]), pausa=0, stampa=False)
    assert not i["complete"] and len(i["errori"]) == 2 and i["scaricate"] == 6
    assert all("HTTP 504" in e for e in i["errori"])


def test_area_troppo_estesa_errore_chiaro():
    z = gpd.GeoDataFrame([{"zone_id": "x", "geometry": box(10, 40, 14, 44)}], crs=4326)
    with pytest.raises(ValueError, match="troppo estesa"):
        M.scarica_osm(z, post=Post(), stampa=False)


def test_esegui_end_to_end_e_strati(tmp_path, zone2):
    pun_json = {"_snapshot_date": "2026-12-08", "punti": [{"lat": 41.9045, "lon": 12.506, "potenza_w": 22000, "stato": "Attivo"}]}
    z = zone2.assign(pro_com=[58091, 58091])
    r = M.esegui(z, pun_comuni=True, cache_dir=tmp_path, post=Post(), fetch_pun=lambda u: pun_json, stampa=False)
    assert r["tab"].loc["A", "taxi_n"] == 1 and r["tab"].loc["A", "ricarica_pun_punti"] == 1 and r["tab"].loc["A", "ricarica_fonte"] == "PUN"
    assert set(r["strati"]["categoria"]) == {"taxi", "ricarica_pun"} and any("PUN" in f for f in r["meta"]["fonti"])
    assert any("incompleta" in a for a in r["meta"]["avvisi"])
    # senza reti e senza file: tutto mancante, con avviso
    r0 = M.esegui(zone2, usa_osm=False, cache_dir=tmp_path)
    assert r0["strati"] is None and r0["tab"]["tpl_fermate_n"].isna().all() and any("Nessuna fonte" in a for a in r0["meta"]["avvisi"])
    # OSM irraggiungibile: nessuna eccezione, indicatori mancanti
    def rotto(q):
        raise RuntimeError("HTTP 503")
    r1 = M.esegui(zone2, cache_dir=tmp_path / "vuota", post=rotto, stampa=False)
    assert r1["tab"]["strade_km"].isna().all() and r1["tab"]["taxi_n"].isna().all() and any("OSM" in a for a in r1["meta"]["avvisi"])


def test_strati_mappa_tetto_e_zone_con_prefisso(zone2):
    el = [nodo(i, {"highway": "bus_stop"}, centro(dx_m=i)) for i in range(1, 8)] + [nodo(99, {"amenity": "taxi"}, centro())]
    g = M.strati_mappa(M.parse_punti(el), tetto=5)
    assert (g["categoria"] == "tpl_bus").sum() == 5 and (g["categoria"] == "taxi").sum() == 1 and g.attrs["tetto"] == 5
    assert M.strati_mappa(None, None) is None
    t = M.indicatori_zone(zone2, punti=M.parse_punti(el))
    z = M.aggiungi_a_zone(zone2, t)
    assert "mob_tpl_cop300_pct" in z.columns and "ricarica_fonte" not in " ".join(z.columns) and "mob_ricarica_fonte" not in z.columns
    assert list(zone2.columns) == ["zone_id", "geometry"]                               # zone di partenza intatte


def test_nessun_indirizzo_di_posta_e_testi_onesti():
    assert "@" not in M.USER_AGENT_PREDEFINITO and "@" not in M.query_punti((41.9, 12.5, 41.95, 12.55)) and "@" not in M.query_strade((41.9, 12.5, 41.95, 12.55))
    frasi = " ".join(M.testo_limiti({"avvisi": []}))
    assert "incompleta" in frasi and "non la domanda" in frasi and "n.d." in frasi and "GTFS" in frasi
    assert all(c not in " ".join(M.CATEGORIE) for c in ("occupazione", "posti_liberi"))


# ---------------------------------------------------------------- mappa 7c e report
def _risultato(zone2, tmp_path):
    el = [nodo(1, {"highway": "bus_stop"}, centro()), nodo(2, {"amenity": "taxi", "capacity": "2"}, centro(dx_m=100)),
          nodo(3, {"amenity": "charging_station", "capacity": "2"}, centro(dx_m=-100)), nodo(4, {"amenity": "parking", "capacity": "80", "parking": "surface"}, centro(j=1))]
    pun = [{"lat": 41.9045, "lon": 12.506, "potenza_w": 22000, "stato": "Attivo", "corrente": "AC"}]
    return M.esegui(zone2.assign(pro_com=[58091, 58091]), cache_dir=tmp_path, post=lambda q: {"elements": [] if "out tags geom" in q else el}, fetch_pun=lambda u: {"punti": pun}, pun_comuni=True, stampa=False)


def test_mappa_7c_categorie_nel_gruppo_mobilita(tmp_path, zone2):
    import edh_mappe_esposizione as ME
    r = _risultato(zone2, tmp_path)
    st = ME.prepara_strati(zone2, {"mobilita": r["strati"]})
    assert ME.disponibilita(st)["mobilita"] and not st["errori"]
    spec = ME.spec_mappa(st)
    cat = {c["id"]: c for c in spec["categorie"]}
    assert set(cat) == {"mob_tpl_bus", "mob_taxi", "mob_parcheggio", "mob_ricarica_osm", "mob_ricarica_pun"}
    assert all(c["gruppo"] == "Mobilità" for c in cat.values()) and cat["mob_taxi"]["punti"][0][5] == 0       # distanza dalle zone: dentro = 0 m
    assert "mobilita" not in ME.disponibilita(ME.prepara_strati(zone2, {}))
    import edh_mappa_web as W
    html = W.pagina(spec, titolo="t")
    assert "Fermate autobus" in html and "Colonnine di ricarica (OSM)" in html


def test_sezione_report_word(tmp_path, zone2):
    docx = pytest.importorskip("docx")
    r = _risultato(zone2, tmp_path)
    d = docx.Document()
    assert M.add_section(d, {"fig": 0}, 7, r) == 7
    testo = "\n".join(p.text for p in d.paragraphs)
    assert "7. Accessibilita e mobilita" in testo and "non la domanda" in testo and "incompleta" in testo and "Fonti:" in testo
    celle = [c.text for t in d.tables for row in t.rows for c in row.cells]
    assert "A" in celle and "PUN" in celle
