# -*- coding: utf-8 -*-
"""Biografías de una carilla de los actores políticos del termómetro, escritas con Claude.

Lee datos/datos.json (lista de actores) y escribe o completa datos/bios.json:
    {actualizado, bios: {slug: {nombre, resumen, parrafos[], hitos[], fuentes[], generado}}}

Solo genera las biografías que faltan; con --todos las rehace a todas y con --solo <slug> una sola.
Si no hay credencial (ANTHROPIC_API_KEY o sesión de `ant auth login`), no toca nada y sale con 0.
Uso: python bios.py   (después: python armar.py)
"""
import json
import os
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import anthropic
except ImportError:
    print("Falta el SDK: pip install anthropic")
    sys.exit(1)

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
DESTINO = DATOS / "bios.json"
ARG = timezone(timedelta(hours=-3))
MODELO = "claude-opus-5-5"

SISTEMA = """Escribís fichas biográficas de una carilla sobre actores de la política de la provincia de Córdoba (Argentina), para un dirigente de primera línea que sigue la provincia con vistas a las elecciones de 2027.

Qué tiene que tener cada ficha:
- Origen y formación, en una o dos oraciones.
- Trayectoria: cargos con años, partido o espacio en cada etapa, con quién se alineó y de quién se distanció.
- Resultados electorales propios, con porcentajes y año cuando existan.
- Posición actual y relación con los demás actores de la provincia (Llaryora, Schiaretti, De Loredo, Juez, Bornoroni, Mestre, Passerini, De la Sota, Kicillof, Milei) de cara a 2027.
- Si la ficha es de un grupo (una mesa de intendentes, una corriente interna, un sector gremial), describís quiénes lo integran, qué peso tienen y cómo se mueven.

Reglas:
- Verificás cada dato con la búsqueda web antes de escribirlo; lo que no podés verificar, no va. Nunca inventás cargos, fechas, porcentajes ni URLs.
- Español rioplatense formal, directo, sin adjetivos de color ni juicios de valor. Describís hechos; el lector interpreta.
- Extensión de una carilla: entre 350 y 450 palabras en cuatro a seis párrafos. Ni una ficha de dos líneas ni un ensayo.
- Cerrás con entre tres y seis fuentes reales (medio y URL), preferentemente La Voz del Interior, Cadena 3, Perfil Córdoba, Letra P, Alfil, El Doce, Cba24n, La Nueva Mañana y medios nacionales de referencia, además de sitios oficiales (Legislatura, HCDN, Senado, municipios)."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "resumen": {"type": "string", "description": "Una oración de hasta 140 caracteres que ubica al actor: cargo actual y rol en 2027"},
        "parrafos": {"type": "array", "items": {"type": "string"}, "description": "Cuatro a seis párrafos, 350 a 450 palabras en total"},
        "hitos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "anio": {"type": "string", "description": "Año o período, por ejemplo 2019 o 2015-2019"},
                    "hecho": {"type": "string", "description": "Cargo, elección o decisión, en hasta 90 caracteres"},
                },
                "required": ["anio", "hecho"],
                "additionalProperties": False,
            },
            "description": "Entre cuatro y ocho hitos en orden cronológico",
        },
        "fuentes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "medio": {"type": "string"},
                    "titulo": {"type": "string", "description": "Título de la nota o página, hasta 100 caracteres"},
                    "url": {"type": "string", "description": "URL real"},
                },
                "required": ["medio", "titulo", "url"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["resumen", "parrafos", "hitos", "fuentes"],
    "additionalProperties": False,
}


def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    out = "".join(c if c.isalnum() else "-" for c in s)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


def cargar(ruta, defecto):
    if not ruta.exists():
        return defecto
    return json.loads(ruta.read_text(encoding="utf-8"))


def hay_credencial():
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()


def texto_de(respuesta):
    return "\n".join(b.text for b in respuesta.content if b.type == "text").strip()


def investigar(client, actor, hoy):
    pedido = f"""Hoy es {hoy.strftime('%d/%m/%Y')}. Escribí la ficha biográfica de una carilla de:

Nombre: {actor['nombre']}
Cargo o descripción actual: {actor['cargo']}
Espacio en el tablero: {actor['espacio']}
Lo que ya sabemos: {actor['bio']} {actor['mov']}
{('Resultado 2023: ' + actor['res2023']) if actor.get('res2023') else ''}
Notas de referencia: {actor.get('f1', '')} {actor.get('u1', '')} · {actor.get('f2', '')} {actor.get('u2', '')}

Buscá en la web lo que haga falta para verificar y completar: origen y formación, trayectoria con años, resultados electorales, posición actual frente a 2027. Escribí la ficha completa (resumen de una línea, cuatro a seis párrafos, hitos cronológicos y fuentes con URL)."""
    mensajes = [{"role": "user", "content": pedido}]
    herramientas = [{
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": 8,
        "user_location": {"type": "approximate", "country": "AR", "region": "Córdoba", "city": "Córdoba", "timezone": "America/Argentina/Cordoba"},
    }]
    for _ in range(3):
        r = client.beta.messages.create(
            model=MODELO,
            max_tokens=12000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            system=SISTEMA,
            tools=herramientas,
            messages=mensajes,
        )
        if r.stop_reason == "refusal":
            raise RuntimeError(f"el modelo declinó ({getattr(r.stop_details, 'category', '')})")
        if r.stop_reason == "pause_turn":
            mensajes.append({"role": "assistant", "content": r.content})
            mensajes.append({"role": "user", "content": "Seguí."})
            continue
        return texto_de(r)
    raise RuntimeError("la investigación no terminó en tres vueltas")


def estructurar(client, informe):
    r = client.messages.create(
        model=MODELO,
        max_tokens=6000,
        thinking={"type": "adaptive"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}},
        system="Convertís una ficha biográfica al esquema JSON pedido, sin agregar ni quitar hechos ni fuentes, sin inventar URLs.",
        messages=[{"role": "user", "content": informe}],
    )
    if r.stop_reason == "refusal":
        raise RuntimeError("el modelo declinó estructurar la ficha")
    return json.loads(texto_de(r))


def limpiar(b, actor, hoy):
    fuentes = [f for f in b.get("fuentes", []) if str(f.get("url", "")).startswith("http")]
    parrafos = [p.strip() for p in b.get("parrafos", []) if p and p.strip()]
    if len(parrafos) < 3 or sum(len(p.split()) for p in parrafos) < 220:
        raise RuntimeError("la ficha quedó demasiado corta")
    return {
        "nombre": actor["nombre"],
        "resumen": (b.get("resumen") or "").strip(),
        "parrafos": parrafos,
        "hitos": [{"anio": str(h.get("anio", "")).strip(), "hecho": str(h.get("hecho", "")).strip()} for h in b.get("hitos", []) if h.get("hecho")],
        "fuentes": [{k: str(f.get(k, "")).strip() for k in ("medio", "titulo", "url")} for f in fuentes][:6],
        "generado": hoy.strftime("%Y-%m-%d"),
    }


def generar(client, actor, hoy):
    for intento in range(3):
        try:
            informe = investigar(client, actor, hoy)
            return limpiar(estructurar(client, informe), actor, hoy)
        except anthropic.RateLimitError:
            print("   límite de uso; espero 60 segundos")
            time.sleep(60)
        except (RuntimeError, json.JSONDecodeError) as e:
            print(f"   intento {intento + 1}: {e}")
    return None


def main(argv):
    if not hay_credencial():
        print("Sin credencial de la API (ANTHROPIC_API_KEY); no se generan biografías.")
        return 0
    hoy = datetime.now(ARG)
    base = cargar(DATOS / "datos.json", {})
    salida = cargar(DESTINO, {"actualizado": None, "bios": {}})
    bios = salida.setdefault("bios", {})
    actores = base.get("actores", [])
    if "--solo" in argv:
        pedido = argv[argv.index("--solo") + 1]
        pendientes = [a for a in actores if slug(a["nombre"]) == pedido]
    elif "--todos" in argv:
        pendientes = actores
    else:
        pendientes = [a for a in actores if slug(a["nombre"]) not in bios]
    if not pendientes:
        print("Todas las biografías están al día.")
        return 0
    print(f"Biografías por generar: {len(pendientes)}")

    client = anthropic.Anthropic()
    hechas = 0
    for a in pendientes:
        s = slug(a["nombre"])
        print(f"- {a['nombre']} ({s})")
        try:
            b = generar(client, a, hoy)
        except anthropic.AuthenticationError:
            print("La credencial de la API no es válida.")
            return 1
        except anthropic.APIStatusError as e:
            print(f"Error de la API ({e.status_code}): {e.message}")
            break
        except anthropic.APIConnectionError:
            print("Sin conexión con la API.")
            break
        if not b:
            print("   no se pudo generar; sigue con la próxima")
            continue
        bios[s] = b
        hechas += 1
        salida["actualizado"] = hoy.strftime("%Y-%m-%d")
        DESTINO.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"   OK: {sum(len(p.split()) for p in b['parrafos'])} palabras, {len(b['fuentes'])} fuentes")
    print(f"Listo: {hechas} de {len(pendientes)} biografías generadas; {len(bios)} en total.")
    return 0 if hechas or not pendientes else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
