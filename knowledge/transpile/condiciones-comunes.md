---
id: TP-COM
empresa: Transpile SRL
revision: "0.1"
estado: ejemplo_sintetico_no_aprobado
---
# Condiciones comunes de descarga

## TP-COM-S1 — Responsabilidades

- **Supervisor de Transpile:** coordina con el responsable del sitio, define alcance y secuencia, verifica que las condiciones estén resueltas y registra cambios.
- **Chofer-operador:** inspecciona y opera el conjunto según su manual; conserva control de mandos y comunica fallas.
- **Señalero único:** dirige movimientos desde una posición visible y protegida, con ruta de escape. Cualquier persona puede pedir parada; sólo el señalero designado da instrucciones ordinarias de movimiento.
- **Ayudante:** manipula accesorios únicamente en la fase autorizada, con carga inmovilizada y fuera de zonas peligrosas.
- **Responsable del sitio:** informa interferencias, operaciones simultáneas, condiciones de acceso y requisitos del permiso.
- **Seguridad e Higiene / referente técnico competente:** evalúa exposiciones y condiciones técnicas dentro de su incumbencia. Los cálculos y verificaciones estructurales requieren competencia específica.

## TP-COM-S2 — Datos mínimos de la maniobra

Registrar trabajo, fecha, origen y destino identificable; ID de pileta; tara y fuente; dimensiones; centro de gravedad y puntos estructurales; estado de limpieza y contenido anterior; tractor, semi, rolo y malacate; capacidad por capa; cable y accesorios; tiro/retención requerido y respaldo técnico; manual aplicable; terreno y apoyos; interferencias; personal; comunicación; clima y límites; permiso cuando corresponda; recursos de emergencia.

Cada verificación registra: `estado` (pendiente, conforme, no_conforme o no_aplica), `responsable`, `fecha_hora`, `sitio_id`, `equipo_id` cuando corresponda, `evidencia` y `alcance`. Un no_aplica requiere justificación. Ausencia de dato equivale a pendiente, no a conforme.

## TP-COM-S3 — Secuencia y barreras críticas

1. Resolver preparación del sitio, interferencias, condición de la pileta, comunicación y clima.
2. Posicionar de acuerdo con la secuencia definida para el equipo.
3. Conectar y comprobar retención efectiva antes de liberar amarres.
4. Retirar personas de trayectoria, barrido y línea de retroceso; descender con control continuo.
5. Verificar apoyo final antes de aliviar tensión y desenganchar.
6. Recoger accesorios, cerrar y egresar.

Sin tara/capacidad verificadas, puntos de tiro aptos, retención efectiva o señalero no se inicia el movimiento. No se permiten personas debajo de la carga ni correcciones manuales durante su movimiento. Frenos/calzas se aplican en fases estacionarias; cualquier movimiento del camión debe estar previsto en la secuencia específica. No prescribir una configuración única de frenos/calzas para todos los equipos.

## TP-COM-S4 — Parada y reanudación

Ante persona en exclusión, pérdida de comunicación, falla de freno, cable defectuoso, desalineación, traba, suelo inestable, fuga, alarma de gas o cambio de alcance: detener mediante el método seguro previsto por fabricante, mantener control/retención si es seguro y aislar el sector. No improvisar una descarga de tensión o rescate.

Reanudar sólo después de resolver la causa, verificar la condición afectada, actualizar el ATS cuando corresponda y comunicar la secuencia a la cuadrilla. El supervisor registra quién comprobó la condición y con qué evidencia. Aceptar una propuesta textual del agente no acredita esa comprobación.

## TP-COM-S5 — Protección y emergencias

Seleccionar EPP según evaluación: casco, protección ocular, calzado, vestimenta y visibilidad; ropa resistente a llama según sector; protección química según contaminante/FDS y auditiva según exposición. Guantes mecánicos para accesorios detenidos; no acercar manos a cable en movimiento.

Registrar canal de emergencia, ubicación, punto de encuentro, asistencia y responsable. Disponer de recursos apropiados al escenario: comunicación, delimitación, calzas, extintor, botiquín, contención y detección cuando corresponda. La respuesta depende del evento; no realizar rescates sin organización y medios.

Fundamento transversal: AR-L19587, AR-D351, AR-EPP y INT-45001, con el alcance indicado en [referencias](referencias.md).
