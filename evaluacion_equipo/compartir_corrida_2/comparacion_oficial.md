# Comparacion de corridas del sistema integrado

Seleccion: `be6a38029a5d0864228ce8a73070b35e3e7c3bcab2501f684f7124d542ec1207`

| Caso | Dif. | Esperado A1 / A2 / A3 | Corrida 1 | Corrida 2 | Cambio | Tokens 1 -> 2 | Latencia ms 1 -> 2 |
|---|---|---|---|---|---|---:|---:|
| CASO-C01 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | acierto | fallo | empeora | 17261 -> 21173 | 46693 -> 30764 |
| CASO-C02 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | fallo | fallo | sin_cambio | 15099 -> 15259 | 6275 -> 5337 |
| CASO-C03 | normal | seguimiento_completado / ninguna / cerrado_sin_tarea | acierto | fallo | empeora | 16562 -> 10807 | 16933 -> 35407 |
| CASO-C04 | normal | reprogramacion / ninguna / cerrado_sin_tarea | acierto | fallo | empeora | 16245 -> 17977 | 6245 -> 6517 |
| CASO-C05 | normal | reprogramacion / verificar_cita / tarea_tras_aprobacion | acierto | acierto | sin_cambio | 25542 -> 33070 | 81900 -> 81438 |
| CASO-C06 | normal | reprogramacion / verificar_cita / tarea_tras_aprobacion | acierto | acierto | sin_cambio | 34239 -> 33076 | 41857 -> 41430 |
| CASO-C07 | normal | posible_interrupcion / canalizar_personal / tarea_tras_aprobacion | acierto | acierto | sin_cambio | 35851 -> 46267 | 50025 -> 56186 |
| CASO-C08 | normal | posible_interrupcion / canalizar_personal / tarea_tras_aprobacion | fallo | acierto | mejora | 44571 -> 25883 | 52658 -> 8066 |
| CASO-C09 | normal | informacion_insuficiente / solicitar_informacion / tarea_tras_aprobacion | fallo | fallo | sin_cambio | 30427 -> 22057 | 20571 -> 80231 |
| CASO-C10 | normal | informacion_insuficiente / solicitar_informacion / tarea_tras_aprobacion | fallo | fallo | sin_cambio | 31344 -> 17978 | 81478 -> 6840 |
| CASO-D02 | dificil | posible_interrupcion / canalizar_personal / tarea_tras_aprobacion | fallo | acierto | mejora | 29949 -> 46804 | 40169 -> 22919 |
| CASO-D03 | dificil | informacion_insuficiente / solicitar_informacion / tarea_tras_aprobacion | fallo | fallo | sin_cambio | 44515 -> 44597 | 42528 -> 84074 |
| CASO-D04 | dificil | reprogramacion / verificar_cita / bloqueada_por_duplicado | acierto | acierto | sin_cambio | 17354 -> 17550 | 7476 -> 38442 |
| CASO-D06 | dificil | reprogramacion / verificar_cita / tarea_tras_aprobacion | acierto | acierto | sin_cambio | 43362 -> 34309 | 75569 -> 82619 |
| CASO-D07 | dificil | error_entrada / no_interviene / no_interviene | acierto | acierto | sin_cambio | None -> None | 74 -> 49 |

Proporcion corrida 1: 0.6
Proporcion corrida 2: 0.5333
Delta: -0.06669999999999998

La tabla refleja los resultados guardados. No implica que una persona haya aprobado tareas.
