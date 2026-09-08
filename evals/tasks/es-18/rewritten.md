# Postmortem: incidente #INC-2024-447

## Resumen

El 2024-03-12, un agotamiento del pool de conexiones en la réplica de user-db provocó tasas de error elevadas en el endpoint /api/users. El incidente duró 35 minutos (de 14:23:01 a 14:58:00 UTC) y afectó a 312 usuarios con 1,247 solicitudes fallidas.

## Detección

- **2024-03-12 14:23:01 UTC:** El monitoreo detectó 3 errores 5xx consecutivos en /api/users
- **2024-03-12 14:23:15 UTC:** PagerDuty alertó al ingeniero de guardia
- **2024-03-12 14:25:00 UTC:** El ingeniero de guardia confirmó la alerta

## Respuesta

- **2024-03-12 14:32:44 UTC:** La tasa de error subió a 847 solicitudes/minuto (línea base: 12 solicitudes/minuto)
- **2024-03-12 14:45:00 UTC:** Causa raíz identificada: agotamiento del pool de conexiones en la réplica de user-db

## Mitigación

- **2024-03-12 14:47:00 UTC:** Mitigación desplegada: reiniciar los pods de la réplica de user-db (4 instancias)
- **2024-03-12 14:52:00 UTC:** 2 pods recuperados, la tasa de error bajó a 312 solicitudes/minuto
- **2024-03-12 14:58:00 UTC:** Los 4 pods recuperados, la tasa de error volvió a la línea base (12 solicitudes/minuto)
- **2024-03-12 15:30:00 UTC:** Incidente marcado como resuelto

## Impacto

- **2024-03-12 16:00:00 UTC:** Informe de impacto al cliente generado
- **Solicitudes fallidas:** 1,247
- **Usuarios afectados:** 312

## Acciones de seguimiento

- **2024-03-13 10:00:00 UTC:** Reunión de postmortem programada
- **2024-03-13 14:00:00 UTC:** Corrección de la causa raíz fusionada en la rama principal

## Lecciones aprendidas

1. El agotamiento del pool de conexiones en la réplica de user-db fue la causa raíz
2. Reiniciar los pods fue una mitigación eficaz (los 4 se recuperaron en 11 minutos)
3. El monitoreo detectó el problema en 14 segundos desde el primer error
4. La resolución completa se logró en 35 minutos desde la detección
