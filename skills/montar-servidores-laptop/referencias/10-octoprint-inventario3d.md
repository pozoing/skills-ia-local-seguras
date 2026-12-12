# 10 · OctoPrint e inventario de modelos 3D

Variables: `<USUARIO>`, `<PUERTO_OCTOPRINT>`, `<PUERTO_INVENTARIO>`.

## Paso 1 · OctoPrint
```bash
sudo apt install -y python3-venv python3-dev build-essential
python3 -m venv ~/OctoPrint/venv && ~/OctoPrint/venv/bin/pip install octoprint
sudo usermod -aG dialout <USUARIO>        # acceso al puerto serie de la impresora
```
`/etc/systemd/system/octoprint.service`:
```ini
[Unit]
Description=OctoPrint (impresora 3D)
After=network.target
[Service]
Type=simple
User=<USUARIO>
Group=dialout
WorkingDirectory=/home/<USUARIO>
ExecStart=/home/<USUARIO>/OctoPrint/venv/bin/octoprint serve --host 127.0.0.1 --port <PUERTO_OCTOPRINT> --basedir /home/<USUARIO>/.octoprint
Restart=on-failure
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
```
Escucha solo en `127.0.0.1`; para acceder, túnel SSH o publicación con autenticación (guía 05). Asistente de primera ejecución en el navegador: lo completa el usuario.

## Paso 2 · Inventario 3D (app propia en Python)
Carpeta `~/proyectos/inventario3d/`: `servidor.py` (HTTP), `cotizar.py`, `plantilla.html`, `solicitar.html`, `datos/`, archivos JSON de usuarios, pedidos y solicitudes, y `escanear-discos.sh` para indexar los modelos. Ejemplo de configuración de pago: `pago.ejemplo.json` (el real, `pago.json`, no se comparte).

`/etc/systemd/system/inventario3d.service`:
```ini
[Unit]
Description=Inventario de modelos 3D con impresión en OctoPrint
After=network-online.target octoprint.service
Wants=network-online.target
[Service]
User=<USUARIO>
Group=<USUARIO>
WorkingDirectory=/home/<USUARIO>/proyectos/inventario3d
Environment=PORT=<PUERTO_INVENTARIO>
ExecStart=/usr/bin/python3 /home/<USUARIO>/proyectos/inventario3d/servidor.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
```
Usuarios con `usuarios.sh` (la contraseña la teclea el usuario). Publicar por Caddy si se necesita acceso externo.

## Verificación
`systemctl status octoprint inventario3d`; `curl -I http://127.0.0.1:<PUERTO_OCTOPRINT>`; `curl -I http://127.0.0.1:<PUERTO_INVENTARIO>`; la impresora conecta desde OctoPrint.
