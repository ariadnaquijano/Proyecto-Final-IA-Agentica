# Changelog

## 2026-11-28

- Se implemento el Agente 1 de Ariadna con Google ADK 1.39.1.
- Se agregaron herramientas de solo lectura para pacientes, seguimientos, citas, solicitudes y
  antecedentes sobre la base sintetica existente.
- Se agregaron validacion de evidencia, servicio asincrono, adaptador a Bernardo, CLI, evaluador de
  15 casos y 12 pruebas locales.
- Se documentaron los conflictos de version y contrato con el Agente 3 sin modificar codigo ajeno.

## Correcciones de revisión e integración

- Aprobación estrictamente booleana en el servicio y el núcleo de Nicolás.
- Base de revisión aislada por sesión, sin modificar variables globales.
- Eliminadas las acciones y objetivos supuestos por el adaptador: tareas sin mapeo explícito devuelven `no_revisable`.
- Prueba de configuración de Ariadna independiente del archivo `.env` personal.
- Documentación de compatibilidad actualizada y regresiones de concurrencia y aprobación.

## Conexión de los tres agentes

- Ejecutor secuencial `ejecutar_equipo.py` y función `flujo_equipo.procesar_caso`.
- Contrato estructurado v2 optativo de Bernardo, compatible con el adaptador de Nicolás.
- Base de trabajo compartida, parada ante errores y aprobación humana explícita.
- Pruebas del recorrido ADK completo con modelos simulados y documentación de uso.
