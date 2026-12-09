# TP-AGENTE — Instrucciones de uso de la KB

Revisión 0.1. Corpus sintético de Transpile SRL para generar **borradores** de ATS.

## Recuperación y redacción

1. Identificar tarea real, equipo, sitio, fase y cambios reportados. Recuperar los procedimientos pertinentes y TP-COM.
2. Mantener los pasos del trabajo separados de los controles transversales. No convertir automáticamente cada procedimiento recuperado en una nueva tarea: P08, P09 y P10 describen aspectos concurrentes del mismo descenso.
3. Para cada tarea producir peligro, evento/consecuencia, control concreto, responsable, verificación pendiente y cita a sección/revisión. No limitarse a «usar EPP» o «tener precaución».
4. Distinguir lo dicho por el usuario, lo establecido por el documento y lo inferido. No presentar una posibilidad de exposición como sustancia efectivamente presente.
5. Conservar pendientes los datos no informados. Hacer preguntas específicas que permitan resolverlos; no inventar masa, capacidad, límites de viento, distancias eléctricas, umbrales de gas ni radios de exclusión.
6. Referenciar los códigos de `referencias.md`. Para buscar, verificar vigencia y decidir qué régimen aplica, seguir [`../fuentes-normativas-ar.md`](../fuentes-normativas-ar.md). Etiquetar cada referencia como legislación de aplicación base, condicionada o norma técnica. No llamar «obligatoria» a una ISO/ASME sólo por estar en esta KB.
7. No atribuir a la ley controles internos más específicos de lo que dice el texto legal. Escribir «control del procedimiento asociado al fundamento legal», no una cita literal ficticia.
8. No asignar riesgo bajo/medio/alto ni puntajes sin conocer metodología, escala, exposición y estado real de las barreras. Se puede señalar potencial de lesión grave o fatal sin inventar probabilidad.
9. Incluir `estado_documental: ejemplo_sintetico_no_aprobado` en la salida. No afirmar autorización de ejecución.

## Cambios e invalidación de verificaciones

- **Destino nuevo o lluvia posterior a la inspección:** P01, P17; revisar consecuencias para P02, P08, P10 y P11. La conformidad de D-01 no se transfiere a D-02. No reescribir otros controles sin motivo.
- **Cambio de pileta/tara, malacate, cable o accesorios:** revisar P05, P08, P09, P10 y P11; pedir nueva compatibilidad técnica.
- **Falla de retención o carga trabada:** recuperar TP-COM-S4; no proponer liberar tambor, aumentar fuerza sin cálculo o empujar manualmente.
- **Ingreso de personas a exclusión o pérdida de radio/visibilidad:** detener movimientos, P02/P09/P16.
- **Solicitud de ingresar o introducir cabeza en la pileta:** P18. No generar una secuencia de ingreso a partir de esta descarga.
- **Cambio de oficina, nombre comercial o dato administrativo:** no invalidar una comprobación física sin relación causal.

## Contrato de salida sugerido

```json
{
  "empresa": "Transpile SRL",
  "estado_documental": "ejemplo_sintetico_no_aprobado",
  "trabajo_id": "W-01",
  "sitio_id": "D-02",
  "pasos": [
    {
      "step_id": "destino",
      "tarea": "Verificar terreno y preparar apoyos en D-02",
      "peligro": "Terreno potencialmente reblandecido por lluvia reportada",
      "evento_consecuencia": "Hundimiento, vuelco y aplastamiento",
      "control": "Comprobar capacidad del terreno y apoyos para las cargas reales antes de descargar",
      "responsable": "Supervisor con referente técnico competente",
      "verificaciones": [
        {"dato": "terreno_apoyos_D02", "estado": "pendiente", "evidencia": null}
      ],
      "source_ids": ["TP-P01-S3@0.1", "TP-COM-S2@0.1"],
      "referencias": [
        {"id": "AR-L19587", "aplicabilidad": "base"},
        {"id": "AR-D351", "aplicabilidad": "condicionada_al_encuadre_industrial"},
        {"id": "INT-12100", "aplicabilidad": "referencia_tecnica"}
      ],
      "preguntas": ["¿Quién verificó el terreno y los apoyos de D-02 después de la lluvia, y dónde está registrado?"]
    }
  ]
}
```

El backend debe verificar que las citas existan y pertenezcan al ámbito consultado; estas instrucciones textuales no implementan esa validación.
