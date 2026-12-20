# -*- coding: utf-8 -*-
"""Fotos de los actores desde Wikipedia / Wikimedia Commons (licencias libres, con atribución).

Para cada actor de datos/datos.json busca su artículo en la Wikipedia en español (y en inglés si no está),
verifica que sea el dirigente cordobés y no un homónimo, baja la foto a web/fotos/<slug>.<ext> y guarda
en datos/fotos.json: {slug: {archivo, pagina, autor, licencia, licencia_url, descripcion}}.

Solo busca las que faltan; con --todos las revisa a todas. No necesita credenciales.
Uso: python fotos.py   (después: python armar.py)
"""
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
DESTINO = DATOS / "fotos.json"
CARPETA = RAIZ / "web" / "fotos"
UA = "termometro-cordoba/1.0 (tablero interno; contacto via GitHub)"
ANCHO = 400
# Grupos o entradas dobles: no tienen una sola cara.
SIN_FOTO = {"juan-negri",  # Wikipedia solo tiene a un homónimo chileno
            "tercera-via-radical", "intendentes-radicales", "mesa-g6-del-gran-cordoba", "sindicatos-y-universidades",
            "laura-rodriguez-machado-y-carmen-alvarez-rivero"}
# Títulos exactos cuando el nombre corto lleva a otra persona o a una desambiguación.
TITULOS = {"ramon-mestre": "Ramón Javier Mestre", "pablo-carro": "Pablo Carro (político)", "luis-juez": "Luis Juez",
           "omar-ruiz": "Omar Ruiz (político)", "edgar-bruno": "Edgar Bruno (político)"}
PISTAS_CBA = ("córdoba", "cordob", "río cuarto", "san francisco", "villa carlos paz", "canals", "la calera")
PISTAS_POL = ("polític", "politic", "diputad", "senador", "senator", "intendent", "legislad", "gobernador", "governor",
              "vicegobernador", "concejal", "ministr", "dirigent", "abogad", "sindical", "partido", "party", "funcionari")


def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    out = "".join(c if c.isalnum() else "-" for c in s)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


class NoExiste(Exception):
    pass


def pedir(url, binario=False):
    """GET con pausa (Wikimedia limita el ritmo) y reintentos ante 429 o errores de servidor."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/octet-stream" if binario else "application/json"})
    for espera in (0, 5, 15, 40):
        if espera:
            time.sleep(espera)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                datos = r.read()
            time.sleep(0.8)
            return datos if binario else json.loads(datos.decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NoExiste(url)
            if e.code not in (429, 500, 502, 503):
                raise
    raise RuntimeError(f"Wikimedia no respondió ({url})")


def resumen_wiki(idioma, titulo):
    url = f"https://{idioma}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(titulo.replace(' ', '_'))}?redirect=true"
    try:
        return pedir(url)
    except NoExiste:
        return None


def buscar_wiki(idioma, nombre):
    """Búsqueda por texto cuando el título exacto no existe."""
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": f"{nombre} Córdoba", "srlimit": 3, "format": "json"})
    try:
        r = pedir(f"https://{idioma}.wikipedia.org/w/api.php?{q}")
        return [h["title"] for h in r.get("query", {}).get("search", [])]
    except NoExiste:
        return []


def plano(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def es_el_actor(pagina, nombre):
    if not pagina or pagina.get("type") != "standard":
        return False
    texto = " ".join(str(pagina.get(k, "")) for k in ("title", "description", "extract")).lower()
    extracto = (pagina.get("extract") or "").lower()
    if re.search(r"\b(fue|was) (un|una|an?) ", extracto[:200]):
        return False  # persona fallecida: homónimo
    apellido = plano(nombre.split()[-1])
    titulo = plano(pagina.get("title", ""))
    mismo_nombre = plano(nombre) == re.sub(r"\s*\(.*\)$", "", titulo)
    politico = any(p in texto for p in PISTAS_POL) and ("argentin" in texto)
    return apellido in titulo and politico and (mismo_nombre or any(p in texto for p in PISTAS_CBA))


def metadatos_commons(url_original):
    """Autor y licencia desde Commons, a partir de la URL del archivo."""
    nombre = urllib.parse.unquote(url_original.rsplit("/", 1)[-1])
    q = urllib.parse.urlencode({"action": "query", "titles": f"File:{nombre}", "prop": "imageinfo", "iiprop": "extmetadata", "format": "json"})
    try:
        r = pedir(f"https://commons.wikimedia.org/w/api.php?{q}")
        paginas = r.get("query", {}).get("pages", {})
        info = next(iter(paginas.values())).get("imageinfo", [{}])[0].get("extmetadata", {})
    except Exception:
        info = {}
    limpiar = lambda s: re.sub(r"\[\S+ ([^\]]+)\]", r"\1", re.sub(r"<[^>]+>", "", s or "")).strip()
    return {
        "archivo_commons": nombre,
        "autor": limpiar(info.get("Artist", {}).get("value", "")),
        "licencia": limpiar(info.get("LicenseShortName", {}).get("value", "")),
        "licencia_url": limpiar(info.get("LicenseUrl", {}).get("value", "")),
    }


def foto_de(actor):
    nombre = actor["nombre"]
    candidatos = []
    if slug(nombre) in TITULOS:
        candidatos.append(("es", TITULOS[slug(nombre)]))
    for idioma in ("es", "en"):
        candidatos.append((idioma, nombre))
        candidatos += [(idioma, t) for t in buscar_wiki(idioma, nombre)[:2]]
    vistos = set()
    for idioma, titulo in candidatos:
        if (idioma, titulo) in vistos:
            continue
        vistos.add((idioma, titulo))
        pagina = resumen_wiki(idioma, titulo)
        if not es_el_actor(pagina, nombre):
            continue
        img = pagina.get("thumbnail") or {}
        orig = pagina.get("originalimage") or {}
        if not img.get("source"):
            return None, pagina
        fuente = img["source"].split("?")[0]
        return {"fuente": fuente, "original": (orig.get("source") or img["source"]).split("?")[0], "pagina": pagina["content_urls"]["desktop"]["page"],
                "descripcion": pagina.get("description", "")}, pagina
    return None, None


def main(argv):
    base = json.loads((DATOS / "datos.json").read_text(encoding="utf-8"))
    salida = json.loads(DESTINO.read_text(encoding="utf-8")) if DESTINO.exists() else {"actualizado": None, "fotos": {}, "sin_foto": []}
    fotos = salida.setdefault("fotos", {})
    revisados = set(salida.get("sin_foto", []))
    CARPETA.mkdir(parents=True, exist_ok=True)
    todos = "--todos" in argv
    nuevas = 0
    for a in base.get("actores", []):
        s = slug(a["nombre"])
        if s in SIN_FOTO or (not todos and (s in fotos or s in revisados)):
            continue
        print(f"- {a['nombre']}")
        try:
            f, pagina = foto_de(a)
        except Exception as e:
            print(f"   error: {e}")
            continue
        if not f:
            print("   sin foto" + (" (artículo sin imagen)" if pagina else " (sin artículo verificable)"))
            revisados.add(s)
            continue
        ext = f["original"].rsplit(".", 1)[-1].lower()
        ext = "jpg" if ext in ("jpg", "jpeg") else ext
        try:
            datos = pedir(f["fuente"], binario=True)
        except Exception as e:
            print(f"   no se pudo bajar: {e}")
            continue
        archivo = f"fotos/{s}.{ext}"
        (RAIZ / "web" / archivo).write_bytes(datos)
        fotos[s] = {"archivo": archivo, "pagina": f["pagina"], "descripcion": f["descripcion"], **metadatos_commons(f["original"])}
        nuevas += 1
        print(f"   OK {archivo} · {fotos[s]['licencia'] or 'licencia s/d'} · {fotos[s]['autor'][:50]}")
    salida["sin_foto"] = sorted(revisados - set(fotos))
    salida["actualizado"] = date.today().isoformat()
    DESTINO.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Listo: {nuevas} fotos nuevas, {len(fotos)} en total; sin foto: {len(salida['sin_foto'])}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
