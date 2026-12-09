# KB de ejemplo — Transpile SRL

**Empresa ficticia. Documentación sintética para demostración de un agente que redacta ATS.** Revisión 0.1, 2026-12-09. Estado: borrador de ejemplo, sin aprobación operativa.

## Alcance y procedencia

Descarga de una pileta de lodo vacía mediante semirremolque, rolo y malacate. Cubre las 14 tareas desagregadas de los pasos 9–13 y cuatro situaciones transversales de la matriz de trabajo. No constituye un procedimiento de carga en origen ni de transporte por ruta.

La secuencia se basa en la lectura de `ATS_ASC_Pileta_General.docx`, título «Carga, transporte y descarga de pileta de lodo vacía de 70 m³ con malacate», aportado al proyecto. No se identificó una revisión documental en el texto extraído. Los procedimientos, roles, IDs y registros de Transpile son elaboraciones ficticias; no son documentos emitidos por la empresa del ATS fuente. No se incorpora el archivo empresarial original a esta KB.

Los 70 m³ describen volumen. No acreditan tara, dimensiones, centro de gravedad, limpieza, capacidad del equipo ni condiciones del destino.

## Documentos comunes

- [Reglas para el agente](reglas-agente.md).
- [Condiciones comunes y responsabilidades](condiciones-comunes.md).
- [Referencias normativas y límites de aplicabilidad](referencias.md).
- [Guía de fuentes normativas: dónde buscar y qué aplica](../fuentes-normativas-ar.md).
- [Ejemplos de recuperación y salida ATS](ejemplos.md).

## Procedimientos por tarea

| ID | Tarea | Paso del ATS fuente | Archivo |
| --- | --- | --- | --- |
| TP-P01 | Inspección del destino y preparación de apoyos | 9 | [Terreno y apoyos](procedimientos/01-terreno-apoyos.md) |
| TP-P02 | Ingreso, retroceso y alineación | 9 | [Posicionamiento](procedimientos/02-posicionamiento.md) |
| TP-P03 | Verificación de interferencias eléctricas | Previas / 9 | [Interferencias](procedimientos/03-interferencias.md) |
| TP-P04 | Verificación de limpieza y evaluación exterior de gases | Previas | [Residuos y gases](procedimientos/04-residuos-gases.md) |
| TP-P05 | Conexión y verificación de retención | 10 | [Retención](procedimientos/05-retencion.md) |
| TP-P06 | Liberación de tensores y amarres | 10 | [Amarres](procedimientos/06-liberar-amarres.md) |
| TP-P07 | Manipulación manual de accesorios | 9, 10, 12, 13 | [Ergonomía](procedimientos/07-manipulacion-manual.md) |
| TP-P08 | Descenso controlado sobre rolo | 11 | [Descenso](procedimientos/08-descenso.md) |
| TP-P09 | Control del cable y accesorios bajo tensión | 10–12 | [Línea de tiro](procedimientos/09-linea-tiro.md) |
| TP-P10 | Control de centrado y estabilidad durante el descenso | 11 | [Centrado](procedimientos/10-centrado.md) |
| TP-P11 | Apoyo final y alivio de tensión | 12 | [Apoyo final](procedimientos/11-apoyo-final.md) |
| TP-P12 | Desenganche | 12 | [Desenganche](procedimientos/12-desenganche.md) |
| TP-P13 | Recogida del cable y guardado de accesorios | 13 | [Recogida](procedimientos/13-recoger-cable.md) |
| TP-P14 | Limpieza, cierre y egreso | 13 | [Cierre](procedimientos/14-cierre-egreso.md) |
| TP-P15 | Acceso elevado al semirremolque, si se necesita | Transversal | [Acceso](procedimientos/15-acceso-elevado.md) |
| TP-P16 | Gestión de ruido y comunicación | Transversal | [Ruido](procedimientos/16-ruido.md) |
| TP-P17 | Evaluación y seguimiento meteorológico | Transversal | [Clima](procedimientos/17-clima.md) |
| TP-P18 | Gestión de una solicitud de ingreso a la pileta | Cambio de alcance | [Espacio confinado](procedimientos/18-espacio-confinado.md) |

## Uso en recuperación documental

Cada procedimiento contiene metadatos YAML y secciones con identificadores únicos. Al indexar, conservar empresa, revisión, estado, ámbito e ID del documento junto a cada fragmento. Por ejemplo, citar `TP-P01-S3@0.1` para la secuencia de verificación del destino.

Los documentos comunes son dependencias de todos los procedimientos. Una recuperación debe adjuntar las condiciones comunes y resolver los códigos normativos utilizados en el fragmento. Los IDs no son prueba de aprobación ni de ejecución.

Sphinx Lens indexa el Markdown por secciones. Usá `locate` con términos de la tarea y `read` con la ubicación del fragmento. El [caso A](ejemplos.md#caso-a-destino-cambiado-despues-de-lluvia) muestra un recorrido con las citas esperadas.
