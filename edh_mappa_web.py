# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pagina HTML autonoma per le mappe interattive (Leaflet puro, nessuna dipendenza da folium nel browser).

Perche esiste: la mappa folium della cella 7c in Colab compariva come riquadro bianco. In un browser reale (Chromium headless) la pagina folium produceva
`L is not defined` e `L.simpleMapScreenshoter is not a function` (il plugin del PNG era caricato prima di Leaflet: nessun pulsante PNG), i tile con CORS in un iframe srcdoc
erano in parte bloccati e il file superava 3 MB per 3000 sezioni ISTAT e 2000 punti (geometrie non semplificate, un marcatore Python per punto, immagini in base64).
Qui la pagina e costruita come quella della 7b: Leaflet da unpkg (ripiego jsdelivr), plugin PNG caricato dopo Leaflet, geometrie semplificate e arrotondate, punti come
semplici liste in JSON disegnate su canvas, banner d'errore visibile se qualcosa non si carica, e `mostra_html` che usa un iframe srcdoc (il file HTML resta in OUTDIR e nello ZIP, senza download automatico).

Contenuto della pagina (descritto da `spec`, vedi `pagina`):
- selettore dello sfondo: stradale (Esri), satellite (Esri), OpenStreetMap;
- strati poligonali colorati (sezioni ISTAT), immagini georiferite (impermeabilizzazione, verde, suolo), zone di analisi;
- punti per categoria (ospedali, scuole, strutture per anziani, mobilita...), ciascuno un livello attivabile; pannello con Tutti/Nessuno, filtro per tipo e filtro per distanza dalle zone;
- legenda come livello del selettore (attivabile e disattivabile), che mostra solo cio che e visibile;
- pulsante PNG (leaflet-simple-map-screenshoter) che esclude dall'immagine i controlli e lascia legenda e titolo.
Provato in Chromium headless con dati sintetici (test_mappa_web.py); non provato in Colab reale.
"""
import json
import re
from pathlib import Path

import numpy as np

LEAFLET_JS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
LEAFLET_CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
LEAFLET_JS_ALT = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"
LEAFLET_CSS_ALT = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css"
SCREENSHOTER_JS = "https://unpkg.com/leaflet-simple-map-screenshoter"
SCREENSHOTER_JS_ALT = "https://cdn.jsdelivr.net/npm/leaflet-simple-map-screenshoter"
DIMENSIONE_MAX_IFRAME_MB = 25.0


# ---------------------------------------------------------------- dati compatti
def _num(x, nd=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(v):
        return None
    return round(v, nd) if nd is not None else v


def _testo(x):
    try:
        import pandas as pd
        if x is None or pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return str(x)


def geojson_compatto(gdf, colonne=(), semplifica_m=2.0, decimali=5):
    """FeatureCollection (dict) in EPSG:4326 con geometrie semplificate (tolleranza semplifica_m metri) e coordinate a `decimali` cifre (5 = circa 1 m).
    Le proprieta sono solo `colonne`; NaN diventa null. Le geometrie vuote dopo la semplificazione sono scartate."""
    import shapely
    g = gdf.to_crs(4326) if gdf.crs is not None else gdf.set_crs(4326)
    geoms = g.geometry.values
    if semplifica_m and semplifica_m > 0:
        geoms = shapely.simplify(geoms, semplifica_m / 111320.0, preserve_topology=True)
    geoms = shapely.set_precision(geoms, 10.0 ** (-decimali)) if decimali is not None else geoms
    feats = []
    cols = list(colonne)
    for i, geom in enumerate(geoms):
        if geom is None or geom.is_empty:
            continue
        props = {}
        for c in cols:
            v = g[c].iloc[i]
            props[c] = _num(v, 3) if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool) else _testo(v)
        feats.append({"type": "Feature", "properties": props, "geometry": json.loads(shapely.to_geojson(geom, indent=None))})
    return {"type": "FeatureCollection", "features": feats}


def png_data_uri(rgba):
    """Array RGBA uint8 (HxWx4) -> data URI PNG (senza pyplot)."""
    import base64
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(np.asarray(rgba, dtype=np.uint8), "RGBA").save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def categoria_punti(cid, nome, colore, punti, gruppo="Punti di interesse"):
    """Categoria di punti per la pagina. `punti`: iterabile di (lat, lon, nome|None, tipo|None, fonte|None, distanza_m|None).
    I tipi sono indicizzati (lista `tipi`) per ridurre la dimensione; la distanza dalle zone e in metri interi (None = non nota: mostrato sempre)."""
    tipi = []
    righe = []
    for lat, lon, nm, tipo, fonte, d in punti:
        la, lo = _num(lat, 6), _num(lon, 6)
        if la is None or lo is None:
            continue
        t = _testo(tipo) or "n.d."
        if t not in tipi:
            tipi.append(t)
        dd = _num(d)
        righe.append([la, lo, _testo(nm), tipi.index(t), _testo(fonte), None if dd is None else int(round(dd))])
    return {"id": cid, "nome": nome, "colore": colore, "gruppo": gruppo, "tipi": tipi, "punti": righe}


# ---------------------------------------------------------------- pagina
def _json_js(obj):
    s = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return s.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def pagina(spec, titolo="Mappa", nome_png="mappa", avvertenza="", png=True):
    """HTML autonomo. spec (dict):
      bounds: [[sud, ovest], [nord, est]] (obbligatorio);
      zone: {geojson, colonne: [{k, etichetta}]} opzionale;
      coropleti: [{id, nome, geojson (proprieta v, etichetta, pop), colori (lista hex), vmin, vmax, caption, show}];
      raster: [{id, nome, url (data URI), bounds [[s,w],[n,e]], legenda: {tipo: 'gradiente'|'classi', ...}, show}];
      categorie: [categoria_punti(...)];
      png: False = nessun pulsante PNG (parametro di `pagina`); distanze_m: lista di soglie per il filtro 'entro N m dalle zone' (default 0, 100, 250, 500, 1000)."""
    if not spec.get("bounds"):
        raise ValueError("spec senza bounds")
    spec = dict(spec)
    spec.setdefault("distanze_m", [0, 100, 250, 500, 1000])
    spec["titolo"] = titolo
    spec["nome_png"] = re.sub(r"[^A-Za-z0-9_-]+", "_", nome_png).strip("_") or "mappa"
    spec["avvertenza"] = avvertenza
    spec["png"] = bool(png)
    import edh_scala_grafica as SG
    html = _HTML.replace("__JS__", _JS.replace("__SCALA__", SG.JS_SCALA))
    for a, b in (("__TITLE__", _esc(titolo)), ("__LCSS__", LEAFLET_CSS), ("__LJS__", LEAFLET_JS), ("__SJS__", SCREENSHOTER_JS),
                 ("__LCSS2__", LEAFLET_CSS_ALT), ("__LJS2__", LEAFLET_JS_ALT), ("__SJS2__", SCREENSHOTER_JS_ALT)):
        html = html.replace(a, b)
    return html.replace("__DATA__", _json_js(spec))


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def salva_pagina(spec, path, **kw):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(pagina(spec, **kw), encoding="utf-8")
    return p


def mostra_html(path, altezza=700, max_mb=DIMENSIONE_MAX_IFRAME_MB):
    """Mostra la pagina in Colab con un iframe srcdoc (come la 7b). Nessun download automatico: il file HTML resta in OUTDIR e nello ZIP della sezione 12.
    Sopra `max_mb` MB non incorpora l'iframe e lo dice. Ritorna dict(dimensione_mb, incorporata)."""
    import html as _h
    p = Path(path)
    page = p.read_text(encoding="utf-8")
    mb = len(page.encode("utf-8")) / 1e6
    out = {"dimensione_mb": round(mb, 2), "incorporata": False}
    try:
        from IPython.display import HTML, display
    except ImportError:
        return out
    if mb <= max_mb:
        display(HTML('<iframe srcdoc="' + _h.escape(page, quote=True) + f'" width="100%" height="{int(altezza)}" style="border:0"></iframe>'))
        out["incorporata"] = True
    else:
        print(f"AVVISO: la mappa pesa {mb:.1f} MB (limite per il riquadro {max_mb:.0f} MB): non e incorporata; il file HTML e nello ZIP della sezione 12 (apribile in una scheda del browser).")
    print("File HTML:", p, "- incluso nello ZIP della sezione 12; se il riquadro resta bianco o i pulsanti sono bloccati, apri il file dallo ZIP in una scheda del browser.")
    return out


_HTML = """<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__</title>
<link rel="stylesheet" href="__LCSS__"/>
<script src="__LJS__"></script>
<script src="__SJS__"></script>
<style>html,body,#map{height:100%;margin:0}body{font:13px Arial,sans-serif}
.edh-box{background:rgba(255,255,255,.92);padding:6px 9px;border-radius:4px;box-shadow:0 0 6px rgba(0,0,0,.3);max-height:70vh;overflow:auto}
.edh-box h4{margin:0 0 4px;font-size:13px}.edh-box label{display:block;white-space:nowrap}.edh-box button{margin:2px 3px 4px 0;font-size:12px}
.edh-box details{margin:2px 0 2px 16px}.edh-box summary{cursor:pointer;color:#444;font-size:12px}
.edh-dot{display:inline-block;width:11px;height:11px;border-radius:50%;border:1px solid #222;margin-right:5px;vertical-align:middle}
.edh-bar{height:12px;border:1px solid #888;margin:2px 0}.edh-leg{min-width:200px;max-width:300px}.edh-leg div.s{display:flex;justify-content:space-between;font-size:11px}
.edh-title{position:absolute;z-index:1000;left:50%;top:6px;transform:translateX(-50%);background:rgba(255,255,255,.85);padding:3px 10px;border-radius:4px;font:bold 14px Arial}
.edh-warn{max-width:340px;font-size:11px;background:rgba(255,255,255,.85);padding:3px 6px}
#edh-err{display:none;position:absolute;z-index:2000;left:8px;bottom:8px;max-width:80%;background:#fff3cd;border:1px solid #c90;padding:6px 10px;border-radius:4px;font:12px Arial}</style>
</head><body><div id="map"></div><div id="edh-err"></div>
<script>function edhErr(t){var d=document.getElementById('edh-err');if(d){d.style.display='block';d.textContent=t;}}
window.addEventListener('error',function(e){edhErr('Errore nella mappa: '+e.message);});</script>
<script>var D=__DATA__;
function edhCarica(url,cb){var s=document.createElement('script');s.src=url;s.onload=cb;s.onerror=function(){cb(new Error(url));};document.head.appendChild(s);}
function edhAvvia(){
  if(typeof L==='undefined'){
    var l=document.createElement('link');l.rel='stylesheet';l.href='__LCSS2__';document.head.appendChild(l);
    edhCarica('__LJS2__',function(e){if(e instanceof Error||typeof L==='undefined'){edhErr('Leaflet non caricato (unpkg.com e cdn.jsdelivr.net): controlla la connessione o i blocchi di rete.');}else{edhMappa();}});
  } else {edhMappa();}
}
window.addEventListener('load',edhAvvia);
__JS__
</script></body></html>"""

_JS = r"""
function edhMappa(){
  var map=L.map('map',{preferCanvas:true,zoomControl:true,zoomSnap:0.5});
  var base={}, nTileErr=0;
  function tl(url,attr,max){var t=L.tileLayer(url,{crossOrigin:true,maxZoom:max||19,attribution:attr});t.on('tileerror',function(){nTileErr++;if(nTileErr===8){edhErr('Alcune tile dello sfondo non si caricano: prova un altro sfondo dal selettore.');}});return t;}
  base['Stradale (Esri)']=tl('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}','Esri World Street Map');
  base['Satellite / ortofoto (Esri)']=tl('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}','Esri World Imagery');
  base['OpenStreetMap']=tl('https://tile.openstreetmap.org/{z}/{x}/{y}.png','&copy; OpenStreetMap');
  base['Stradale (Esri)'].addTo(map);
  map.createPane('zone');map.getPane('zone').style.zIndex=450;
  map.createPane('punti');map.getPane('punti').style.zIndex=650;
  var rendP=L.canvas({pane:'punti'});
  var over={}, ordine=[], info={}, opR=0.8;   // opacita dei raster, regolabile dal cursore nella legenda
  function nome(e){return e;}
  // poligoni colorati
  function hex2rgb(h){h=h.replace('#','');return [parseInt(h.substr(0,2),16),parseInt(h.substr(2,2),16),parseInt(h.substr(4,2),16)];}
  function colore(C,v){
    if(v===null||v===undefined){return '#cccccc';}
    var n=C.colori.length-1,t=(C.vmax>C.vmin)?(v-C.vmin)/(C.vmax-C.vmin):0;t=Math.max(0,Math.min(1,t))*n;
    var i=Math.min(n-1,Math.floor(t)),f=t-i,a=hex2rgb(C.colori[i]),b=hex2rgb(C.colori[i+1]);
    return 'rgb('+[0,1,2].map(function(k){return Math.round(a[k]+(b[k]-a[k])*f);}).join(',')+')';
  }
  (D.coropleti||[]).forEach(function(C){
    var lay=L.geoJSON(C.geojson,{style:function(f){return {fillColor:colore(C,f.properties.v),color:'#555',weight:0.3,fillOpacity:0.65};},
      onEachFeature:function(f,l){l.bindTooltip('Popolazione sezione: '+(f.properties.pop||'n.d.')+'<br>'+C.caption+': '+(f.properties.etichetta||'n.d.'),{sticky:true});}});
    var k=C.nome;over[k]=lay;ordine.push(k);info[k]={tipo:'coropleta',C:C};if(C.show){lay.addTo(map);}
  });
  (D.raster||[]).forEach(function(R){
    var lay=L.imageOverlay(R.url,R.bounds,{opacity:opR,interactive:false});
    var k=R.nome;over[k]=lay;ordine.push(k);info[k]={tipo:'raster',R:R};if(R.show){lay.addTo(map);}
  });
  if(D.zone){
    var lz=L.geoJSON(D.zone.geojson,{pane:'zone',style:function(){return {fillOpacity:0,color:'#0057b8',weight:3};},
      onEachFeature:function(f,l){var p=f.properties,h=(D.zone.colonne||[]).map(function(c){return c.etichetta+': '+(p[c.k]===null||p[c.k]===undefined?'n.d.':p[c.k]);}).join('<br>');if(h){l.bindTooltip(h,{sticky:true});}}});
    var kz='Zone di analisi';over[kz]=lz;ordine.push(kz);info[kz]={tipo:'zone'};lz.addTo(map);
  }
  // punti per categoria
  var filtro={maxd:null}, cat={};
  function riempi(c){
    var st=cat[c.id];st.g.clearLayers();var vis=0;
    c.punti.forEach(function(p){
      if(st.tipoOff[p[3]]){return;}
      if(filtro.maxd!==null&&p[5]!==null&&p[5]>filtro.maxd){return;}
      var t=c.nome+': '+(p[2]===null?'senza nome':p[2])+(c.tipi.length>1?' ('+c.tipi[p[3]]+')':'')+' - fonte: '+(p[4]===null?'n.d.':p[4])+(p[5]!==null?' - a '+p[5]+' m dalle zone':'');
      L.circleMarker([p[0],p[1]],{renderer:rendP,pane:'punti',radius:5,color:'#222',weight:1,fillColor:c.colore,fillOpacity:0.9}).bindTooltip(t).addTo(st.g);vis++;
    });
    st.vis=vis;
  }
  (D.categorie||[]).forEach(function(c){
    var g=L.layerGroup();cat[c.id]={g:g,tipoOff:{},vis:0,c:c};
    var k='<span class="edh-dot" style="background:'+c.colore+'"></span>'+c.nome+' ('+c.punti.length+')';
    over[k]=g;ordine.push(k);info[k]={tipo:'categoria',c:c};riempi(c);g.addTo(map);
  });
  // legenda come livello
  var legG=L.layerGroup(),legCtl=null;
  function legenda(){
    if(!legCtl){return;}var h='<b>Legenda</b>';
    ordine.forEach(function(k){
      var i=info[k],lay=over[k];if(!map.hasLayer(lay)){return;}
      if(i.tipo==='coropleta'){var C=i.C;h+='<div style="margin-top:5px">'+C.caption+'<div class="edh-bar" style="background:linear-gradient(to right,'+C.colori.join(',')+')"></div><div class="s"><span>'+C.vmin_txt+'</span><span>'+C.vmax_txt+'</span></div></div>';}
      else if(i.tipo==='raster'){var G=i.R.legenda||{};h+='<div style="margin-top:5px">'+i.R.nome;
        if(G.tipo==='classi'){(G.classi||[]).forEach(function(q){h+='<div><span class="edh-dot" style="background:'+q[1]+';border-radius:2px"></span>'+q[0]+'</div>';});}
        else if(G.colori){h+='<div class="edh-bar" style="background:linear-gradient(to right,'+G.colori.join(',')+')"></div><div class="s"><span>'+G.vmin_txt+'</span><span>'+G.vmax_txt+'</span></div>';}
        h+='</div>';}
      else if(i.tipo==='zone'){h+='<div style="margin-top:5px"><span style="display:inline-block;width:14px;height:0;border-top:3px solid #0057b8;margin-right:5px;vertical-align:middle"></span>Zone di analisi</div>';}
      else if(i.tipo==='categoria'){var st=cat[i.c.id];h+='<div style="margin-top:3px"><span class="edh-dot" style="background:'+i.c.colore+'"></span>'+i.c.nome+' ('+st.vis+' visibili su '+i.c.punti.length+')</div>';}
    });
    var haR=ordine.some(function(k){return info[k].tipo==='raster'&&map.hasLayer(over[k]);});
    if(haR){h+='<div style=\"margin-top:6px\"><label>Opacit\u00e0 raster <input type=\"range\" class=\"edh-op\" min=\"0.1\" max=\"1\" step=\"0.05\" value=\"'+opR+'\"></label></div>';}
    legCtl.getContainer().innerHTML=h;
    var sl=legCtl.getContainer().querySelector('.edh-op');
    if(sl){sl.oninput=function(){opR=parseFloat(this.value);ordine.forEach(function(k){if(info[k].tipo==='raster'){over[k].setOpacity(opR);}});};}
  }
  legG.on('add',function(){legCtl=L.control({position:'bottomleft'});legCtl.onAdd=function(){var d=L.DomUtil.create('div','edh-box edh-leg');L.DomEvent.disableClickPropagation(d);return d;};legCtl.addTo(map);legenda();});
  legG.on('remove',function(){if(legCtl){legCtl.remove();legCtl=null;}});
  over['Legenda']=legG;
  L.control.layers(base,over,{collapsed:false,position:'topright'}).addTo(map);
  legG.addTo(map);
  map.on('overlayadd overlayremove',function(){legenda();sincPannello();});
  // pannello dei filtri
  var pan=null;
  function sincPannello(){if(!pan){return;}pan.querySelectorAll('input[data-cat]').forEach(function(x){x.checked=map.hasLayer(cat[x.getAttribute('data-cat')].g);});
    pan.querySelectorAll('span[data-n]').forEach(function(s){var c=cat[s.getAttribute('data-n')];s.textContent=c.vis+'/'+c.c.punti.length;});}
  function aggiorna(c){riempi(c);legenda();sincPannello();}
  if((D.categorie||[]).length){
    var pc=L.control({position:'topright'});
    pc.onAdd=function(){
      var d=L.DomUtil.create('div','edh-box edh-ui');pan=d;L.DomEvent.disableClickPropagation(d);L.DomEvent.disableScrollPropagation(d);
      var h='<h4>Punti di interesse</h4><button data-a="tutti">Tutti</button><button data-a="nessuno">Nessuno</button>';
      h+='<label>Entro <select data-a="dist"><option value="">tutto l\'intorno</option>'+D.distanze_m.map(function(m){return '<option value="'+m+'">'+(m===0?'dentro le zone':m+' m dalle zone')+'</option>';}).join('')+'</select></label>';
      var gruppo=null;
      D.categorie.forEach(function(c){
        if(c.gruppo!==gruppo){gruppo=c.gruppo;h+='<div style="margin-top:5px"><b>'+gruppo+'</b></div>';}
        h+='<label><input type="checkbox" data-cat="'+c.id+'"><span class="edh-dot" style="background:'+c.colore+'"></span>'+c.nome+' <span data-n="'+c.id+'"></span></label>';
        if(c.tipi.length>1){h+='<details><summary>tipi</summary>'+c.tipi.map(function(t,j){return '<label><input type="checkbox" data-tc="'+c.id+'" data-t="'+j+'" checked> '+t+'</label>';}).join('')+'</details>';}
      });
      d.innerHTML=h;
      d.querySelector('button[data-a=tutti]').onclick=function(){D.categorie.forEach(function(c){cat[c.id].tipoOff={};d.querySelectorAll('input[data-tc="'+c.id+'"]').forEach(function(x){x.checked=true;});riempi(c);if(!map.hasLayer(cat[c.id].g)){map.addLayer(cat[c.id].g);}});legenda();sincPannello();};
      d.querySelector('button[data-a=nessuno]').onclick=function(){D.categorie.forEach(function(c){if(map.hasLayer(cat[c.id].g)){map.removeLayer(cat[c.id].g);}});};
      d.querySelector('select[data-a=dist]').onchange=function(){filtro.maxd=this.value===''?null:parseFloat(this.value);D.categorie.forEach(function(c){riempi(c);});legenda();sincPannello();};
      d.querySelectorAll('input[data-cat]').forEach(function(x){x.onchange=function(){var g=cat[this.getAttribute('data-cat')].g;if(this.checked){map.addLayer(g);}else{map.removeLayer(g);}};});
      d.querySelectorAll('input[data-tc]').forEach(function(x){x.onchange=function(){var c=cat[this.getAttribute('data-tc')];c.tipoOff[this.getAttribute('data-t')]=!this.checked;aggiorna(c.c);};});
      return d;
    };
    pc.addTo(map);sincPannello();
  }
  // titolo e avvertenza dentro la mappa (compaiono nel PNG)
  var tt=L.DomUtil.create('div','edh-title',map.getContainer());tt.textContent=D.titolo;
  if(D.avvertenza){var aw=L.control({position:'bottomright'});aw.onAdd=function(){var d=L.DomUtil.create('div','edh-box edh-warn');d.textContent=D.avvertenza;return d;};aw.addTo(map);}
  __SCALA__.addTo(map);
  map.fitBounds(D.bounds);
  // pulsante PNG
  function shot(){
    try{L.simpleMapScreenshoter({position:'topleft',screenName:D.nome_png,cropImageByInnerWH:true,hideElementsWithSelectors:['.leaflet-control-zoom','.leaflet-control-layers','.edh-ui','.leaflet-control-simpleMapScreenshoter']}).addTo(map);}
    catch(e){edhErr('Pulsante PNG non disponibile: '+e.message);}
  }
  if(D.png===false){}
  else if(typeof L.simpleMapScreenshoter==='function'){shot();}
  else{edhCarica('__SJS2__',function(e){if(!(e instanceof Error)&&typeof L.simpleMapScreenshoter==='function'){shot();}else{edhErr('Pulsante PNG non disponibile: plugin non caricato (unpkg.com, cdn.jsdelivr.net).');}});}
  window.edhMappa=map;window.edhStato={cat:cat,filtro:filtro};
}
"""
