# Cronología del incidente #INC-2024-447

- 2024-03-12 14:23:01 UTC: El monitoreo detecta 3 errores 5xx consecutivos en /api/users
- 2024-03-12 14:23:15 UTC: PagerDuty alerta al ingeniero de guardia
- 2024-03-12 14:25:00 UTC: El ingeniero de guardia confirma la alerta
- 2024-03-12 14:32:44 UTC: La tasa de error sube a 847 solicitudes/minuto (línea base: 12 solicitudes/minuto)
- 2024-03-12 14:45:00 UTC: Causa raíz identificada: agotamiento del pool de conexiones en la réplica de user-db
- 2024-03-12 14:47:00 UTC: Mitigación desplegada: reiniciar los pods de la réplica de user-db (4 instancias)
- 2024-03-12 14:52:00 UTC: 2 pods recuperados, la tasa de error baja a 312 solicitudes/minuto
- 2024-03-12 14:58:00 UTC: Los 4 pods recuperados, la tasa de error vuelve a la línea base (12 solicitudes/minuto)
- 2024-03-12 15:30:00 UTC: Incidente marcado como resuelto
- 2024-03-12 16:00:00 UTC: Informe de impacto al cliente generado: 1,247 solicitudes fallidas, 312 usuarios afectados
- 2024-03-13 10:00:00 UTC: Reunión de postmortem programada
- 2024-03-13 14:00:00 UTC: Corrección de la causa raíz fusionada en la rama principal
