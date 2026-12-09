# Vaca Muerta Build

Proyecto HSE para el hackatón Vaca Muerta Build 2026.

**Demo en línea:** [laws-notes-she-bind.trycloudflare.com](https://laws-notes-she-bind.trycloudflare.com), con la [presentación](https://laws-notes-she-bind.trycloudflare.com/slides). Es un túnel temporal a la app que corre en nuestra máquina: funciona mientras esté encendida.

La [wiki del proyecto](https://github.com/radiocutfm/vacamuertabuild/wiki) reúne la propuesta de Mile, el análisis de Martín, el glosario y el plan de trabajo.

## Ejecutar el prototipo

Requiere Python 3.12 o posterior, `uv`, Node 22 o posterior y un agente ACP local con su proveedor configurado.

```bash
uv sync
npm --prefix web ci
npm --prefix web run build
uv run hse compile-kb
uv run hse chat --agent npx --yes @agentclientprotocol/codex-acp@2.9.0
```

Con un adaptador ya instalado, usá su ejecutable después de `--agent`. Por ejemplo, `--agent opencode acp`. Opciones de la app como `--port` y `--no-browser` van antes de `--agent`.

El comando abre `http://127.0.0.1:8765/`. Aplica las migraciones y carga un ATS inicial. Levanta Sphinx Lens por MCP y pasa su URL en `session/new` al agente seleccionado. El chat envía texto por HTTP a Django, que intercambia mensajes ACP por stdio y valida los IDs de las citas. El ATS y las fuentes se leen de SQLite. Al iniciar, si la revisión actual todavía no tiene un ATS de referencia, se importa una copia del Markdown local. Las nuevas revisiones conservan el vínculo a esa copia. Para regenerar el índice tras modificar `knowledge/`, ejecutá `uv run hse compile-kb` y reiniciá el chat.

Cada ATS tiene un chat compartido y una sesión ACP. Django guarda los mensajes y las respuestas en SQLite y procesa una consulta por vez. Los agentes suelen necesitar una cuenta propia y soporte para MCP HTTP. El directorio de trabajo que se les pasa es temporal y el MCP ofrece solo los documentos sintéticos de `knowledge/`. Cada consulta le envía al agente el ATS guardado, así que importá una copia sin datos de empresas ni personas.

El primer arranque crea las cuentas de demo. Configurá las contraseñas en otra terminal usando la misma base del servidor.

```bash
uv run python manage.py changepassword responsable
uv run python manage.py changepassword campo
```

Para dictar los mensajes, guardá la clave de ElevenLabs en `.local/elevenlabs.key` (git lo ignora) o iniciá el chat con `ELEVENLABS_API_KEY` en el entorno. El botón del micrófono graba hasta 90 segundos. Django envía el audio a ElevenLabs Speech to Text (`scribe_v2`, español; se cambia con `ELEVENLABS_STT_MODEL`) y envía el texto al chat como un mensaje escrito. La respuesta a un mensaje dictado se escucha en voz alta (`eleven_flash_v2_5`; la voz se cambia con `ELEVENLABS_VOICE_ID`). La clave no llega al navegador. Sin clave, el botón no aparece.

Abrí dos perfiles de navegador, o una ventana normal y otra de incógnito. Entrá al mismo ATS como `responsable` y como `campo`. Ambos pueden escribir en el chat. **Responsable** acepta, edita o rechaza las propuestas. **Responsable de operación en campo** reporta cambios y registra los resultados de las verificaciones.

## Presentación

La presentación del pitch está en `http://127.0.0.1:8790/slides` (o el puerto que uses), servida por la misma app desde `slides/`. Flechas, espacio o clic para avanzar, y **F** para pantalla completa.

## Caso de prueba manual

Abrí el mismo ATS con las dos cuentas. Los mensajes muestran quién los escribió y las respuestas del chat se identifican como **Agente IA**.

| Paso | Acción | Resultado esperado |
| --- | --- | --- |
| 1. Elegir el ATS | En el inicio, abrí **Traslado de una pileta de lodo vacía**. | Aparecen **W-01**, **D-01**, la revisión 1 y el ATS completo de referencia si se importó desde `knowledge/ats-pileta-general.md`. |
| 2. Consultar el ATS | Desde cualquiera de las cuentas, preguntá qué hay que confirmar al llegar al destino. | Ambas ven la consulta y la respuesta. Tocá **Ver en el ATS** para abrir el paso citado. |
| 3. Cambiar el destino | Como `campo`, escribí «Nos movieron la descarga a D-02. Todavía no revisamos el terreno ni los apoyos». | Las dos cuentas ven la propuesta con el antes, el después y una cita textual del paso 9. |
| 4. Guardar el cambio | Como `responsable`, aceptá la propuesta o editá el texto antes de guardarla. | El encabezado muestra **D-02**, revisión 2 y **Sin verificar**. Ambas cuentas ven el cambio aceptado. |
| 5. Avisar el inicio | Como `campo`, escribí «Iniciamos la operación» o usá **Avisar inicio**. | El chat muestra todos los pasos de la revisión vigente. Campo puede completar el primero y el resto se habilita en orden. |
| 6. Completar y cerrar | Registrá cada resultado como `campo`. Para un desvío, ingresá una nota. | Al completar el último paso, el agente pide observaciones. Campo guarda el comentario o elige **Sin observaciones**. Ambas cuentas ven los resultados después de recargar. |

### Consultar el clima

Desde cualquiera de las cuentas, preguntá por el tiempo en lenguaje natural. Por ejemplo, «¿Hubo precipitaciones en la locación?» o «¿Cuál fue el acumulado pluvial del día anterior?». El agente consulta la herramienta MCP `lluvia_ayer` y muestra **18 mm de lluvia acumulada ayer**, con la fecha local, la ubicación y un enlace a la fuente simulada. Como Campo, podés seguir con «Revisemos el ATS por esa lluvia». El agente puede proponer verificaciones con una cita del ATS y la fuente meteorológica. Responsable decide si se guarda una revisión y Campo registra el resultado.

### Consultar el fundamento de una revisión

Como Campo en W-01, probá «Llovió anoche. La descarga pasó de D-01 a D-02 y todavía no revisamos el terreno ni los apoyos. ¿Qué queda por verificar y qué procedimiento lo respalda?». El [caso A de Transpile](knowledge/transpile/ejemplos.md#caso-a-destino-cambiado-despues-de-lluvia) muestra las búsquedas MCP y las fuentes esperadas.

## Estructura y estado

- `hse/` alberga el cliente ACP, la API, los modelos, la migración inicial y el caso de demo.
- `web/` reutiliza el hilo React de Fierro con código de presentación adaptado y tema propio.
- `knowledge/` contiene fuentes sintéticas y los dos ATS de la demo, sin datos de empresas ni personas, en Markdown. Los ATS quedan fuera del índice de Lens. Sphinx/MyST produce `knowledge/_build/lens/index.sqlite`.
- [Plan de trabajo](docs/plan-de-trabajo.md) detalla qué se modela y el contrato para generar, aplicar y persistir propuestas de cambios.

En la demo, el agente elige qué partes del ATS hay que volver a verificar cuando la cuadrilla informa un cambio de lugar, equipo, personas, carga o clima. Cada parte lleva una frase textual que el servidor comprueba. Aceptar o guardar una edición crea una revisión, deja esas partes sin verificar y conserva los controles del ATS. Si cambia el lugar, también se vuelve a verificar lo revisado en el anterior. Cada operación registra sus propias comprobaciones para la revisión iniciada. Si se aprueba una revisión nueva, Campo avisa el inicio con esa revisión. En el admin, **ATS completos** muestra las copias guardadas en modo de solo lectura.

```bash
uv run python manage.py test
uv run python manage.py makemigrations --check --dry-run
```
