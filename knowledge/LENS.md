# Consultas de la demo HSE

El corpus de Transpile cubre la descarga de pileta de W-01, pasos 9 a 13 y condiciones transversales.

- Para buscar un control, usá `locate` con dos o tres términos del trabajo, `limit: 1`, `kinds: ["section"]` y `under: ["transpile/procedimientos"]`. Por ejemplo, `terreno apoyos destino` o `lluvia suelo`. Si ya conocés el ID, buscalo en el procedimiento correspondiente.
- Usá `entry.text` del resultado. Si hace falta más contexto, pasá el `location` a `read`. Citá el ID y la revisión de la sección, por ejemplo `[TP-P01-S3@0.1]`. Para responsabilidades o evidencia, consultá `transpile/condiciones-comunes`.
- Para resolver un código `AR-…` o `INT-…`, buscá por ID en `transpile/referencias` y leé esa ficha. El registro y `fuentes-normativas-ar` sirven para identificar fuentes y encuadre. Citá las fichas como referencias del registro y dejá la obligación pendiente si su vigencia o aplicabilidad requiere consulta oficial.
- El ejemplo de lluvia y cambio de destino está en `transpile/ejemplos`. Las reglas y los ejemplos se leen por ruta directa cuando hacen falta.
