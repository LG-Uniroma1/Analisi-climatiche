# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Uso: python3 tools/repro_era5_completa.py con_path|senza_path True|False (senza PYTHONPATH).
Riproduzione in sandbox: cella 13 del notebook con ERA5_COMPLETA = True, dati simulati, cartella di lavoro fuori dal repository.
modo = 'con_path': la radice del repo e in sys.path come dopo la cella 1b (insert); modo = 'senza_path': non c'e (runtime riavviato senza rieseguire la 1b)."""
import json, os, sys, tempfile, time, resource, threading
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
modo = sys.argv[1]
completa = sys.argv[2] == "True"
os.chdir(tempfile.mkdtemp(prefix="colab_"))        # come /content: cwd diverso dal repository
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != REPO and p != ""]
if modo == "con_path":
    sys.path.insert(0, REPO)                          # cella 1b: if str(REPO_DIR) not in sys.path: sys.path.insert(0, ...)
nb = json.load(open(REPO + "/pipeline_unica_edh.ipynb", encoding="utf-8"))
cella = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
av13, c13 = cella["cav013000"], cella["c28a38d08"]
picco = [0.0]
def _rss():
    while True:
        for r in open("/proc/self/status"):
            if r.startswith("VmRSS"):
                picco[0] = max(picco[0], int(r.split()[1]) / 1024)
        time.sleep(0.05)
G = {"__name__": "__main__"}
try:
    # 1) cella Avanzate 13: prima istruzione utile dopo i parametri
    G.update(RUN_ERA5=True, ERA5_COMPLETA=completa, RISPARMIA_RAM=True)
    exec(av13, G)
    print("Avanzate 13: ok")
except Exception as e:
    print("Avanzate 13: ERRORE", type(e).__name__, e); sys.exit(3)
threading.Thread(target=_rss, daemon=True).start()
import numpy as np
sys.path.insert(0, REPO + "/tools")
import bench_memoria as B
import edh_pipeline as P, edh_climate as E, era5_compare as EC
HW, FW = (2013, 2014), (2048, 2049)
dati = dict(hist=B.dataset_fine(HW[0], HW[1], 6, 6, 1), fut=B.dataset_fine(FW[0], FW[1], 6, 6, 2), era5=B.dataset_era5(HW[0], HW[1], 6, 6))
E_open = lambda experiment, mode, token: dati["fut"] if "SSP" in str(experiment) else dati["hist"]
E.open_edh = E_open
EC.open_era5 = lambda token=None, gdf=None, margine_celle=2: dati["era5"]
import functools
_o = P.run_era5_validation
P.run_era5_validation = lambda *a, **k: _o(*a, cache_dir=CACHE, **k)   # in Colab la cache e /content/edh_cache
CACHE = tempfile.mkdtemp(prefix="edh_cache_")
zones = P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)
G.update(ERA5_COMPLETA=completa, ERA5_ANNI_MAX=10, ERA5_BLOCCO_ANNI=None, ERA5_WORKERS=1, RISPARMIA_RAM=True, zones=zones, HIST_WINDOW=HW, FUT_WINDOW=FW, PAD_CELLS=1, OUTDIR=tempfile.mkdtemp(), LOCATION_NAME="prova",
         _richiede=lambda *a: None)
G["display"] = lambda x: None
import types
m=types.ModuleType("IPython"); d=types.ModuleType("IPython.display"); d.Markdown=lambda x: x; d.display=lambda *a, **k: None; m.display=d; sys.modules.update({"IPython": m, "IPython.display": d})
t0 = time.time()
try:
    exec(c13, G)
    print("Cella 13: ok in %.1f s; picco RSS %.0f MB; ru_maxrss %.0f MB" % (time.time() - t0, picco[0], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    print("correction_effect presente:", G["era5_res"].get("correction_effect") is not None, "| QDM:", G.get("out", {}).get("qdm"))
except Exception as e:
    import traceback; traceback.print_exc()
    print("Cella 13: ERRORE", type(e).__name__, e)
