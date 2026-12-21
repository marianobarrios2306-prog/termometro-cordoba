# -*- coding: utf-8 -*-
"""Resumen diario de noticias políticas de Córdoba, seleccionadas con Claude.

Lee datos/prensa.json (titulares de Google Noticias como semilla) y datos/datos.json
(actores y agenda, para dar contexto), busca en la web con Claude y escribe datos/resumen.json:
    {fecha, generado, hay_novedades, titular, motivo, items[], historial[]}

Si no hay credencial (ANTHROPIC_API_KEY o sesión de `ant auth login`), no toca nada y sale con 0.
Uso: python resumen.py   (después: python armar.py)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import anthropic
except ImportError:
    print("Falta el SDK: pip install anthropic")
    sys.exit(1)

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
DESTINO = DATOS / "resumen.json"
ARG = timezone(timedelta(hours=-3))
MODELO = "claude-opus-5-5"
MAX_ITEMS = 6
DIAS_HISTORIAL = 14

SISTEMA = """Sos el analista político que prepara, cada mañana, el resumen de noticias para un dirigente de primera línea que sigue la política de la provincia de Córdoba (Argentina) con vistas a las elecciones de 2027.

Tu trabajo es seleccionar, no acumular. Incluís únicamente hechos nuevos de las últimas 24 a 48 horas que un dirigente necesita saber:
- candidaturas, alianzas, rupturas, internas y movimientos de los actores provinciales (Llaryora, Schiaretti, De Loredo, Juez, Bornoroni, Mestre, Passerini, De la Sota, intendentes, legisladores) y de los nacionales que juegan en Córdoba (Milei, Karina Milei, Kicillof, Massa, Bullrich);
- encuestas nuevas con datos concretos (consultora, fecha, cifras);
- decisiones del gobierno provincial o de la Legislatura con peso político (presupuesto, reforma electoral, fecha de elecciones, obras, conflictos con Nación);
- decisiones nacionales que afectan a Córdoba (fondos, coparticipación, obra pública, leyes votadas por cordobeses);
- conflictos gremiales, sociales o judiciales de escala provincial con efecto político;
- datos económicos oficiales de Córdoba (INDEC, Dirección de Estadística provincial) publicados en el período.

Dejás afuera: declaraciones sin hecho detrás, columnas de opinión, chicanas, hechos policiales, notas repetidas sobre lo mismo, actos de agenda sin consecuencia, y cualquier cosa que no cambie el cuadro político. Si nada supera ese umbral, decís que no hay novedades de relevancia: nunca inflás el día.

Reglas de forma:
- Escribís en español rioplatense formal, directo, sin adjetivos de color.
- Cada hecho lleva fecha, medio y la URL real de la nota que lo informa. Nunca inventás una URL ni una cifra; si no podés verificar algo, lo dejás afuera.
- Preferís medios cordobeses (La Voz del Interior, Cadena 3, Perfil Córdoba, Letra P Córdoba, Alfil, El Doce, Cba24n, Comercio y Justicia, La Nueva Mañana) y nacionales de referencia; usás la búsqueda web para verificar y completar los titulares que te pasan.
- "Por qué importa" explica qué está en juego, sin recomendar qué hacer.
- Como mucho seis hechos, ordenados del más al menos importante."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "hay_novedades": {"type": "boolean", "description": "false si ningún hecho supera el umbral de relevancia"},
        "titular": {"type": "string", "description": "Una oración de hasta 140 caracteres que resume el día; si no hay novedades, exactamente 'Sin novedades de relevancia'"},
        "motivo": {"type": "string", "description": "Si no hay novedades, una oración que diga qué se revisó y por qué nada califica; si hay novedades, cadena vacía"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "titulo": {"type": "string", "description": "Hecho concreto en hasta 90 caracteres, sin clickbait"},
                    "que_paso": {"type": "string", "description": "Una o dos oraciones con los hechos verificables, con fecha"},
                    "por_que_importa": {"type": "string", "description": "Una oración: qué está en juego para la política cordobesa"},
                    "fuente": {"type": "string", "description": "Nombre del medio"},
                    "url": {"type": "string", "description": "URL real de la nota"},
                    "fecha": {"type": "string", "description": "Fecha del hecho o de la nota, AAAA-MM-DD"},
                },
                "required": ["titulo", "que_paso", "por_que_importa", "fuente", "url", "fecha"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["hay_novedades", "titular", "motivo", "items"],
    "additionalProperties": False,
}


def cargar(nombre, defecto):
    p = DATOS / nombre
    if not p.exists():
        return defecto
    return json.loads(p.read_text(encoding="utf-8"))


def hay_credencial():
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    perfil = Path.home() / ".config" / "anthropic"
    return perfil.exists()


def texto_de(respuesta):
    return "\n".join(b.text for b in respuesta.content if b.type == "text").strip()


def investigar(client, hoy, semillas, contexto):
    pedido = f"""Hoy es {hoy.strftime('%A %d/%m/%Y')} (hora de Córdoba). Preparame el resumen del día.

Titulares de Google Noticias de los últimos días (semilla; verificalos y buscá lo que falte):
{semillas}

Contexto fijo del tablero (actores y agenda que ya se siguen):
{contexto}

Buscá en la web las novedades políticas de Córdoba de las últimas 24 a 48 horas, verificá cada hecho en la nota original y escribí el resumen: primero una línea con el titular del día, después cada hecho con título, qué pasó (con fecha), por qué importa, medio y URL. Si no hay nada relevante, decilo y explicá en una oración qué revisaste."""
    mensajes = [{"role": "user", "content": pedido}]
    herramientas = [{
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": 12,
        "user_location": {"type": "approximate", "country": "AR", "region": "Córdoba", "city": "Córdoba", "timezone": "America/Argentina/Cordoba"},
    }]
    for _ in range(4):
        r = client.beta.messages.create(
            model=MODELO,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            system=SISTEMA,
            tools=herramientas,
            messages=mensajes,
        )
        if r.stop_reason == "refusal":
            raise RuntimeError(f"el modelo declinó la consulta ({getattr(r.stop_details, 'category', '')})")
        if r.stop_reason == "pause_turn":
            mensajes.append({"role": "assistant", "content": r.content})
            mensajes.append({"role": "user", "content": "Seguí."})
            continue
        return texto_de(r)
    raise RuntimeError("la investigación no terminó en cuatro vueltas")


def estructurar(client, hoy, informe):
    r = client.messages.create(
        model=MODELO,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
        system="Convertís el informe de un analista al esquema JSON pedido, sin agregar ni quitar hechos, sin inventar URLs ni fechas. Las fechas van en AAAA-MM-DD; hoy es " + hoy.strftime("%Y-%m-%d") + ".",
        messages=[{"role": "user", "content": informe}],
    )
    if r.stop_reason == "refusal":
        raise RuntimeError("el modelo declinó estructurar el informe")
    return json.loads(texto_de(r))


def limpiar(res, hoy):
    items = []
    for it in res.get("items", []):
        url = str(it.get("url", "")).strip()
        if not url.startswith("http"):
            continue
        items.append({k: str(it.get(k, "")).strip() for k in ("titulo", "que_paso", "por_que_importa", "fuente", "url", "fecha")})
    items = items[:MAX_ITEMS]
    hay = bool(res.get("hay_novedades")) and bool(items)
    return {
        "fecha": hoy.strftime("%Y-%m-%d"),
        "generado": hoy.isoformat(timespec="minutes"),
        "modelo": MODELO,
        "hay_novedades": hay,
        "titular": (res.get("titular") or "").strip() if hay else "Sin novedades de relevancia",
        "motivo": (res.get("motivo") or "").strip() if not hay else "",
        "items": items if hay else [],
    }


def main():
    if not hay_credencial():
        print("Sin credencial de la API (ANTHROPIC_API_KEY); no se genera el resumen." + ("" if DESTINO.exists() else " Todavía no hay resumen."))
        return 0
    hoy = datetime.now(ARG)
    anterior = cargar("resumen.json", None)
    if anterior and anterior.get("fecha") == hoy.strftime("%Y-%m-%d") and "--forzar" not in sys.argv:
        print(f"El resumen de hoy ya existe ({anterior.get('titular')}); no se rehace. Usar --forzar para rehacerlo.")
        return 0
    prensa = cargar("prensa.json", {"items": []})
    base = cargar("datos.json", {})
    limite = (hoy - timedelta(days=3)).strftime("%Y-%m-%d")
    semillas = "\n".join(f"- {it['fecha']} · {it['fuente']}: {it['titulo']}" for it in prensa.get("items", []) if it.get("fecha", "") >= limite) or "- (sin titulares nuevos)"
    actores = ", ".join(f"{a['nombre']} ({a['espacio']})" for a in base.get("actores", []))
    agenda = "\n".join(f"- {a['fecha']}: {a['titulo']}" for a in base.get("agenda", []))
    contexto = f"Actores seguidos: {actores}\nAgenda:\n{agenda}"

    client = anthropic.Anthropic()
    try:
        informe = investigar(client, hoy, semillas, contexto)
        print("Informe del analista:\n" + informe[:1500] + ("..." if len(informe) > 1500 else ""))
        res = limpiar(estructurar(client, hoy, informe), hoy)
    except anthropic.AuthenticationError:
        print("La credencial de la API no es válida.")
        return 1
    except anthropic.RateLimitError:
        print("Límite de uso de la API; se deja el resumen anterior.")
        return 1
    except anthropic.APIStatusError as e:
        print(f"Error de la API ({e.status_code}): {e.message}")
        return 1
    except anthropic.APIConnectionError:
        print("Sin conexión con la API.")
        return 1
    except (RuntimeError, json.JSONDecodeError) as e:
        print(f"No se pudo generar el resumen: {e}")
        return 1

    historial = []
    if anterior:
        previos = [{k: anterior.get(k) for k in ("fecha", "hay_novedades", "titular", "items")}] + anterior.get("historial", [])
        historial = [h for h in previos if h.get("fecha") and h["fecha"] != res["fecha"]][:DIAS_HISTORIAL]
    res["historial"] = historial
    DESTINO.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK resumen.json: {res['titular']} ({len(res['items'])} hechos)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
