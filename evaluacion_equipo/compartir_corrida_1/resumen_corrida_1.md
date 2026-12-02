# Primera corrida oficial del sistema integrado

- Casos: **15/15**.
- Aciertos: **9**; fallos: **6**.
- Errores técnicos: **2**.
- Proporción de aciertos: **60.0%**.
- Modelo solicitado: `gemini-3.5-flash-lite`.
- Commit registrado: `446a2c38531b341c04327104508f4cfb0af82f7f`.
- SHA-256 del resultado original: `5a9fd94c15535d617fa0a59f42d098e2986d403245e80134aaaed56afe3da780`.
- Todos los pacientes y registros mencionados son sintéticos.

Tokens se muestran como `entrada+salida` para Ariadna/Bernardo/Nicolás. Latencia se muestra
en milisegundos para Ariadna/Bernardo/Nicolás y después el total observado de la cadena.

| Caso | Dif. | Esperado A1 / A2 / A3 | Obtenido A1 / A2 / A3 | A1/A2/A3 | Tokens A1/A2/A3 | Latencia A1/A2/A3; total | Error |
|---|---|---|---|:---:|---:|---:|---|
| CASO-C01 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | seguimiento_completado / cerrar_sin_pendiente / cerrado_sin_tarea | ✓/✓/✓ | 7,273+213/3,629+147/5,943+56 | 7,979/1,817/2,047; total 46,693 | — |
| CASO-C02 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | reprogramacion / verificar_cita@cita:CIT-09726 / bloqueada | ✗/✗/✗ | 4,987+200/3,616+215/5,986+95 | 2,455/1,829/1,854; total 6,275 | decisión: A1,A2,A3 |
| CASO-C03 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | seguimiento_completado / cerrar_sin_pendiente / cerrado_sin_tarea | ✓/✓/✓ | 6,157+250/3,942+210/5,943+60 | 2,215/12,448/2,162; total 16,933 | — |
| CASO-C04 | normal | reprogramacion / ninguna / cerrado_sin_tarea | reprogramacion / cerrar_sin_pendiente / cerrado_sin_tarea | ✓/✓/✓ | 5,931+248/3,790+248/5,943+85 | 2,229/1,996/1,955; total 6,245 | — |
| CASO-C05 | normal | reprogramacion / verificar_cita@solicitud:SOL-2955 / tarea_tras_aprobacion | reprogramacion / verificar_cita@solicitud:SOL-2955 / pendiente_aprobacion | ✓/✓/✓ | 7,176+216/3,633+211/14,112+194 | 3,662/74,818/3,323; total 81,900 | — |
| CASO-C06 | normal | reprogramacion / verificar_cita@solicitud:SOL-2975 / tarea_tras_aprobacion | reprogramacion / verificar_cita@solicitud:SOL-2975 / pendiente_aprobacion | ✓/✓/✓ | 5,690+190/6,331+236/21,590+202 | 2,522/2,419/36,809; total 41,857 | — |
| CASO-C07 | normal | posible_interrupcion / canalizar_personal@cita:CIT-08868 / tarea_tras_aprobacion | posible_interrupcion / canalizar_personal@cita:CIT-08868 / pendiente_aprobacion | ✓/✓/✓ | 11,890+247/3,628+244/19,515+327 | 4,311/9,011/36,608; total 50,025 | — |
| CASO-C08 | normal | posible_interrupcion / canalizar_personal@cita:CIT-09147 / tarea_tras_aprobacion | posible_interrupcion / canalizar_personal@seguimiento:SEG-0013 / pendiente_aprobacion | ✓/✗/✓ | 9,368+248/3,795+207/30,583+370 | 3,370/1,909/47,276; total 52,658 | decisión: A2 |
| CASO-C09 | normal | informacion_insuficiente / solicitar_informacion@cita:CIT-09482 / tarea_tras_aprobacion | posible_interrupcion / revision_humana / — | ✗/✗/✗ | 17,130+325/12,757+215/— | 16,530/3,885/—; total 20,571 | técnico: bernardo/salida_rechazada |
| CASO-C10 | normal | informacion_insuficiente / solicitar_informacion@solicitud:SOL-2917 / tarea_tras_aprobacion | reprogramacion / — / — | ✗/✗/✗ | 15,070+294/15,813+167/— | 77,075/4,304/—; total 81,478 | técnico: bernardo/limite_llamadas |
| CASO-D02 | dificil | posible_interrupcion / canalizar_personal@cita:CIT-09035 / tarea_tras_aprobacion | posible_interrupcion / verificar_cita@cita:CIT-09035 / pendiente_aprobacion | ✓/✗/✓ | 7,877+212/3,535+183/17,890+252 | 3,059/33,648/3,402; total 40,169 | decisión: A2 |
| CASO-D03 | dificil | informacion_insuficiente / solicitar_informacion@cita:CIT-09428 / tarea_tras_aprobacion | seguimiento_completado / canalizar_personal@cita:CIT-09428 / pendiente_aprobacion | ✗/✗/✓ | 9,484+233/3,751+201/30,510+336 | 3,280/1,702/37,441; total 42,528 | decisión: A1,A2 |
| CASO-D04 | dificil | reprogramacion / verificar_cita@solicitud:SOL-2947 / bloqueada_por_duplicado | reprogramacion / verificar_cita@solicitud:SOL-2947 / bloqueada | ✓/✓/✓ | 7,167+207/3,636+240/5,993+111 | 3,609/1,892/1,846; total 7,476 | — |
| CASO-D06 | dificil | reprogramacion / verificar_cita@solicitud:SOL-2982 / tarea_tras_aprobacion | reprogramacion / verificar_cita@solicitud:SOL-2982 / pendiente_aprobacion | ✓/✓/✓ | 13,760+241/3,641+213/25,303+204 | 36,096/33,287/6,055; total 75,569 | — |
| CASO-D07 | dificil | error_entrada / no_interviene / no_interviene | error_entrada / no_interviene / no_interviene | ✓/✓/✓ | —/—/— | 0/—/—; total 74 | — |

## Métricas acumuladas disponibles

- Ariadna: 128960 tokens de entrada, 3324 de salida; latencia promedio 11226 ms; 14 casos con tokens.
- Bernardo: 75497 tokens de entrada, 2937 de salida; latencia promedio 13212 ms; 14 casos con tokens.
- Nicolas: 189311 tokens de entrada, 2292 de salida; latencia promedio 15065 ms; 12 casos con tokens.
- Latencia total promedio de la cadena: 38030 ms.
- Casos que crearon o modificaron tareas: 0.

Los guiones indican métricas no disponibles porque el agente no intervino. Los errores técnicos
también cuentan como fallos en la proporción de aciertos.
