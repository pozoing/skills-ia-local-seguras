# 12 · Crear el segundo nodo (equipo con GPU)

Variables: `<NODO_GPU_USUARIO>`, `<IP_TS_GPU>`, `<IP_TS_SERVIDOR>`, `<MODELO_LOCAL>`. Requiere guía 01 en el servidor.

Rol del nodo: ejecutar el modelo local más capaz, guardar el correo indexado, alojar la carpeta compartida de trabajo y correr un Claude remoto para tareas largas sobre sus archivos.

## Paso 1 · Sistema base (el usuario ejecuta los `sudo`)
```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y openssh-server samba cifs-utils notmuch isync poppler-utils
sudo ubuntu-drivers install       # controlador de la GPU; reiniciar y verificar con nvidia-smi
```
Si la VRAM es limitada (p. ej. 8 GB), elige modelos de 4B–8B cuantizados.

## Paso 2 · Tailscale
Instalar y unir a la misma tailnet que el servidor (guía 01, paso 2): `sudo tailscale up`. Anota `<IP_TS_GPU>` con `tailscale ip -4`. Desactiva el vencimiento de la clave del nodo desde el panel de Tailscale si el equipo debe quedar siempre disponible.

## Paso 3 · SSH
Mismo endurecimiento que la guía 01 (solo clave, `AllowUsers <NODO_GPU_USUARIO>`). Para limitar la exposición, que SSH escuche solo en la IP de Tailscale y en la LAN:
```
ListenAddress <IP_TS_GPU>
ListenAddress <IP_LAN_GPU>
```
Desde el servidor, con la llave **personal** (con passphrase): `ssh-copy-id <NODO_GPU_USUARIO>@<IP_TS_GPU>` y alias `gpu` en `~/.ssh/config`. Las IAs y los scripts **no** usan esta llave: se les da una llave de automatización restringida (guía 18, paso 3). Prueba: `ssh gpu hostname`.

## Paso 4 · Claude Code remoto
Instalar el CLI de Claude Code en `~/.local/bin/claude` y autenticarlo (inicio de sesión interactivo del usuario). Uso desde el director: `ssh gpu 'claude -p "<tarea completa>"'`. Este Claude no hereda las reglas ni el MCP del director: la instrucción debe ser completa y autosuficiente. En modo solo lectura para cuadernos y correo.

## Paso 5 · Modelo local (LM Studio)
Ver guía 09, paso 2. Servicio de usuario `oneshot` con `RemainAfterExit=yes`:
```ini
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=/bin/bash -c 'for i in $(seq 60); do ip -4 addr | grep -q "<IP_TS_GPU>/" && exit 0; sleep 2; done; exit 1'
ExecStart=%h/.lmstudio/bin/lms daemon up
ExecStart=%h/.lmstudio/bin/lms server start --bind 127.0.0.1 --port 1234
ExecStart=%h/.lmstudio/bin/lms load <ID_MODELO_EN_LMSTUDIO> --context-length 8192 --identifier <MODELO_LOCAL> -y
ExecStop=-%h/.lmstudio/bin/lms server stop
ExecStop=-%h/.lmstudio/bin/lms daemon down
TimeoutStartSec=300
[Install]
WantedBy=default.target
```
Enlazar la unidad a `default.target`, `systemctl --user enable --now lmstudio` y `sudo loginctl enable-linger <NODO_GPU_USUARIO>`. El servidor escucha solo en la IP de Tailscale. Recarga: `systemctl --user restart lmstudio`.

## Paso 6 · Correo y cuadernos (opcional)
- Correo: `mbsync` por IMAP + `notmuch new` en un timer de usuario cada 15 min (`correo-sync.timer`). Las credenciales las gestiona el usuario.
- Cuadernos: carpetas en `<CARPETA_COMPARTIDA>/cuadernos/<nombre>/` con las fuentes.

## Verificación
`tailscale status` muestra ambos nodos activos; `ssh gpu nvidia-smi`; `curl --cacert ~/.config/red-claude/ia-ca.pem -H "Authorization: Bearer $(cat ~/.config/red-claude/ia.token)" https://<IP_TS_GPU>:1234/v1/models` desde el servidor (tras la guía 18, paso 2); `systemctl --user is-active lmstudio`.
