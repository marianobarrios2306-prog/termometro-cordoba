# -*- coding: utf-8 -*-
"""Arma web/index.html a partir de plantilla.html y datos/datos.json.

Uso:  python armar.py
Después de cambiar datos/datos.json, correr esto y volver a publicar el index.html.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PLANTILLA = RAIZ / "plantilla.html"
DATOS = RAIZ / "datos" / "datos.json"
SALIDA = RAIZ / "web" / "index.html"


def validar(d):
    errores = []
    for g in d["gobernador"] + d["presidencial"]:
        for fila in g["filas"]:
            if not (0 <= fila[1] <= 100):
                errores.append(f"valor fuera de rango en {g['estudio']}: {fila}")
        if g["estudio"] not in {f["id"] for f in d["fichas"]} and g["estudio"] not in ("expl-dic", "feed-oct", "zeta-sep", "maya-nov"):
            errores.append(f"estudio sin ficha: {g['estudio']}")
    for s in d["series"]:
        fechas = [p["fecha"] for p in s["puntos"]]
        if fechas != sorted(fechas):
            errores.append(f"serie {s['id']} con fechas desordenadas")
    if len(d["departamentos"]["filas"]) != 26:
        errores.append("deben ser 26 departamentos")
    return errores


def opcional(nombre):
    """Archivos que genera actualizar.py / resumen.py; si no están, la página lo indica."""
    p = DATOS.parent / nombre
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"AVISO: {nombre} no es JSON válido ({e}); se omite")
        return None


def main():
    d = json.loads(DATOS.read_text(encoding="utf-8"))
    errores = validar(d)
    d["economia"] = opcional("economia.json")
    d["prensa"] = opcional("prensa.json")
    d["resumen"] = opcional("resumen.json")
    d["bios"] = opcional("bios.json")
    d["fotos"] = opcional("fotos.json")
    if errores:
        print("ERRORES en datos.json:")
        for e in errores:
            print("  -", e)
        sys.exit(1)
    plantilla = PLANTILLA.read_text(encoding="utf-8")
    marca = "/*__DATOS__*/null"
    if marca not in plantilla:
        print("La plantilla no tiene la marca de datos.")
        sys.exit(1)
    compacto = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = plantilla.replace(marca, compacto)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(html, encoding="utf-8")
    extras = ", ".join(k for k in ("economia", "prensa", "resumen", "bios", "fotos") if d[k]) or "ninguno"
    print(f"OK: {SALIDA} ({len(html)//1024} KB), datos al {d['actualizado']}; archivos automáticos: {extras}")


if __name__ == "__main__":
    main()
