# -*- coding: utf-8 -*-
"""Baja lo que se actualiza solo: economía (datos.gob.ar / INDEC) y prensa (Google Noticias).

Escribe datos/economia.json y datos/prensa.json. Si una fuente falla, deja el archivo anterior.
Uso: python actualizar.py   (después: python armar.py)
"""
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
UA = {"User-Agent": "Mozilla/5.0 (termometro-cordoba; uso interno)"}

# Nota: las series 45.2_ECTDTGC_0_T_46 (desempleo Gran Córdoba) y 64.2_POBLACION_NUA_0_0_41_96
# (pobreza personas Gran Córdoba) figuran en el catálogo pero la API devuelve cero filas (19/12/2026).
# Si vuelven a tener datos, agregarlas acá con escala 100.
SERIES = [
    {"id": "44.2_ECTETGC_0_T_43", "clave": "empleo", "titulo": "Empleo, Gran Córdoba", "unidad": "% de la población total", "frec": "trimestral", "ultimos": 12, "escala": 100},
    {"id": "63.2_HOGARES_PONUA_0_0_40_49", "clave": "pobreza_hogares", "titulo": "Pobreza (hogares), Gran Córdoba", "unidad": "% de los hogares", "frec": "semestral", "ultimos": 10, "escala": 100},
    {"id": "145.3_INGNACUAL_DICI_M_38", "clave": "ipc_nacional", "titulo": "Inflación mensual, país", "unidad": "% mensual", "frec": "mensual", "ultimos": 13, "escala": 100},
    {"id": "145.3_INGPAMANA_DICI_M_15", "clave": "ipc_pampeana", "titulo": "Inflación mensual, región Pampeana", "unidad": "% mensual", "frec": "mensual", "ultimos": 14, "escala": 1, "variacion": True},
]

BUSQUEDAS = [
    "encuesta Córdoba gobernador 2027",
    "Llaryora encuesta",
    "Córdoba elecciones 2027 Bornoroni OR \"De Loredo\" OR Juez",
    "Kicillof Córdoba",
]


def leer(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def serie(s):
    url = f"https://apis.datos.gob.ar/series/api/series/?ids={s['id']}&format=json&last={s['ultimos']}"
    d = json.loads(leer(url))
    puntos = []
    for fecha, valor in d["data"]:
        if valor is None:
            continue
        puntos.append([fecha, round(valor * s["escala"], 2)])
    if s.get("variacion"):
        v = []
        for (f0, a), (f1, b) in zip(puntos, puntos[1:]):
            v.append([f1, round((b / a - 1) * 100, 2)])
        puntos = v
    meta = d.get("meta", [{}, {}])
    fuente = ""
    try:
        fuente = meta[1]["dataset"]["source"]
    except Exception:
        fuente = "INDEC"
    return {"clave": s["clave"], "id": s["id"], "titulo": s["titulo"], "unidad": s["unidad"], "frecuencia": s["frec"], "fuente": fuente, "puntos": puntos}


def economia():
    out = {"actualizado": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "series": []}
    for s in SERIES:
        try:
            r = serie(s)
            if not r["puntos"]:
                raise RuntimeError("la API devolvió cero filas")
            out["series"].append(r)
            print("  ok", s["clave"], r["puntos"][-1])
        except Exception as e:
            print("  FALLÓ", s["clave"], e)
    if len(out["series"]) < 2:
        raise RuntimeError("muy pocas series")
    return out


def prensa():
    items = {}
    for q in BUSQUEDAS:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "es-419", "gl": "AR", "ceid": "AR:es-419"})
        try:
            raiz = ET.fromstring(leer(url))
        except Exception as e:
            print("  FALLÓ búsqueda", q, e)
            continue
        for it in raiz.iter("item"):
            titulo = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            fecha = it.findtext("pubDate") or ""
            fuente = it.findtext("source") or ""
            if not titulo or not link:
                continue
            # Google pone " - Medio" al final del título
            m = re.match(r"^(.*)\s-\s([^-]{2,60})$", titulo)
            if m and not fuente:
                titulo, fuente = m.group(1), m.group(2)
            elif m and fuente and m.group(2).strip() == fuente.strip():
                titulo = m.group(1)
            try:
                f = parsedate_to_datetime(fecha).astimezone(timezone.utc)
            except Exception:
                continue
            clave = titulo.lower()[:80]
            if clave in items:
                continue
            items[clave] = {"titulo": titulo, "fuente": fuente.strip(), "fecha": f.strftime("%Y-%m-%d"), "url": link, "busqueda": q}
    lista = sorted(items.values(), key=lambda x: x["fecha"], reverse=True)[:40]
    if len(lista) < 3:
        raise RuntimeError("muy pocas notas")
    return {"actualizado": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "items": lista}


def guardar(nombre, fn):
    destino = DATOS / nombre
    try:
        d = fn()
        destino.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"OK {nombre}")
        return True
    except Exception as e:
        print(f"NO se actualizó {nombre}: {e}" + ("" if destino.exists() else " (y no hay versión anterior)"))
        return False


if __name__ == "__main__":
    print("Economía")
    a = guardar("economia.json", economia)
    print("Prensa")
    b = guardar("prensa.json", prensa)
    sys.exit(0 if (a or b) else 1)
