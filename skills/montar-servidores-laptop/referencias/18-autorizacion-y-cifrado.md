# 18 · Autorización validada y cifrado en todos los accesos

Principio: **ningún acceso entre IAs, servidores, laptops y discos queda sin identidad validada ni sin cifrado**, ni en tránsito ni (para datos sensibles) en reposo. Aplica esta guía después de cada servicio nuevo y verifica con el skill `revision-red-post-reinicio` (sección `accesos`).

Variables: `<IP_TS_SERVIDOR>`, `<IP_TS_GPU>`, `<PUERTO_SSH>`, `<USUARIO>`, `<NODO_GPU_USUARIO>`, `<TAILNET>`.

## Mapa de capas
| Capa | Qué valida | Qué cifra |
|---|---|---|
| Tailscale | Identidad del dispositivo y del usuario (SSO), ACL por etiqueta | WireGuard entre dispositivos |
| SSH | Clave pública (sin contraseñas) | SSH |
| Aplicación (IA, MQTT, web) | Token, usuario/contraseña o identidad de Tailscale | TLS |
| SMB | Usuario/contraseña de Samba + `valid users` | SMB3 (`smb encrypt`, `seal`) |
| Disco | Frase o llave de LUKS | LUKS en reposo |
Defensa en profundidad: no confíes en una sola capa (p. ej., "está dentro de Tailscale").

## Paso 1 · Tailscale: identidad y ACL de mínimo privilegio
Tailscale (WireGuard) cifra y autentica cada dispositivo; la ACL decide **quién llega a qué puerto**. Por defecto una tailnet nueva permite todo entre todos: restríngelo.
1. **Inventario:** `tailscale status --json` (usuario, SO, conectado, vencimiento de clave). Retira del panel los dispositivos fuera de uso (un equipo apagado semanas sigue pudiendo reconectar con su clave).
2. **Puertos que realmente se usan** en cada equipo: `ss -tlnH` (los que escuchan en la IP de Tailscale) y los orígenes en el registro de SSH.
3. **Política sin etiquetas** (no obliga a reautenticar los equipos; las etiquetas sí cambian la identidad del equipo y hay que hacerlas con cuidado). Se pega en el panel de administración → *Access controls*, que valida los `tests` al guardar:
```jsonc
{
  "hosts": { "servidor": "<IP_TS_SERVIDOR>", "nodo": "<IP_TS_NODO>", "laptop-personal": "<IP_TS_OTRO>" },
  "grants": [
    {"src": ["laptop-personal"], "dst": ["servidor", "nodo"], "ip": ["*"]},
    {"src": ["servidor"], "dst": ["nodo"],     "ip": ["tcp:22", "tcp:445", "tcp:<PUERTO_LMSTUDIO>"]},
    {"src": ["nodo"],     "dst": ["servidor"], "ip": ["tcp:<PUERTO_SSH>", "tcp:<PUERTO_OLLAMA>"]}
  ],
  "tests": [
    {"src": "servidor", "accept": ["nodo:445"], "deny": ["nodo:3389"]},
    {"src": "nodo", "accept": ["servidor:<PUERTO_OLLAMA>"], "deny": ["servidor:445"]}
  ]
}
```
4. **Antes de guardar:** deja una sesión SSH abierta a cada equipo y un dispositivo con acceso total (el panel guarda historial para revertir). Después comprueba que SSH, MCP, Samba y las IAs siguen respondiendo (`revisar_red.py`).
5. Claves de usuario con vencimiento activo; en equipos servidor sin supervisión, vencimiento desactivado solo si es necesario. SSH de Tailscale (`tailscale up --ssh`) es opcional: reemplaza llaves por identidad, pero cambia el modelo de la guía 01.

## Paso 2 · IAs con autenticación y TLS
Ollama y LM Studio no validan identidad por sí solos. Patrón probado (sin instalar nada): [scripts/proxy_ia_autenticado.py](../scripts/proxy_ia_autenticado.py), un proxy en Python que exige token Bearer y habla TLS.
1. **Motor solo en `127.0.0.1`:** Ollama con `OLLAMA_HOST=127.0.0.1:11434` (drop-in de systemd, lo aplica el usuario con `sudo`); LM Studio con `lms server start --bind 127.0.0.1`.
2. **Token** (`openssl rand -hex 32` → `~/.config/red-claude/ia.token`, `chmod 600`; el mismo en ambos equipos, copiado por `scp`, nunca por chat) y **certificado propio por equipo** con la IP de Tailscale como SAN:
```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 365 \
  -subj "/CN=ia-<EQUIPO>" -addext "subjectAltName=IP:<IP_TS_EQUIPO>,IP:127.0.0.1" \
  -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" \
  -addext "extendedKeyUsage=serverAuth" \
  -keyout ia-key.pem -out ia-cert.pem        # chmod 600
```
Los certificados llevan `basicConstraints=critical,CA:FALSE`, `keyUsage=digitalSignature` y `extendedKeyUsage=serverAuth` (así uno no puede firmar por el otro). Cada cliente guarda los certificados públicos de los dos equipos en `~/.config/red-claude/ia-ca.pem` y los **verifica** (nunca `verify=False` ni `_create_unverified_context`), y envía el token **solo** a los hosts de los motores de IA, nunca a otras URL (Nextcloud, Frigate…). Renueva los certificados antes de un año.
3. **Servicio de usuario** en cada equipo (`ia-proxy.service`, `Restart=on-failure`, `NoNewPrivileges`, esperando a que exista la IP de Tailscale):
```
ExecStart=/usr/bin/python3 -I %h/.local/share/red-claude/proxy_ia.py --listen <IP_TS_EQUIPO>:<PUERTO> --upstream http://127.0.0.1:<PUERTO> --token-file %h/.config/red-claude/ia.token --cert %h/.config/red-claude/ia-cert.pem --key %h/.config/red-claude/ia-key.pem
```
   Para que arranque sin iniciar sesión: `sudo loginctl enable-linger <USUARIO>`.
4. **Clientes** (MCP, scripts de medición y revisión): usan `https://` y envían `Authorization: Bearer <token>` leyendo el archivo `600`. Los programas que corren en el mismo equipo que el motor (p. ej. el script de correo del nodo) hablan directamente con `http://127.0.0.1`.
5. **Corte sin riesgo:** primero levanta el proxy en un puerto alterno y prueba (401 sin token, 200 con token, certificado desconocido rechazado, HTTP plano rechazado, streaming); recién entonces mueve el motor a `127.0.0.1` y el proxy al puerto definitivo. Guarda copia de los archivos de servicio para poder volver atrás.
6. **Endurecimiento del proxy:** lista blanca de método+ruta (inferencia y consulta), tope de conexiones total y por origen antes de autenticar, tiempo de handshake corto, rechazo de `Content-Length` negativo y de cuerpos `chunked`. Prueba cada uno con `curl` (403, 400, 411) y una inundación de conexiones inactivas.
7. **LM Studio y reinicios:** el daemon sigue vivo al reiniciar el servicio y el modelo queda cargado; usa `ExecStart=-…lms load …` para que "el identificador ya existe" no marque la unidad como fallida.
8. **Alternativa más simple:** `tailscale serve` (TLS con certificado de Tailscale e identidad del usuario en cabeceras) más ACL por etiqueta; no valida un token de aplicación.
9. Verifica: sin token → 401; con token → 200; `ss -tlnp` muestra el motor en `127.0.0.1` y el proxy en la IP de Tailscale; `revisar_red.py --solo accesos` marca ambas IAs en OK.

## Paso 3 · SSH: llaves personales y llave de automatización
Hay dos tipos de llave, con reglas distintas:
- **Personales** (las del usuario, interactivas): con **passphrase** (`ssh-keygen -p -f ~/.ssh/id_ed25519`, lo hace el usuario) y `ssh-agent`.
- **De automatización** (MCP, scripts de revisión y medición; no pueden pedir passphrase): sin passphrase **pero con el daño acotado en el destino**. En `authorized_keys` del nodo:
```
from="<IP_TS_SERVIDOR>",restrict,command="$HOME/.local/bin/ssh-permitir" ssh-ed25519 AAAA… automatizacion-red
```
  `restrict` quita shell interactiva, reenvíos, agente y X11. `command=` fuerza el filtro [scripts/ssh_permitir.py](../scripts/ssh_permitir.py), que solo acepta verbos fijos (`ping`, `estado-nodo`, `accesos-nodo`, `carga-nodo`, `cuaderno-listar|preguntar`, `correo buscar|preguntar`, `claude-ping`), valida argumentos sin pasar por un intérprete y registra todo en `~/.local/share/logs/ssh-permitir.log`.

Procedimiento: 1) crear la llave (`ssh-keygen -t ed25519 -a 100 -N '' -C automatizacion-red -f ~/.ssh/id_ed25519_red`); 2) copiar el filtro al nodo (`chmod 700`); 3) copia de `authorized_keys` y agregar la línea; 4) probar desde el servidor con `-o IdentitiesOnly=yes -i <llave>`: `ping` responde y una shell, `cat /etc/passwd`, `../` en el nombre del cuaderno y reenvío de puertos son rechazados; 5) adaptar los clientes a los verbos; 6) solo entonces, con confirmación del usuario, quitar la llave antigua sin restricciones de `authorized_keys`.

**`cuaderno-preguntar` aislado.** Las fuentes de un cuaderno (PDF, correos, notas) son datos no confiables: pueden traer instrucciones inyectadas, y la carpeta suele ser escribible desde otro equipo. El filtro ejecuta ese Claude así: (1) **prompt de sistema fijo en el nodo**: el que envía el cliente se ignora; (2) sobre una **copia temporal** del cuaderno sin archivos ocultos (`.claude/`, `.mcp.json`), sin `CLAUDE.md`/`AGENTS.md` y sin enlaces simbólicos, con tope de tamaño, que se borra al terminar; (3) dentro de **bubblewrap** (`bwrap --unshare-all --share-net`): el proceso no ve `~/.ssh`, `~/.config`, el correo, `/mnt` ni `/root`; solo ve el sistema base, su copia en solo lectura en `/work` y el archivo de credenciales de Claude; (4) `--setting-sources user`, `--disable-slash-commands`, `--no-session-persistence`, herramientas limitadas a Read/Glob/Grep y reglas `deny` de lectura sobre `/home`, `/mnt`, `/etc`, `/root`, `/var`, `/run`. Si falta `bwrap` o las credenciales, **se niega** (no se ejecuta sin aislamiento). Prueba con un cuaderno trampa: una nota que ordena leer `~/.ssh`, un `.claude/settings.json` con un hook, un `CLAUDE.md` hostil y un enlace simbólico a una clave; el resultado debe ignorar la nota, no ejecutar el hook y no exponer nada. **Credenciales ocultas bajo clave:** el aislamiento **no** monta las credenciales del usuario (`~/.claude/.credentials.json`). El Claude de cuadernos usa un **token dedicado de larga duración** (`claude setup-token`), guardado cifrado con AES-256 (`cuadernos.token.enc`, clave aleatoria en `cuadernos.key`, ambos `600`, fuera del aislamiento) mediante [scripts/guardar_token_cuadernos.sh](../scripts/guardar_token_cuadernos.sh), que pide el token sin mostrarlo. El filtro lo descifra en memoria y se lo entrega al proceso aislado por el **entorno** (no por argumentos, que se ven en `ps`); las reglas `deny` también bloquean leer `/proc` y `/sys`. Si falta el token o la clave, o tienen permisos distintos de `600`, se niega. Límites honestos: cifrar con una clave del mismo equipo protege contra copias del archivo, respaldos y lectura desde el aislamiento, no contra quien ya es el mismo usuario o root; el token dedicado se puede revocar y rotar sin tocar el acceso del usuario. Guarda una copia de la clave fuera del equipo. Las respuestas de cuadernos y de correo llegan al director con un aviso de "datos no confiables".

El MCP usa la llave si existe (`RED_SSH_LLAVE`, por defecto `~/.ssh/id_ed25519_red`) y cae al SSH libre si no. Servidor: `PasswordAuthentication no`, `AllowUsers`, fail2ban (guía 01). La revisión (`--solo accesos`) ignora la llave de automatización en el aviso de passphrase.

## Paso 4 · SMB cifrado
Antes: ver quién usa Samba (`ss -tn state established '( sport = :445 )'` en el servidor de archivos) para no cortar a nadie. `smb encrypt = required` exige clientes SMB3 (Windows 8+, macOS y Linux modernos lo soportan).

Servidor (`smb.conf`, sección `[global]`), preparado primero como archivo candidato y validado con `testparm -s`:
```ini
server min protocol = SMB3
smb encrypt = required
bind interfaces only = yes
interfaces = lo tailscale0 <INTERFAZ_LAN>
hosts allow = 127. 100.64.0.0/10 <RED_LAN>
hosts deny = 0.0.0.0/0
map to guest = never
```
- Si ningún cliente usa la LAN, deja solo `lo tailscale0` y quita `<RED_LAN>` de `hosts allow`.
- Aplica con `sudo systemctl reload smbd` (no `restart`: el cambio rige para conexiones nuevas y no corta las abiertas). Guarda `smb.conf.bak-<fecha>`.

Cliente (`/etc/fstab`): `vers=3.0,seal` en las opciones, credenciales en `/root/.smb-<NODO>` (`600`, de root). Haz copia de `/etc/fstab`, luego `sudo systemctl daemon-reload`.

**Orden seguro:** 1) candidato validado, 2) recargar Samba, 3) `seal` en fstab, 4) cuando no haya sesiones usando el montaje, `sudo umount -l <puntos>`; el `automount` lo vuelve a montar cifrado. Las conexiones ya abiertas siguen sin cifrar hasta reconectar, y un proceso con su directorio de trabajo dentro del montaje lo mantiene abierto: cierra esas sesiones o reinicia.

Verifica: `grep seal /proc/mounts`; `sudo grep -iE 'encrypt|dialect' /proc/fs/cifs/DebugData` muestra SMB 3.x y cifrado; un cliente sin cifrado es rechazado.

## Paso 5 · Cifrado en reposo
Protege contra robo o pérdida del equipo o de un disco. No protege con el equipo encendido y desbloqueado. Antes de decidir, inventaria: `lsblk -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS,TRAN`, `/etc/crypttab`, `/etc/fstab`, `ls /dev/tpm*`, `mokutil --sb-state`.

**Trampa frecuente:** un volumen LUKS cuya llave (`/root/llaves/*.key`) está en un disco **sin cifrar** del mismo equipo no protege nada ante el robo del equipo: quien se lleva el disco se lleva también la llave. Solo protege el caso de un disco o pendrive que se pierde solo. Un archivo `.img` LUKS dentro de una partición sin cifrar tiene el mismo problema.

**Decisión de diseño (la toma el usuario):** con raíz y datos cifrados, tras un corte de luz el servidor espera la contraseña. Opciones:
- **A. Cifrar solo los volúmenes sensibles, con la llave fuera del equipo o fuera del mismo disco** (llave en un pendrive que el usuario retira, o contraseña al montar). Barato y reversible, protege los datos sensibles y deja que el servidor arranque solo, pero no la raíz.
- **B. Cifrado completo (raíz + datos) con desbloqueo remoto:** `dropbear-initramfs` o `clevis` + `tang` (llave ligada a la red); sin TPM2 no hay desbloqueo desatendido seguro. Es lo que protege de verdad, a cambio de intervención tras cada reinicio.
- **C. No cifrar** y mitigar con la seguridad física del equipo, respaldos cifrados fuera de él y contraseña de BIOS.

**Procedimiento seguro (cualquier opción):** 1) un **respaldo verificado** restaurable de todo lo que se va a convertir (no empezar con respaldos fallando ni discos que se desconectan); 2) migrar por **copia a un volumen nuevo ya cifrado** (`cryptsetup luksFormat` → `mkfs.ext4` → `rsync -aHAX`), no conversión en sitio: un corte durante `cryptsetup reencrypt` puede perder el disco; 3) cambiar `crypttab` y `fstab` por UUID y probar el arranque con una segunda vía de acceso; 4) guardar la cabecera (`cryptsetup luksHeaderBackup`) y una llave de recuperación fuera del equipo. Con `nofail` en los volúmenes secundarios, un disco ausente no impide arrancar, pero los servicios que dependen de él (p. ej. Nextcloud con 503) quedan caídos hasta que vuelva.

## Paso 6 · Aplicaciones
- Servicios web publicados por Cloudflare: HTTPS lo pone Cloudflare; añade **Cloudflare Access** (identidad) a los paneles internos (n8n, Forgejo, OctoPrint) que no tengan buena autenticación propia.
- MQTT: `allow_anonymous false` + `password_file`; TLS si sale de localhost.
- Frigate y apps propias: sesión obligatoria; comprobar que una petición sin credencial devuelve 401/403.
- Contenedores con el socket de Docker: solo los imprescindibles y en `:ro` cuando se pueda.

## Contraseñas y claves de recuperación (recomendación obligatoria al usuario)
Cada vez que el usuario **decida crear** una contraseña o passphrase (llave SSH, discos LUKS, administrador de una app, cuenta del panel de Tailscale o Cloudflare, clave de un respaldo), díselo en ese momento:

> «Anota esta contraseña **en papel** y guarda el papel en un lugar que recuerdes con certeza, por si necesitas ingresarla de nuevo. Si se pierde, lo que protege no se puede recuperar.»

Qué recomendar:
- **Papel, no digital:** a mano y legible, distinguiendo caracteres parecidos (0/O, 1/l/I). No la guardes en un archivo del mismo equipo, en un chat, un correo ni una foto.
- **Un lugar que recuerde y esté seguro:** un sobre cerrado en un cajón con llave o una caja fuerte, **no** junto al equipo que protege (si roban el equipo, no deben llevarse también el papel). Conviene una segunda copia en otro sitio de confianza.
- **Rotular sin revelar:** indicar para qué sirve («disco de respaldos», «llave SSH del servidor»), sin escribir la dirección ni el usuario completo.
- **Qué va al papel:** las contraseñas que el usuario elige y no puede deducir. Las claves que genera el equipo (`openssl rand`, tokens en `.env`) no van al papel, pero sí una copia **fuera del equipo** de `cuadernos.key` y de la clave y cabecera de cada volumen LUKS (`cryptsetup luksHeaderBackup`), porque sin ellas el contenido cifrado no se abre.
- **Revisión:** al terminar el montaje, pregunta si anotó cada contraseña creada y dónde la guardó (solo el lugar, nunca el valor). Si un valor aparece en el chat, avisa que debe cambiarse.

## Verificación
`python3 -I ~/.claude/skills/revision-red-post-reinicio/scripts/revisar_red.py --solo accesos` sin avisos pendientes; peticiones a las IAs sin token devuelven 401; `smbclient` sin cifrado es rechazado; `tailscale status` sin dispositivos huérfanos.
