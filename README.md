# Proyecto-Final-IA-Agentica

El agente de revision de seguimiento de Ariadna esta en
[agente_seguimiento/](agente_seguimiento/). Incluye herramientas SQLite de solo
lectura, servicio ADK, pruebas, evaluador e integracion con Bernardo.

El agente de gestión de pendientes de Bernardo está en [bernardo/](bernardo/).
Consulta su [README](bernardo/README.md) para instalar dependencias, ejecutarlo
con Google ADK y correr las pruebas.

Desde la raíz del repositorio:

```bash
cd bernardo
.venv/bin/python -m unittest discover -q
```

Los resultados locales de Gemini (`prueba_*.json` y `diagnostico_*.json`) se
conservan en el equipo y están excluidos de Git. Antes de entregar las trazas
solicitadas por el proyecto, selecciona una copia revisada que no contenga
credenciales ni datos personales.
