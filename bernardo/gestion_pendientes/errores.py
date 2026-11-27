"""Diagnósticos del proveedor sin mensajes crudos, claves ni URLs de petición."""

import socket

from google.genai.errors import APIError

ESTADOS_API = {
    "INVALID_ARGUMENT", "FAILED_PRECONDITION", "UNAUTHENTICATED", "PERMISSION_DENIED",
    "NOT_FOUND", "RESOURCE_EXHAUSTED", "INTERNAL", "UNAVAILABLE", "DEADLINE_EXCEEDED",
    "CANCELLED", "UNKNOWN", "UNIMPLEMENTED",
}


def describir_error(exc, *, codigo="error_ejecucion"):
    error = {"codigo": codigo, "mensaje": "No se pudo completar la ejecución", "tipo": type(exc).__name__}
    if isinstance(exc, APIError):
        status = exc.code
        if type(status) is int and 100 <= status <= 599:
            error["http_status"] = status
            mensajes = {
                400: "La API rechazó la solicitud; revisar parámetros y requisitos de la cuenta",
                401: "La API rechazó la autenticación",
                402: "La API indicó un requisito de pago o saldo",
                403: "La API denegó el acceso; revisar permisos y restricciones de la cuenta",
                404: "La API no encontró el recurso o modelo solicitado",
                429: "La API indicó un límite de solicitudes o cuota",
                500: "La API devolvió un error interno del servidor",
                503: "La API indicó que el servicio no está disponible temporalmente",
                504: "El servidor agotó su tiempo de respuesta",
            }
            error["mensaje"] = mensajes.get(status, "La API devolvió un error HTTP")
        if isinstance(exc.status, str) and exc.status in ESTADOS_API:
            error["estado_api"] = exc.status
        return error
    causa = exc
    vistos = set()
    while causa is not None and id(causa) not in vistos:
        vistos.add(id(causa))
        if isinstance(causa, socket.gaierror) or type(causa).__name__ == "ClientConnectorDNSError":
            error.update(codigo="error_dns", mensaje="No se pudo resolver el servidor de Gemini por DNS")
            break
        if isinstance(causa, TimeoutError) or type(causa).__name__ in {"ConnectTimeout", "ReadTimeout"}:
            error.update(codigo="tiempo_agotado", mensaje="La petición superó el tiempo límite")
            break
        causa = causa.__cause__ or causa.__context__
    return error
