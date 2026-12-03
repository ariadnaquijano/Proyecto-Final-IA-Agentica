# Auditoría de procedencia de la primera corrida

Fecha de revisión: 2026-12-02. El informe compartido `compartir_corrida_1/corrida_1_completa_compartible.json` registra 15 casos, 9 aciertos y el commit `446a2c38531b341c04327104508f4cfb0af82f7f` con `git_limpio=true`.

## Verificación de huellas

Se comparó cada uno de los 15 valores de `codigo.archivos_sha256` con el SHA-256 del archivo correspondiente en ese commit (`git show <commit>:<ruta>`). **Ninguno de los 15 coincide.** Por ejemplo:

| Archivo | SHA-256 del informe | SHA-256 del commit declarado |
| --- | --- | --- |
| `flujo_equipo.py` | `583e38922319ef9af345d9acf511842a65d28a732394c62433826ddfd95f916b` | `f9b4d613f76949381160c8b3db791fcbc1bf307d69f87dd53351c2bdb8d354e5` |

La huella de `flujo_equipo.py` del informe tampoco aparece en ningún commit alcanzable de este repositorio al momento de la revisión. Esto no demuestra que el informe esté equivocado en sus resultados, pero **no permite reconstruir la versión exacta de código de la corrida a partir del commit registrado**. No se debe afirmar que el código actual sea el único cambio respecto de esa primera corrida.

## Diferencia de entorno observada

Las auditorías de C07–C09 de la primera corrida registran `busqueda.modo=hibrida`, con embeddings `local` y similitud mínima 0.85. La prueba exploratoria de Bernardo del 2 de diciembre registra `busqueda.modo=terminos` y `ModuleNotFoundError`: en su `.venv` no están instalados `chromadb` ni `sentence-transformers`, aunque ambos están declarados en `bernardo/requirements.txt`.

Por ello, el diagnóstico de cinco casos es evidencia del estado actual, **no una segunda medición controlada**. Incluso después de instalar las dependencias y calibrar el catálogo de diez apartados, hace falta resolver la procedencia del código de la primera corrida para atribuir diferencias a un único cambio.

## Pasos para cerrar la línea base

1. Recuperar el checkout o archivo de código usado realmente en la primera corrida, o documentar por qué el informe compartido contiene huellas distintas del commit declarado.
2. Conservar la versión exacta del catálogo, el índice y la configuración de embeddings de ambas corridas; comprobar que el modo de búsqueda sea el previsto.
3. Registrar el diff del único cambio elegido y ejecutar nuevamente los mismos 15 casos con la configuración disponible.
4. Si no se recupera la versión exacta de la primera corrida, conservar la discrepancia como límite de atribución causal en el reporte final; no presentar la diferencia de puntuación como efecto aislado del cambio.

Comprobación reproducible de una huella:

```bash
git show 446a2c3:flujo_equipo.py | shasum -a 256
```
