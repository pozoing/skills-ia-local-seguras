# 14 · Discos compartidos entre equipos con Tailscale

Variables: `<IP_TS_GPU>`, `<IP_TS_SERVIDOR>`, `<IP_LAN_GPU>`, `<RED_LAN>` (p. ej. `192.0.2.0/24`), `<RECURSO>` (nombre del recurso), `<CARPETA_COMPARTIDA>`, `<USUARIO_SMB>`.

Esta guía amplía el paso 4 de la guía 02. Se comparten carpetas con **Samba** (SMB) y se accede solo por la red Tailscale o la LAN.

## Paso 1 · Servidor Samba en el equipo que comparte
```bash
sudo apt install -y samba
sudo smbpasswd -a <USUARIO_SMB>      # la clave la teclea el usuario
```
`/etc/samba/smb.conf` (global endurecido):
```ini
[global]
   server role = standalone server
   netbios name = <NOMBRE_NETBIOS>
   interfaces = lo tailscale0 <INTERFAZ_LAN>
   bind interfaces only = yes
   hosts allow = 127. 100.64.0.0/10 <RED_LAN> fd7a:115c:a1e0::/48
   hosts deny = 0.0.0.0/0 ::/0
   server min protocol = SMB3
   restrict anonymous = 2
   map to guest = never
   usershare allow guests = no
   smb encrypt = required

[<RECURSO>]
   path = <CARPETA_COMPARTIDA>
   browseable = yes
   read only = no
   valid users = <USUARIO_SMB>
   create mask = 0664
   directory mask = 0775
```
Aplica `bind interfaces only = yes` y `SMB3` si ningún cliente antiguo lo impide (en la instalación original no estaban y SMB2_10 quedaba permitido; es una mejora recomendada). Valida con `testparm` y `sudo systemctl restart smbd`.

## Paso 2 · Firewall: solo Tailscale
```bash
sudo ufw allow in on tailscale0 to any port 445 proto tcp
sudo ufw allow from <RED_LAN> to any port 445 proto tcp   # solo si se usa por LAN
sudo ufw deny 445/tcp
```
El orden importa: las reglas `allow` específicas primero. No abras 139/445 en el router.

## Paso 3 · Montaje en el equipo cliente
Archivo de credenciales (el usuario lo escribe):
```bash
sudo install -m 600 /dev/null /root/.smb-<NODO>
sudo nano /root/.smb-<NODO>      # username=…  password=…
```
`/etc/fstab`:
```
//<IP_TS_GPU>/<RECURSO>  /mnt/<NODO>  cifs  credentials=/root/.smb-<NODO>,uid=1000,gid=1000,file_mode=0664,dir_mode=0775,iocharset=utf8,vers=3.0,seal,_netdev,nofail,x-systemd.automount,x-systemd.idle-timeout=300,x-systemd.mount-timeout=20  0  0
```
`automount` evita bloqueos al arrancar si el otro equipo está apagado; `seal` cifra el tráfico SMB3. `sudo systemctl daemon-reload && sudo mount -a`.

## Paso 4 · Tailscale: lo que conviene configurar
- **Nombres MagicDNS:** usa el nombre del nodo en lugar de la IP donde sea posible (`<NODO>.<TAILNET>.ts.net`).
- **ACL (panel de Tailscale):** restringe quién habla con quién. Ejemplo: solo el servidor puede abrir `445`, `1234` y `22` hacia el nodo GPU.
```json
{"acls": [
  {"action": "accept", "src": ["tag:servidor"], "dst": ["tag:gpu:22,445,1234"]},
  {"action": "accept", "src": ["tag:gpu"],      "dst": ["tag:servidor:22,2223"]}
]}
```
- **Etiquetas** (`tag:servidor`, `tag:gpu`) para dispositivos del propio usuario y desactivar el vencimiento de claves de esos nodos.
- **Conexión directa:** `tailscale status` debe indicar `direct`; si dice `relay` revisa NAT/UDP 41641.
- **Tailscale SSH** (opcional): `tailscale up --ssh` y regla `ssh` en la ACL, para no depender de claves en `authorized_keys`.
- **No uses subnet routers ni exit nodes** salvo necesidad; amplían la superficie.

## Paso 5 · Otras carpetas compartidas del servidor
Para compartir discos del servidor hacia el nodo (p. ej. repositorio de solo lectura), repite el paso 1 con `read only = yes` y `valid users`. No compartas `/mnt/git` ni las llaves.

## Riesgos conocidos
- Si el nodo que comparte se apaga, la ruta desaparece: scripts y MCP deben tener timeout.
- Un recurso SMB con escritura es una vía de modificación: el Claude remoto y las herramientas deben respetar las reglas de confirmación.
- Escribir credenciales SMB en `fstab` está mal; van en un archivo `600` propiedad de root.

## Verificación
`smbclient -L //<IP_TS_GPU> -U <USUARIO_SMB>` lista el recurso; `findmnt /mnt/<NODO>`; `touch /mnt/<NODO>/prueba && rm /mnt/<NODO>/prueba`; desde un equipo fuera de la tailnet/LAN el puerto 445 no responde (`nmap -p 445 <IP_PUBLICA>`).
