# Termómetro político · Córdoba

Página para el celular con las novedades del día, encuestas, series electorales, departamentos, actores con ficha, agenda y economía de Córdoba rumbo a 2027.

Publicada en GitHub Pages desde el repositorio `termometro-cordoba`; se actualiza sola todos los días a las 7:05 (hora argentina) con GitHub Actions.

## Secciones

1. **Termómetro**: las novedades del día, solo títulos, con "Ver más" que abre el resumen completo de una carilla (qué pasó, por qué importa, fuente). Debajo, los días anteriores y la agenda.
2. **Encuestas**: todo lo demoscópico junto, en cuatro solapas: Imagen, Gobernador, Presidente, Partidos.
3. **Histórico**: Elecciones (presidenciales, gobernador, diputados desde 1983) y Territorio (los 26 departamentos).
4. **Actores**: nombre y cargo; cada uno abre una ficha de una carilla (trayectoria, resultados, posición frente a 2027, hitos, última movida y fuentes).
5. **Más**: Economía, Prensa (todos los titulares) y Fuentes (fichas técnicas, qué se actualiza solo, qué quedó afuera).

## Archivos

- `datos/datos.json`: encuestas, series, departamentos, actores, agenda, fichas. Es lo único que se edita a mano.
- `datos/economia.json`: series del INDEC bajadas por `actualizar.py` (automático).
- `datos/prensa.json`: titulares de Google Noticias bajados por `actualizar.py` (automático).
- `datos/resumen.json`: resumen diario de noticias generado por `resumen.py` con Claude (automático).
- `datos/bios.json`: fichas de una carilla de cada actor, generadas por `bios.py` con Claude (automático; se guardan y solo se escriben las que faltan).
- `plantilla.html`: diseño y gráficos. Lee los datos del JSON incrustado.
- `armar.py`: valida `datos.json`, incrusta los cuatro JSON y genera `web/index.html` (una sola página, sin dependencias).
- `actualizar.py`: baja economía (API de series de datos.gob.ar) y prensa (RSS de Google Noticias).
- `resumen.py`: con el SDK de Anthropic, Claude Opus 5.5 busca en la web, verifica y selecciona las novedades relevantes; si no hay, deja "Sin novedades de relevancia". Guarda 14 días de historial.
- `bios.py`: para cada actor de `datos.json` sin ficha, Claude Opus 5.5 busca en la web, verifica y escribe una ficha de 350 a 450 palabras con hitos y fuentes. `python bios.py --todos` las rehace a todas; `--solo <slug>` una sola (el slug es el nombre en minúsculas sin acentos, con guiones).
- `iconos.py`: genera los íconos y el `manifest.webmanifest` (para "Agregar a pantalla de inicio").
- `.github/workflows/actualizar.yml`: la automatización (cron diario + publicación en Pages).
- `web/`: lo que se publica.

## Cómo funciona la actualización automática

Cada día a las 7:05 el workflow corre `actualizar.py`, `resumen.py`, `bios.py` y `armar.py`, guarda los JSON y el `index.html` en el repositorio y publica en Pages. Si una fuente falla, queda la versión anterior y la página lo indica.

El resumen diario y las fichas necesitan la clave de la API de Anthropic guardada como secreto `ANTHROPIC_API_KEY` en el repositorio (Settings → Secrets and variables → Actions). Sin la clave, esos pasos se saltan. Costo estimado: el resumen, dos llamadas por día (una con búsqueda web), del orden de centavos de dólar; las fichas, unos 30 centavos por actor, una sola vez cada una.

Para agregar un actor: sumarlo a `actores` en `datos.json` y hacer push; la ficha se escribe sola en la próxima corrida. Para rehacer una ficha: borrar su entrada en `datos/bios.json` y hacer push.

Para forzar una corrida: pestaña Actions → "Actualizar y publicar" → Run workflow.

## Cómo actualizar las encuestas (a mano)

1. Agregar la encuesta nueva en `datos/datos.json`:
   - ficha técnica en `fichas` (id, consultora, campo, casos, margen, modalidad, fuentes);
   - los números en `gobernador`, `mano_a_mano`, `presidencial`, `balotajes` o `imagen_ultima`, según corresponda;
   - si la consultora ya tiene serie en `series`, agregar el punto (fecha ISO del medio del campo).
2. Cambiar `actualizado`.
3. `python armar.py` (local, para revisar) y `git push`: el workflow vuelve a armar y publicar.

## Reglas de los datos

- Cada cifra viene de una nota de prensa con enlace. No se promedian consultoras.
- Colores por espacio: peronismo cordobés naranja `#D9730D`, LLA violeta `#6B3FA0`, UCR rojo `#C62828`, kirchnerismo celeste `#1587C2`, otros gris. Paleta validada para daltonismo (todas las parejas pasan).
- Los nombres de candidatos deben coincidir con los de `espacio_de` para que tomen el color.
- Lo que no tiene ficha o no se pudo verificar va en `excluidas`, no en los gráficos.
- Los gráficos tienen una sola escala; nunca dos ejes.

## Origen de los datos

- Encuestas: tablero "Tablero político Córdoba" (app de Claude, 19/12/2026) y relevamientos 04 y 07 del estudio del voto cordobés.
- Series electorales y departamentos: `Desktop\ESTRATEGIA PROVINCIAS\ESTUDIO VOTO CORDOBA\relevamiento\*.csv`.
- Economía: INDEC vía datos.gob.ar (ids de serie en `actualizar.py`). Las series 45.2_ECTDTGC_0_T_46 (desempleo) y 64.2_POBLACION_NUA_0_0_41_96 (pobreza personas) devuelven cero filas desde el 19/12/2026; agregarlas cuando vuelvan.
