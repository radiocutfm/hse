# Vaca Muerta Build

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

El comando abre `http://127.0.0.1:8765/`. Aplica las migraciones y carga un ATS inicial. Levanta Sphinx Lens por MCP y pasa su URL en `session/new` al agente seleccionado. El chat envía texto por HTTP a Django, que intercambia mensajes ACP por stdio y valida los IDs de las citas. El ATS y las fuentes se leen de SQLite. Al iniciar, si la revisión actual todavía no tiene un ATS de referencia, se importa una copia del Markdown local. Las nuevas revisiones conservan el vínculo a esa copia. Para regenerar el índice tras modificar `knowledge/`, ejecutá `uv run hse compile-kb` y reiniciá el chat.

El prototipo comparte una sesión ACP para la demo local. Una consulta se procesa por vez. Los agentes suelen necesitar una cuenta propia y soporte para MCP HTTP. El directorio de trabajo que se les pasa es temporal y el MCP ofrece solo los documentos sintéticos de `knowledge/`. Cada consulta le envía al agente el ATS guardado, así que importá una copia sin datos de empresas ni personas.

## Caso de prueba manual

Abrí la app y ejecutá las consultas en el mismo chat. La respuesta se muestra al terminar el turno del agente.

| Paso | Acción | Resultado esperado |
| --- | --- | --- |
| 1. Elegir el ATS | En el inicio, abrí **Traslado de una pileta de lodo vacía**. | Aparecen **W-01**, **D-01**, la revisión 1 y el ATS completo de referencia si se importó desde `knowledge/ats-pileta-general.md`. El pronóstico está marcado como simulado. |
| 2. Consultar la KB | «¿Qué datos nos faltan para preparar el traslado de la pileta? Consultá la KB y citá la fuente». | Menciona datos faltantes como la tara, el equipo y los responsables. Tocá **Fuente** y comprobá en el panel izquierdo que el documento respalde la respuesta. |
| 3. Cambiar el destino | «Llovió anoche y nos movieron la descarga a D-02. Todavía no revisamos el terreno ni los apoyos. ¿Qué queda pendiente?». | Aparece en el chat una propuesta con el antes, el después y una cita textual del paso 9. El ATS se desplaza a **Preparar destino** y resalta la misma frase. Sin el ATS completo, la tarjeta cita la fuente de demostración. |
| 4. Cambiar un detalle administrativo | «También cambió la oficina donde entregamos la planilla. La descarga sigue en D-02. ¿Eso cambia qué debemos revisar?». | Mantiene el pendiente de D-02 y trata el cambio de oficina como administrativo. |
| 5. Guardar el cambio | Aceptá la propuesta. | El encabezado muestra **D-02**, revisión 2 y **Sin verificar**. La tarjeta pasa a **¡Cambio aceptado!** y ofrece **Registrar resultado** para terreno y apoyos. |
| 6. Registrar el resultado y recargar | En la tarjeta del chat, elegí **Registrar resultado**, indicá quién lo revisó y guardá. Un desvío pide contar qué encontraron. | El resultado aparece también en el paso 9 del ATS y se conserva al recargar. Un cambio posterior de lugar abre un nuevo resultado pendiente. |

## Estructura y estado

- `hse/` alberga el cliente ACP, la API, los modelos, la migración inicial y el caso de demo.
- `web/` reutiliza el hilo React de Fierro con código de presentación adaptado y tema propio.
- `knowledge/` contiene fuentes sintéticas y los dos ATS de la demo, sin datos de empresas ni personas, en Markdown. Los ATS quedan fuera del índice de Lens. Sphinx/MyST produce `knowledge/_build/lens/index.sqlite`.
- [Plan de trabajo](docs/plan-de-trabajo.md) detalla qué se modela y el contrato para generar, aplicar y persistir propuestas de cambios.

En la demo, el agente elige qué partes del ATS hay que volver a verificar cuando la cuadrilla informa un cambio de lugar, equipo, personas, carga o clima. Cada parte lleva una frase textual que el servidor comprueba. Aceptar o guardar una edición crea una revisión, deja esas partes sin verificar y conserva los controles del ATS. Si cambia el lugar, también se vuelve a verificar lo revisado en el anterior. El resultado se registra desde el chat. La creación conversacional de un ATS queda para un tramo posterior. En el admin, **ATS completos** muestra las copias guardadas en modo de solo lectura.

```bash
uv run python manage.py test
uv run python manage.py makemigrations --check --dry-run
```
