# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Font dei grafici CMCC: verifica che 'Liberation Sans Narrow' (quello dell'originale) sia disponibile e, se manca, lo procura o ripiega su un font simile.

Perche: edh_cmcc usa 'Liberation Sans Narrow'. Questo font NON e nel pacchetto fonts-liberation delle versioni 2.x (da 2.00.0 upstream lo ha tolto per problemi di licenza): sta in fonts-liberation 1.x
(per esempio 1:1.07.4 su Ubuntu 22.04) e nel pacchetto separato fonts-liberation-sans-narrow (1:1.07.6, Debian trixie, Ubuntu noble). Con 'apt-get install fonts-liberation' su un sistema con la 2.x il font
manca, e l'elenco di edh_cmcc (Narrow, Arial, Narrow, DejaVu Sans) ripiega su DejaVu Sans, molto piu largo: etichette e legenda dei grafici non entrano come nell'originale.
ensure_cmcc_font(): (1) controlla con matplotlib; (2) se manca prova apt-get (fonts-liberation e fonts-liberation-sans-narrow); (3) se manca ancora scarica l'archivio storico 1.07.x come fa il notebook
CMCC originale e registra il file; (4) se non c'e ancora sceglie il primo disponibile tra Arial Narrow, Liberation Sans (stesso disegno, metriche di Arial, circa 20% piu largo), Arial, DejaVu Sans e
lo imposta in edh_cmcc (FONT_FAMILY e il valore predefinito di set_style, anche se le funzioni di edh_cmcc sono state avvolte da edh_plain: si risale a __wrapped__). Se il Narrow c'e, edh_cmcc non e toccato. Ritorna un dict con family, narrow, via, note.
Non verificato: gli indirizzi di download (non raggiungibili dall'ambiente di prova) e l'effetto grafico del ripiego su Liberation Sans, piu largo del Narrow: se le etichette escono dai riquadri, ridurre la
dimensione del font (edh_cmcc.FONT_SIZE) di circa il 18%.
"""
import glob
import os
import shutil
import subprocess
import tarfile
import urllib.request

import matplotlib.font_manager as fm
from matplotlib import rcParams

NARROW = "Liberation Sans Narrow"
FALLBACKS = ("Arial Narrow", "Liberation Sans", "Arial", "DejaVu Sans")
URLS = ("https://github.com/liberationfonts/liberation-sans-narrow/files/2579431/liberation-narrow-fonts-ttf-1.07.6.tar.gz",
        "https://releases.pagure.org/liberation-fonts/liberation-fonts-ttf-1.07.4.tar.gz")


def available(name):
    """True se matplotlib trova il font con quel nome (senza ripiego sul font predefinito)."""
    try:
        fm.findfont(fm.FontProperties(family=name), fallback_to_default=False)
        return True
    except ValueError:
        return False


def refresh():
    """Rilegge i font di sistema (dopo apt-get o un addfont)."""
    fm._load_fontmanager(try_read_cache=False)


def install_apt(packages=("fonts-liberation", "fonts-liberation-sans-narrow"), runner=subprocess.run):
    """apt-get install dei pacchetti: ritorna True se il comando e finito senza errori (serve root, come in Colab)."""
    try:
        r = runner(["apt-get", "-qq", "install", "-y", *packages], capture_output=True, text=True, timeout=300)
        return r.returncode == 0
    except Exception:
        return False


def download_narrow(dest="./fonts", urls=URLS, tmp="./download_font"):
    """Scarica un archivio storico, estrae i file *SansNarrow*.ttf in dest e li registra in matplotlib. Ritorna l'elenco dei file copiati (vuoto se tutto fallisce)."""
    os.makedirs(dest, exist_ok=True); os.makedirs(tmp, exist_ok=True)
    for url in urls:
        try:
            arc = os.path.join(tmp, os.path.basename(url))
            if not os.path.isfile(arc):
                urllib.request.urlretrieve(url, arc)
            with tarfile.open(arc, "r:gz") as t:
                base = os.path.realpath(tmp)
                for m in t.getmembers():
                    if not os.path.realpath(os.path.join(tmp, m.name)).startswith(base + os.sep) and os.path.realpath(os.path.join(tmp, m.name)) != base:
                        raise ValueError("percorso non sicuro nell'archivio")
                try:
                    t.extractall(tmp, filter="data")
                except TypeError:
                    t.extractall(tmp)
            files = []
            for f in glob.glob(os.path.join(tmp, "**", "*SansNarrow*.ttf"), recursive=True):
                out = os.path.join(dest, os.path.basename(f))
                shutil.copy2(f, out)
                fm.fontManager.addfont(out)
                files.append(out)
            if files:
                return files
        except Exception:
            continue
    return []


def ensure_cmcc_font(install=True, download=True, apply=True, dest="./fonts"):
    """Verifica il font dei grafici CMCC; vedi la descrizione del modulo. Con apply=False non modifica edh_cmcc."""
    res = dict(family=NARROW, narrow=True, via="gia disponibile", note="")
    if not available(NARROW):
        res["via"] = None
        if install and install_apt():
            refresh()
            if available(NARROW):
                res["via"] = "apt-get (fonts-liberation, fonts-liberation-sans-narrow)"
        if res["via"] is None and download and download_narrow(dest):
            if available(NARROW):
                res["via"] = "archivio storico Liberation 1.07"
        if res["via"] is None:
            fam = next((f for f in FALLBACKS if available(f)), None)
            res.update(family=fam or "DejaVu Sans", narrow=False, via="ripiego",
                       note=f"'{NARROW}' non disponibile: uso '{fam or 'DejaVu Sans'}'" + ("; piu largo del Narrow, controllare che etichette e legende entrino nei grafici." if fam != "Arial Narrow" else "."))
            if apply:
                _apply_family(res["family"])
    return res


def _apply_family(family):
    try:
        import edh_cmcc as C
    except ImportError:
        return False
    C.FONT_FAMILY = family
    f = C.set_style
    while hasattr(f, "__wrapped__"):   # edh_plain avvolge le funzioni di edh_cmcc: il wrapper non ha valori predefiniti propri
        f = f.__wrapped__
    d = f.__defaults__
    if d:
        f.__defaults__ = (d[0], family) + tuple(d[2:])
    rcParams["font.sans-serif"] = [family, "DejaVu Sans"]
    return True
