# Criterios de decisión

## Prioridad de los hallazgos
| Prioridad | Qué incluye | Ejemplos |
|---|---|---|
| 1 · Servicio o datos en riesgo | Discos, servicios caídos, certificados vencidos, respaldos fallidos | `Buffer I/O error`, volumen cifrado cerrado, `/mnt/…` sin montar, `respaldo-nocturno.service` fallido, certificado vencido |
| 2 · Seguridad | Exposición y parches | Puertos en `0.0.0.0` fuera de la lista, actualizaciones de seguridad, `.env` abiertos, socket de Docker |
| 3 · Rendimiento y orden | Latencias, modelos, versiones `:latest` | Modelo demasiado grande, swap, carga alta |

## Causas comunes tras un reinicio
| Síntoma | Causa probable | Acción propuesta (el usuario decide) |
|---|---|---|
| Volumen LUKS cerrado, carpetas sin montar, servicios que usan esas rutas fallan | Los volúmenes cifrados no se abren solos | Abrir con el script `reabrir-*` (pide frase), `sudo mount -a`, reiniciar los servicios dependientes |
| Errores de E/S en `sdX`, "device offline" | Disco externo desconectado, cable, alimentación o disco dañado | Revisar conexión; `sudo smartctl -a /dev/sdX`; **no** hacer `fsck` sin respaldo; planificar reemplazo si SMART falla |
| Nextcloud con 503 | Su carpeta de datos no está montada, base de datos caída o modo mantenimiento | Montar el disco de datos primero; luego `occ maintenance:mode --off` |
| Certificado vencido, `certbot.service` fallido | **Primero comprueba si el dominio aún se usa:** si el servicio ahora entra por un túnel de Cloudflare, el certificado propio ya no importa y el fallo es esperado. Si sí se usa: renovación falló (puerto 80 bloqueado, Apache caído) | Con túnel: retirar VirtualHost y certificado antiguos, y dejar `DOMINIO_HTTPS` vacío. Sin túnel: `sudo certbot renew --dry-run`; revisar reenvío 80/443 y `journalctl -u certbot` |
| Puertos 80/443 abiertos y un túnel de Cloudflare entregando a Apache | Apache escucha en todas las interfaces sin necesidad | Atar Apache a `127.0.0.1:80` y cerrar 443 y el reenvío del router; verificar que el túnel sigue respondiendo |
| Cliente de DDNS (`noip2`) activo y el dominio ya no resuelve | Servicio heredado | Confirmar que nada usa ese nombre y desactivarlo (`systemctl disable --now`) |
| `respaldo-nocturno.service` fallido | Destino de respaldo no montado o sin espacio | Resolver el montaje y ejecutar el respaldo a mano una vez; confirmar que los archivos no estén vacíos |
| Contenedor `exited` con `unless-stopped` | Detenido a mano o por error | Preguntar al usuario si debe estar activo; si no, eliminarlo |
| Contenedor `always` caído | Falla al arrancar (volumen, red, variable) | `docker logs`, corregir y `docker compose up -d` |
| Nodo no responde por SSH/ping | Apagado, suspendido, Tailscale caído | Encender, desactivar suspensión, `tailscale up` |
| Tailscale vía relay | NAT/UDP bloqueado | Abrir UDP 41641, revisar el router |
| Carpeta SMB sin respuesta | Nodo apagado o Samba caído | `systemctl status smbd` en el nodo; el montaje usa `automount`, se reintenta solo |
| LM Studio sin modelo | Servicio de usuario no arrancó o sin `linger` | `systemctl --user restart lmstudio`; `loginctl enable-linger` |
| `claude -p` "sesión caducada" | Autenticación vencida | El usuario inicia sesión de nuevo |
| Servicios `degraded` por `xrdp`, etc. | Unidades que no se usan | Preguntar si se desactivan (`systemctl disable --now`) |
| Puertos 22/445/139 en `0.0.0.0` en el nodo | Sin `ListenAddress` ni `bind interfaces only` | Atar a Tailscale/LAN y mantener `hosts allow`; firewall solo en `tailscale0` y LAN |

## Reglas de decisión para el usuario
- Una acción por vez, con su comando de verificación.
- Antes de cualquier cambio con riesgo de pérdida de datos (disco, fsck, borrado, formateo): confirmar que hay respaldo reciente y legible.
- Cambios de firewall, SSH o Samba: mantener una segunda sesión abierta mientras se prueba.
- Actualizaciones de seguridad: aplicar `apt upgrade` en horario tranquilo; reiniciar solo si lo pide el sistema.
- Si el hallazgo es una incertidumbre (no se sabe si algo debe estar activo), preguntar, no asumir.

## Modelos: armonía y ahorro de tokens
**Principio:** cada IA hace lo que mejor y más barato le corresponde, sin competir por el mismo recurso.

| Rol | Dónde | Qué modelo conviene | Tareas |
|---|---|---|---|
| Director | Claude | El más capaz disponible | Razonar, redactar, calcular, código complejo, revisar lo que devuelven los demás |
| Procesador de lotes y confidencial | Nodo con GPU (LM Studio) | Un solo modelo de 4–8 B en Q4, contexto 8k, según la VRAM medida (≈ `(VRAM_GB × 0,8 − 1,5) / 0,6` mil millones de parámetros) | Extracción, clasificación, resúmenes, correo, cuadernos, datos confidenciales |
| Auxiliar liviano | Servidor sin GPU (Ollama) | 0,5–1,5 B, `keep_alive` corto, 1 modelo, 1 petición a la vez | Solo tareas triviales y cortas (≲ 100 tokens de salida) |
| Claude remoto | Nodo con GPU | El del plan | Tareas largas sobre archivos que viven en el nodo |

**Armonía entre las IAs**
1. **Un modelo por GPU.** Si la lista de LM Studio muestra el mismo modelo dos veces, descarga el duplicado (libera VRAM).
2. **No duplicar** el mismo modelo en ambos equipos; que cada uno tenga una función distinta.
3. **Exclusión mutua por nodo** (candado del MCP): una tarea pesada a la vez por equipo.
4. **Margen de recursos:** VRAM libre ≥ 1,5 GB, RAM libre ≥ 25 %, sin swap. Si no, bajar tamaño, contexto o cuantización.
5. **Coherencia de configuración:** el id del modelo en LM Studio, en `red.env`, en el MCP (`RED_CORREO_MODELO`) y en las reglas (`CLAUDE.md`) debe ser el mismo.
6. **Medir antes de cambiar:** `medir_ias_paralelo.py`. Aceptar un cambio de modelo si mejora tok/s o calidad sin llevar el factor en paralelo por encima de ~1,5.

**Ahorro de tokens de Claude**
1. **Delegar cuando el modelo local lee mucho y devuelve poco** (clasificar 50 correos, extraer campos de un lote, resumir documentos largos). Delegar redacciones largas ahorra poco: Claude igual debe leerlas y revisarlas.
2. **Correo y cuadernos fuera del contexto del director:** `correo_buscar` → `correo_preguntar`; `cuaderno_preguntar`. El contenido lo lee el modelo local.
3. **Prompts cortos y precisos** al modelo local, con formato de salida fijo (JSON o lista) para que la respuesta sea breve y fácil de revisar.
4. **No delegar** tareas cortas o únicas (el coste de coordinar supera el ahorro) ni textos de más de ~8k tokens.
5. **Revisar siempre** la salida local, pero por muestreo cuando es un lote grande y la tarea lo permite.
6. Usa `red_registro` para ver el ahorro real y revisar mensualmente qué se delegó y qué falló.

**Cómo recomendar**
1. Toma del informe: hardware (núcleos, RAM, VRAM), modelos cargados y duplicados, tok/s efectivos, errores y uso real.
2. Si un modelo local supera lo que el hardware sostiene (p. ej. 3 B en 4 núcleos sin GPU), propón uno menor o derivar al nodo.
3. Si el nodo tiene VRAM libre > 3,5 GB, propón subir contexto o un modelo mayor, **medido** antes.
4. Si el reparto real difiere de la tabla (muchas tareas en el servidor), propón mover reglas.
5. Presenta la propuesta como tabla *equipo → modelo → contexto → tareas → cambio necesario* y pregunta qué aplicar.

## Accesos: autorización validada y cifrada (sección `accesos`)
Requisito del usuario: **todo acceso entre IAs, servidores, laptops y discos debe estar autenticado y cifrado.** Cada ruta se evalúa con dos preguntas: ¿quién puede entrar sin que se valide su identidad? y ¿va cifrado el tráfico y el dato en reposo?

| Hallazgo | Por qué importa | Acción propuesta |
|---|---|---|
| IA (Ollama/LM Studio) responde sin credencial | Cualquier dispositivo de la red privada puede usar el modelo y leer lo que se le envía | Dejar el motor en `127.0.0.1` y publicarlo con proxy que exija token y TLS (o `tailscale serve`), más ACL de Tailscale por etiqueta |
| Llave SSH privada sin passphrase | Quien copie el archivo (o el disco sin cifrar) entra a los otros equipos | Passphrase + `ssh-agent`; en `authorized_keys`: `from="<IP>",no-port-forwarding,no-agent-forwarding`; llave distinta por función |
| Samba sin `smb encrypt`, protocolo mínimo bajo, `bind interfaces only=no` | Tráfico SMB legible dentro de la LAN y servicio visible en todas las interfaces | `smb encrypt = required`, `server min protocol = SMB3`, `bind interfaces only = yes`; en el cliente, `seal` en fstab |
| Montaje SMB sin `seal` | No hay cifrado de protocolo (solo el de Tailscale) | Agregar `seal` a las opciones |
| Discos sin cifrado en reposo | Un robo o un disco retirado expone datos, llaves y `.env` | Cifrar con LUKS lo sensible; no guardar la llave del volumen cifrado en un disco sin cifrar |
| Dispositivo de Tailscale sin conexión hace días | Una identidad olvidada sigue autorizada | Quitarlo en el panel |
| ACL de Tailscale abiertas (todo con todo) | Un dispositivo comprometido alcanza todos los puertos | Etiquetas (`tag:servidor`, `tag:gpu`) y reglas puerto por puerto |
| MQTT anónimo o sin TLS fuera de localhost | Cualquiera publica o escucha mensajes | `allow_anonymous false`, contraseña, TLS |

Orden de aplicación sugerido: 1) autenticar las IAs, 2) cifrar Samba, 3) proteger llaves SSH, 4) ACL de Tailscale y limpiar dispositivos, 5) cifrado en reposo. Cada cambio de SSH, firewall o Samba se hace con una segunda sesión abierta y se verifica con `--solo accesos`.
