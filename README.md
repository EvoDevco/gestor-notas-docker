# Gestor de Notas Minimalista — Arquitectura Multi-contenedor con Docker

Aplicación web **multiusuario** de gestión de notas desplegada sobre una infraestructura **aislada en Docker**, diseñada con enfoque en segmentación de redes, seguridad básica y buenas prácticas DevOps.

## Arquitectura y Redes

```text
[ Navegador ]
      │  (Puerto 80)
      ▼
┌───────────────┐
│     Nginx     │  ← Red: red_publica (Reverse Proxy + Frontend estático)
└───────┬───────┘
        │  /api/*
        ▼
┌───────────────┐
│  Backend API  │  ← Puente: red_publica + red_interna (Python / Flask)
└───────┬───────┘
        │  (Puerto 5432 interno)
        ▼
┌───────────────┐
│  PostgreSQL   │  ← Red: red_interna (internal: true, sin salida a internet)
└───────────────┘