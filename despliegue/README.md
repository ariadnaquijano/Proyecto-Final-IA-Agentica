# Despliegue en Cloud Run

El sistema se despliega como un solo servicio de Cloud Run que sirve la misma interfaz de
`adk web` que usamos en local, con el agente raíz `apps/equipo`. La imagen la define el
`Dockerfile` de la raíz del repositorio.

## Qué hace la imagen

- Instala los requisitos de `requirements.txt` y la versión de torch solo para CPU.
- Construye el índice del manual con `bernardo/ingest.py`. El modelo de embeddings
  (`intfloat/multilingual-e5-small`) y el índice quedan dentro de la imagen.
- No incluye `.env`, bases `.db`, resultados, trazas, pruebas ni el material de red teaming
  (`.dockerignore`).
- Al arrancar, la base de trabajo se copia de `datos_proyecto.zip`, igual que en local.

## Desplegar

Desde la raíz del repositorio, con `gcloud` instalado y con sesión iniciada:

```bash
PROYECTO=<id-del-proyecto> bash despliegue/desplegar.sh
```

El script activa las APIs, guarda la API key de Gemini en Secret Manager, construye la imagen
con Cloud Build y despliega el servicio. Al final imprime la liga.

Configuración del servicio:

| Opción | Valor | Motivo |
|---|---|---|
| Instancias | mínimo 0, máximo 1 | La base de trabajo es un SQLite dentro del contenedor. Con 0 no cuesta cuando nadie lo usa. |
| Memoria y CPU | 2 GiB, 2 CPU | El modelo de embeddings corre en el contenedor. |
| Tiempo límite | 900 s | La cadena puede tardar hasta 180 s por agente, más la aprobación. |
| Llave | Secret Manager | No queda en la imagen ni en el código. |
| Acceso | público | Para que se pueda probar con la liga. |

## Probar

1. Abrir la liga y elegir el agente `equipo`.
2. Escribir: `Revisa el seguimiento SEG-0004 del paciente P-0004`.
3. Si la cadena termina en `pendiente_aprobacion`, aparece la confirmación. Al aprobar o
   rechazar, el coordinador informa el resultado. Las pestañas Events y Traces muestran cada paso.

## Qué cambia respecto a adk web en local

- **Llaves:** la API key sale de Secret Manager, no de un `.env`.
- **Sesiones y datos:** las sesiones de ADK y la base de trabajo viven en el disco del contenedor.
  Cuando la instancia se apaga, se pierden las sesiones, las tareas y la bitácora, y la base
  vuelve a la copia de `datos_proyecto.zip`. Para una demostración basta.
- **Usuarios:** no hay inicio de sesión. Cualquiera con la liga puede usarlo, y en la bitácora
  queda como revisor el valor de la variable `REVISOR`.

## Qué falta para usarlo de verdad

- Inicio de sesión con las cuentas de la institución (por ejemplo Identity-Aware Proxy) y que
  la bitácora registre a la persona que aprobó.
- Sesiones y datos persistentes: `--session_service_uri` con Cloud SQL o
  `VertexAiSessionService`, y la base de citas y tareas en una base gestionada en lugar de SQLite.
- Conectarse a los sistemas reales de citas y expedientes en lugar de los datos sintéticos.
- Una interfaz propia para el personal. La de `adk web` es una herramienta de desarrollo.
- Límite de gasto: alerta de presupuesto en Google Cloud y cuota de la API key.

## Bajar el servicio

```bash
gcloud run services delete seguimiento-cronico --region us-central1
```
