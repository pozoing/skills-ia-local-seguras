# Equipos de la red (plantilla: completar con los datos reales del usuario)

Valores ficticios de ejemplo. No guardes aquí datos reales si vas a publicar este archivo.

## <EQUIPO_DIRECTOR>
- Hostname `<HOST_DIRECTOR>`, IP privada `<IP_TS_DIRECTOR>`, usuario `<USUARIO>`.
- CPU `<NUCLEOS>` núcleos, RAM `<GB>`, GPU `<SI/NO>`.
- Aquí corre Claude Code (director).
- Motor local: `<MOTOR>` con `<MODELO_PEQUENO>`.

## <EQUIPO_NODO>
- Hostname `<HOST_NODO>`, IP privada `<IP_TS_NODO>`, usuario `<USUARIO_NODO>`. SSH con llave y alias `<ALIAS>`.
- CPU `<NUCLEOS>`, RAM `<GB>`, GPU `<MODELO_GPU>` con `<VRAM>` GB.
- Claude Code en `<RUTA_CLAUDE>`.
- Motor local: `<MOTOR>` con `<MODELO>` (contexto `<CTX>`, rendimiento medido `<TOK_S>` tok/s).
- Carpeta compartida por SMB: vive en este equipo; si se apaga, desaparece.

## Motor local en el nodo
- Servicio de usuario `<UNIT>` (sin sudo); servidor en `<IP_TS_NODO>:<PUERTO>` con token y TLS (guía 18).
- Reiniciar o recargar: `ssh <ALIAS> systemctl --user restart <UNIT>`.

## Correo corporativo (opcional)
- Cuentas `<CUENTAS>`; historial sincronizado cada `<MIN>` min en el nodo e indexado.
- Desactivar la sincronización: `ssh <ALIAS> systemctl --user disable --now <TIMER>`.
