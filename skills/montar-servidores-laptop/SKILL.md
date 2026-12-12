---
name: montar-servidores-laptop
description: Guía paso a paso para montar desde cero un servidor casero en una laptop Ubuntu con Docker, Caddy, túnel Cloudflare, Nextcloud (por túnel), MariaDB, Forgejo (Git y CI), n8n, Frigate/Mosquitto/Home Assistant, Ollama + MCP, OctoPrint, respaldos nocturnos, discos cifrados, Tailscale y SSH endurecido. Usar cuando el usuario quiera replicar, instalar o documentar alguno de esos servidores o todo el conjunto. Pide al usuario los datos reales (dominios, IPs, usuarios, discos); nunca los inventes ni los pegues en el chat.
---

# Montar los servidores de la laptop

Este skill reproduce una arquitectura probada. Todos los valores de las guías son **ficticios** (`ejemplo.cl`, `100.64.0.x`, `<USUARIO>`). Tu trabajo es obtener los reales del usuario y sustituirlos.

## Cómo trabajar

1. **Entrevista inicial.** Lee [referencias/variables.md](referencias/variables.md) y pregunta solo por las variables de los servicios que el usuario quiere. Pregunta por grupos, no una por una. Si el usuario no sabe un valor, propón uno por defecto y dilo.
2. **Elegir servicios.** Muestra la lista de abajo y pregunta cuáles quiere. Respeta las dependencias.
3. **Ejecutar guía por guía**, en el orden de la tabla. Cada guía termina con una sección **Verificación**; no pases a la siguiente sin que pase.
4. **Antes de cada paso con `sudo`, cifrado de discos, formateo, DNS o borrado:** explica qué hace y pide confirmación. Los comandos con `sudo` los ejecuta el usuario; entrégalos listos.
5. **Secretos.** Contraseñas, tokens de túnel y claves se generan en el equipo (`openssl rand -base64 24`) y se guardan en archivos `.env` con `chmod 600`. No se imprimen ni se pegan en el chat. Si un valor secreto aparece en la conversación, avisa al usuario.
   **Contraseñas que el usuario decide crear** (passphrase de llaves SSH, contraseña de discos cifrados, administrador de Nextcloud, clave de recuperación, etc.): cada vez que se cree una, recomiéndale **anotarla en papel y guardarlo en un lugar físico seguro que recuerde**, por si hay que reingresarla (tras un reinicio, una restauración o un cambio de equipo). Si la olvida, lo cifrado no se recupera. Dile también qué hacer y qué no (guía 18, «Contraseñas y claves de recuperación»).
6. **Guarda un registro** de lo que se hizo (script `instalar-<servicio>.sh` con `.log`), como en la instalación original.

## Servicios y orden

| Orden | Guía | Qué instala | Depende de |
|---|---|---|---|
| 1 | [01-base-red-seguridad.md](referencias/01-base-red-seguridad.md) | SSH endurecido, Tailscale, firewall, fail2ban | nada |
| 2 | [02-discos-cifrados-montajes.md](referencias/02-discos-cifrados-montajes.md) | Discos LUKS, `/etc/fstab`, SMB entre equipos | 1 |
| 3 | [03-docker-mariadb.md](referencias/03-docker-mariadb.md) | Docker y MariaDB con socket compartido | 1 |
| 4 | [04-nextcloud-apache.md](referencias/04-nextcloud-apache.md) | Nextcloud sobre Apache local, publicado por el túnel de Cloudflare | 3 |
| 5 | [05-publicacion-cloudflare-caddy.md](referencias/05-publicacion-cloudflare-caddy.md) | Túnel Cloudflare + Caddy que publica apps por etiquetas | 3 |
| 6 | [06-forgejo-runner-apps.md](referencias/06-forgejo-runner-apps.md) | Git propio, CI y plantilla de app web | 3, 5 |
| 7 | [07-n8n.md](referencias/07-n8n.md) | Automatización n8n + Postgres con su túnel | 3 |
| 8 | [08-homelab-frigate-mqtt-ha.md](referencias/08-homelab-frigate-mqtt-ha.md) | Cámaras (Frigate), MQTT, Home Assistant | 3 |
| 9 | [09-ia-local-ollama-mcp.md](referencias/09-ia-local-ollama-mcp.md) | Ollama, LM Studio, servidor MCP de reparto | 1 |
| 10 | [10-octoprint-inventario3d.md](referencias/10-octoprint-inventario3d.md) | Impresora 3D y app de inventario | 1 |
| 11 | [11-respaldos-acceso-remoto.md](referencias/11-respaldos-acceso-remoto.md) | Respaldo nocturno, RustDesk | 2, 3 |
| 12 | [12-nodo-gpu.md](referencias/12-nodo-gpu.md) | Segundo nodo con GPU: Tailscale, SSH, Claude remoto, LM Studio | 1 |
| 13 | [13-interrelacion-ias.md](referencias/13-interrelacion-ias.md) | Cómo conversan las IAs de ambos equipos y pruebas | 9, 12, 16 |
| 14 | [14-discos-compartidos-tailscale.md](referencias/14-discos-compartidos-tailscale.md) | Samba/SMB entre equipos, ACL de Tailscale | 1, 12 |
| 15 | [15-revision-vulnerabilidades.md](referencias/15-revision-vulnerabilidades.md) | Auditoría de seguridad y informe de hallazgos | todas las instaladas |
| 16 | [16-hardware-y-eleccion-de-modelos.md](referencias/16-hardware-y-eleccion-de-modelos.md) | Inventario de hardware y elección de modelos Ollama/LM Studio | 12 |

| 18 | [18-autorizacion-y-cifrado.md](referencias/18-autorizacion-y-cifrado.md) | Autenticación validada y cifrado en todos los accesos (IAs, SSH, SMB, Tailscale, discos) | todas |
| 17 | [17-medicion-paralelo-y-optimizacion.md](referencias/17-medicion-paralelo-y-optimizacion.md) | Medir las 4 IAs a la vez, ver la sobrecarga y proponer mejoras (usa `scripts/medir_ias_paralelo.py`) | 9, 12, 13, 16 |

**Orden recomendado para la parte de IA:** 12 (nodo) → 16 (hardware y modelos) → 9 (Ollama, LM Studio, MCP) → 14 (discos compartidos) → 13 (interrelación y pruebas) → 17 (medición en paralelo y ajustes). Cierra **siempre** con la 15 (vulnerabilidades).

## Reglas generales

- **Seguridad de accesos (requisito central):** todo acceso entre IAs, servidores, laptops y discos debe tener identidad validada y cifrado. Aplica la guía 18 después de cada servicio y verifica con `revision-red-post-reinicio` (`--solo accesos`).

- Una guía a la vez; resume qué quedó corriendo al terminar cada una (`docker ps`, `systemctl status`, `ss -tlnp`).
- Publica los puertos de servicios internos solo en `127.0.0.1` o en la IP de Tailscale, nunca en `0.0.0.0`, salvo el SSH elegido. Con túnel de Cloudflare no se abren 80/443 en el router ni se usan DDNS o certificados propios.
- Contenedores con `restart: unless-stopped`. Servicios del sistema con `Restart=on-failure` y `NoNewPrivileges=true`.
- Los volúmenes con datos importantes llevan la etiqueta `respaldo: "si"` (ver guía 11).
- Si un paso no coincide con el sistema del usuario (otra distro, otra versión), dilo y adapta; estas guías vienen de Ubuntu 22.04 con Docker Compose v2.
