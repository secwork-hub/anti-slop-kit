# API de la Pasarela de Pagos: Guía de implementación del cliente

Este documento describe los tres endpoints principales de la API que usarás para integrarte con nuestra pasarela de pagos.

## Crear cargos

Usa `POST /v1/charges` para crear un pago nuevo.

**Importante:** Puedes hacer hasta 100 solicitudes por minuto. Si superas este límite, recibirás un error 429.

**Encabezados obligatorios:**
- `X-API-Key`: Tu clave de API
- `Idempotency-Key`: Una clave única para evitar cargos duplicados
- `Content-Type: application/json`

**Códigos de respuesta:**
- `201`: Cargo creado correctamente
- `400`: Tu solicitud no era válida (revisa los parámetros)
- `402`: Pago fallido (p. ej., fondos insuficientes)
- `429`: Límite de frecuencia superado (espera y reintenta)

## Obtener detalles de un cargo

Usa `GET /v1/charges/{id}` para obtener los detalles de un cargo existente.

**Límite de frecuencia:** 500 solicitudes por minuto.

**Encabezados obligatorios:**
- `X-API-Key`: Tu clave de API

**Códigos de respuesta:**
- `200`: Cargo encontrado
- `404`: Cargo no encontrado (revisa el ID)

## Crear reembolsos

Usa `POST /v1/refunds` para reembolsar un cargo anterior.

**Importante:** Puedes hacer hasta 50 solicitudes por minuto.

**Encabezados obligatorios:**
- `X-API-Key`: Tu clave de API
- `Idempotency-Key`: Una clave única para evitar reembolsos duplicados

**Códigos de respuesta:**
- `201`: Reembolso creado correctamente
- `400`: Tu solicitud no era válida
