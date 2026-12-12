# Variables que debes pedir al usuario

Los valores de ejemplo son ficticios. Usa `192.0.2.x` y `100.64.0.x` solo como referencia de formato.

## Generales
| Variable | Ejemplo ficticio | Se usa en |
|---|---|---|
| `<USUARIO>` | `operador` | todo |
| `<HOSTNAME>` | `servidor` | 01 |
| `<IP_LAN>` | `192.0.2.10` | 01, 06 |
| `<IP_TS_SERVIDOR>` | `100.64.0.10` | 01, 06, 08, 09 |
| `<IP_TS_GPU>` | `100.64.0.20` | 02, 09 |
| `<PUERTO_SSH>` | `2222` | 01 |
| `<ZONA_HORARIA>` | `America/Santiago` | 03, 07 |

## Dominio y publicación
| Variable | Ejemplo | Se usa en |
|---|---|---|
| `<DOMINIO>` | `ejemplo.cl` | 05, 06, 07 |
| `<SUBDOMINIO_NUBE>` | `nube` | 04, 05 |
| `<NOMBRE_TUNEL>` | `tunel-casa` | 05 |
| `<SUBDOMINIO_GIT>` | `git` | 06 |
| `<SUBDOMINIO_N8N>` | `automatiza` | 07 |
| `<EMAIL_ADMIN>` | `admin@ejemplo.cl` | 06 |

## Discos y rutas
| Variable | Ejemplo | Se usa en |
|---|---|---|
| `<DISCO_DATOS>` | `/dev/sdb1` → `/mnt/data` | 02, 04 |
| `<DISCO_NUBE>` | `/dev/sdc1` → `/mnt/nube` | 04 |
| `<DISCO_REPO>` | LUKS `repositorio` → `/mnt/repositorio` | 02, 08 |
| `<DISCO_GIT>` | LUKS `git` → `/mnt/git` | 02, 06 |

## Servicios
| Variable | Ejemplo | Se usa en |
|---|---|---|
| `<CAMARAS>` | `cam1 rtsp://192.0.2.50:554/stream` | 08 |
| `<PUERTO_OCTOPRINT>` | `5000` | 10 |
| `<PUERTO_INVENTARIO>` | `8766` | 10 |
| `<NODO_GPU_USUARIO>` | `usuario-gpu` | 09 |
| `<MODELO_LOCAL>` | `modelo-local` (alias elegido en la guía 16) | 09 |

## Segundo nodo, compartición y hardware
| Variable | Ejemplo | Se usa en |
|---|---|---|
| `<IP_LAN_GPU>` / `<INTERFAZ_LAN>` | `192.0.2.20` / `enp1s0` | 12, 14 |
| `<RED_LAN>` | `192.0.2.0/24` | 14 |
| `<RECURSO>` / `<CARPETA_COMPARTIDA>` | `trabajo` / `/mnt/trabajo` | 14 |
| `<USUARIO_SMB>` / `<NOMBRE_NETBIOS>` | `operador` / `NODO-GPU` | 14 |
| `<TAILNET>` / etiquetas | `ejemplo.ts.net` / `tag:servidor`, `tag:gpu` | 14 |
| Hardware por equipo (CPU, RAM, GPU/VRAM, disco) | se mide con la guía 16 | 16 |
| `<ID_MODELO_EN_LMSTUDIO>` | el que resulte de la guía 16 | 12 |
| Idioma principal y tipo de textos | `español`, técnicos | 16 |

## Secretos (nunca por chat)
Contraseña de MariaDB por app, contraseña de admin de Forgejo, `TUNNEL_TOKEN`, `N8N_ENCRYPTION_KEY`, contraseñas de Postgres, de MQTT y de cámaras, frase de los discos LUKS, credenciales SMB. Se generan localmente y quedan en `.env` o en archivos `600`.
