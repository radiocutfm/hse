# Plan de trabajo para el asistente ATS

**Desafío H06, revisión de ATS/JSA.** El equipo mostrará cómo un borrador se adapta cuando cambia el punto de descarga de una pileta de lodo vacía. La demo dura dos minutos y luego hay dos minutos de preguntas. El proyecto debe estar listo para subir a las 12:00. La apertura es a las 08:30 y las entregas cierran a las 13:00. Las condiciones de reutilización de código deben confirmarse con la organización. [Programa](https://vacamuertabuild.com.ar/#programa) · [Desafío HSE](https://vacamuertabuild.com.ar/desafios#hse) · [Criterios](https://vacamuertabuild.com.ar/desafios#jurado)

## Caso y fuentes

El caso `W-01` es el traslado simulado de una pileta vacía de 70 m³ con malacate. El volumen describe el activo. La tara, la capacidad del equipo y los límites aprobados quedan por confirmar.

| Momento | Relato y respuesta esperada |
| --- | --- |
| Preparación | «Mañana trasladamos una pileta vacía a otra locación». Mostrar un borrador parcial con tres fases, carga, transporte y preparación de descarga. Preguntar por datos faltantes. El paso `destino` queda asociado al punto ficticio D-01. |
| Revisión | «Llovió anoche, nos movieron la descarga al punto D-02 y todavía no revisamos los apoyos». Proponer cambiar el destino en el paso `destino` y abrir una verificación de terreno y apoyos para D-02. Los otros pasos conservan su texto. |
| Decisión | El supervisor compara, abre la fuente y acepta, edita o rechaza. Aceptar guarda la versión siguiente y conserva la anterior. La verificación de D-02 permanece pendiente hasta un registro humano de ese mismo punto. |

La conversión local `ats-asc-pileta-general.md` aporta «Condiciones previas» y el paso 9 «Preparar destino». El ARO de tráileres aporta contexto para el transporte. El módulo de permisos aporta contexto de roles. El especialista confirma qué aplica al caso. Para la KB de demo usamos extractos sintéticos con referencias estables. El corpus empresarial y sus índices quedan en el entorno controlado.

| Referencia de demo | Uso |
| --- | --- |
| `F-DESTINO` | Contrastar el destino del ATS con el destino reportado. La verificación se vincula al sitio al que corresponde. |
| `F-PREVIAS` | Explicar por qué el borrador solicita datos del equipo y del contexto. |
| `F-CLIMA` | Distinguir observación de lluvia y pronóstico simulado. Un límite de viento sigue pendiente si no existe una fuente aplicable. |

## Arquitectura

`CLI → Django ASGI → agente ACP por stdio → Sphinx Lens MCP por HTTP`. La CLI selecciona el ejecutable local y levanta servicios en loopback. React sirve el hilo reutilizado de Fierro y un panel de ATS. Django 5.2 y SQLite sirven la API, el admin y el historial. Esta combinación reduce el trabajo de modelado, migraciones y edición de datos de prueba. Una integración de transporte web independiente podría usar FastAPI. [Django 5.2](https://docs.djangoproject.com/en/5.2/) · [ACP](https://agentclientprotocol.com/) · [Sphinx Lens](https://github.com/mgaitan/sphinx-lens)

El agente devuelve texto y propone una salida estructurada para decisiones. El servidor valida el paso, el contexto, la versión base y las citas admitidas antes de mostrar acciones. El índice Lens se compila con MyST y contiene documentos de demo aprobados para el ámbito de esa sesión. Para las citas visibles, Django resuelve el identificador a un fragmento con título, sección, versión y texto. Con pocas referencias, Django también puede adjuntar los fragmentos permitidos al agente si el adaptador falla al consultar MCP. La propuesta conserva la fuente en ambos recorridos.

| Modelo | Decisión |
| --- | --- |
| Trabajo | Identificador estable, tarea, ubicación, alcance y datos de contexto. Empresa y equipo se precargan como etiquetas para la demo. |
| Fragmento documental | Identificador estable, documento, sección, revisión, texto y referencia Lens. Asignación explícita a trabajos. |
| Versión ATS | Número único por trabajo, versión anterior y pasos JSON con IDs estables. La versión aceptada se conserva como una foto del análisis. |
| Observación | Relato, clase de dato, origen, lugar y momento. Lluvia reportada y clima simulado son observaciones distintas. |
| Revisión y propuesta | Revisión sobre una versión base y, cuando corresponda, una observación. Cada cambio guarda paso, antes, después, motivo, fuentes y decisión con autor. |
| Verificación | Versión, paso, sitio, estado, persona y evidencia de la comprobación. Una decisión sobre texto y una comprobación física son acciones distintas. |

## Contrato de integración

| Operación | Resultado |
| --- | --- |
| `GET /api/work/W-01` | Trabajo y versión actual con pasos, verificaciones, observaciones y fuentes. Lo consume la pantalla. |
| `POST /api/chat` | Turno conversacional ejecutado por ACP. La conexión del navegador es HTTP. El backend conserva la sesión del agente en el proceso local. |
| `POST /api/work/W-01/drafts` | Preparación del borrador parcial con datos y fuentes. |
| `POST /api/work/W-01/reviews` | Revisión de versión base y relato de campo. Devuelve una propuesta con `step_id`, `before`, `after`, `reason` y `source_ids`. |
| `POST /api/work/W-01/decisions` | Aceptar, editar o rechazar. Aplicación transaccional sobre la versión base y reintento por ID de acción. Si la versión base quedó atrás, la interfaz pide revisar de nuevo. |
| `POST /api/work/W-01/verifications` | Registro humano por sitio, con autor y evidencia. |

La entrega inicial del boilerplate cubre conexión ACP y Lens, lectura del caso, persistencia Django y la UI base. Los endpoints de borrador, revisión, decisión y verificación definen el contrato de implementación del recorrido completo.

## Reparto

| Carril | Responsable y entrega |
| --- | --- |
| `hse/` | Programador 1 y agente de backend. Conexión ACP, validación de propuestas, creación de versión y reglas de revisión. Esta persona integra. |
| `web/` | Programador 2 y agente de frontend. Hilo, ATS editable, comparación y fuentes. El agente puede trabajar desde un fixture de respuesta. |
| `knowledge/` y datos del caso | Ingeniero de oil/gas y agente de documentación. Fija el destino, los fragmentos, la preparación parcial y los estados esperados. Confirmar aplicabilidad con el referente HSE o mentor del evento. |

| Hora | Resultado |
| --- | --- |
| 08:30–08:50 | Acordar datos, IDs y respuestas esperadas. Confirmar reutilización con la organización. |
| 08:50–09:45 | Primera llamada con el agente elegido. Render de ATS, propuesta y fuentes desde el fixture. |
| 09:45–10:35 | Integrar preparación, cambio de destino, cita y guardado. Verificar recarga. |
| 10:35–11:30 | Probar relato parafraseado, cambio ajeno, fuente inexistente y verificación en otro sitio. Elegir una extensión si el recorrido pasa. |
| 11:30–12:00 | Ensayar dos minutos y guardar captura de respaldo. |
| 12:00–13:00 | Subir y comprobar entrega. |

El guion abre con el borrador y una fuente. En el primer minuto, D-01 cambia a D-02 y se destaca el único paso afectado. El supervisor abre la evidencia y guarda la decisión. El cierre muestra la nueva versión y la verificación pendiente de D-02.

## Pendiente después de la demo

- Conservar en SQLite qué fuentes puede consultar cada trabajo y consultar el texto vigente directamente en Lens, para evitar actualizar la copia general de los fragmentos al arrancar.

Las propuestas nuevas ya guardan una copia fija de sus fragmentos citados, con el identificador, el título, la revisión y el texto. Las propuestas creadas antes de este cambio siguen mostrando la fuente vinculada porque no guardaron su texto original.
