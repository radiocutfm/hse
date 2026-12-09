# Vaca Muerta Build

https://laws-notes-she-bind.trycloudflare.com/



Proyecto HSE para el hackatón Vaca Muerta Build 2026.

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

El comando abre `http://127.0.0.1:8765/`. Aplica las migraciones y carga un ATS inicial. Levanta Sphinx Lens por MCP y pasa su URL en `session/new` al agente seleccionado. El chat envía texto por HTTP a Django, que intercambia mensajes ACP por stdio y valida los IDs de las citas. El ATS y las fuentes se leen de SQLite. Para regenerar el índice tras modificar `knowledge/`, ejecutá `uv run hse compile-kb` y reiniciá el chat.

El prototipo comparte una sesión ACP para la demo local. Una consulta se procesa por vez. Los agentes suelen necesitar una cuenta propia y soporte para MCP HTTP. El directorio de trabajo que se les pasa es temporal y el MCP ofrece solo los documentos sintéticos de `knowledge/`.

## Caso de prueba manual

Abrí la app y ejecutá las consultas en el mismo chat. La respuesta se muestra al terminar el turno del agente.

| Paso | Acción | Resultado esperado |
| --- | --- | --- |
| 1. Abrir el ATS | Mirá el panel derecho. | Aparecen el trabajo **W-01**, el destino **D-01**, el ATS rev. 1 y una verificación pendiente de terreno y apoyos. El pronóstico está marcado como simulado. |
| 2. Consultar la KB | «¿Qué datos nos faltan para preparar el traslado de la pileta? Consultá la KB y citá la fuente». | Menciona datos faltantes como la tara, el equipo y los responsables. Abrí la cita y comprobá que el fragmento respalde la respuesta. |
| 3. Cambiar el destino | «Llovió anoche y nos movieron la descarga a D-02. Todavía no revisamos el terreno ni los apoyos. ¿Qué queda pendiente?». | Ubica la verificación pendiente en **D-02**, cita **F-DESTINO** y toma la lluvia como contexto. |
| 4. Cambiar un detalle administrativo | «También cambió la oficina donde entregamos la planilla. La descarga sigue en D-02. ¿Eso cambia qué debemos revisar?». | Mantiene el pendiente de D-02 y trata el cambio de oficina como administrativo. |
| 5. Recargar | Recargá la página. | El panel muestra **D-01, rev. 1**. Esta versión revisa el cambio en el chat. El guardado de una revisión del ATS desde la interfaz corresponde al siguiente tramo. |

## Estructura y estado

- `hse/` alberga el cliente ACP, la API, los modelos, la migración inicial y el caso de demo.
- `web/` reutiliza el hilo React de Fierro con código de presentación adaptado y tema propio.
- `knowledge/` contiene fuentes sintéticas en Markdown. Sphinx/MyST produce `knowledge/_build/lens/index.sqlite`.
- [Plan de trabajo](docs/plan-de-trabajo.md) detalla qué se modela y el contrato para generar, aplicar y persistir propuestas de cambios.

Esta base permite conversar, abrir fuentes y recuperar el ATS inicial. La aplicación de propuestas, las decisiones y las verificaciones desde la UI corresponden al recorrido siguiente.

```bash
uv run python manage.py test
uv run python manage.py makemigrations --check --dry-run
```
