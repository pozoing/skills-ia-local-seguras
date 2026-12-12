# 02 · Discos, cifrado LUKS y montajes

Variables: `<DISCO_DATOS>`, `<DISCO_NUBE>`, `<DISCO_REPO>`, `<DISCO_GIT>`, `<IP_TS_GPU>`.

**Peligro:** formatear o cifrar destruye los datos. Muestra `lsblk -f`, pide al usuario que confirme el dispositivo exacto y que tiene respaldo. Los comandos con `sudo` los ejecuta él.

## Estructura usada
| Punto de montaje | Contenido | Cifrado |
|---|---|---|
| `/mnt/data` | datos de Nextcloud y respaldos | no |
| `/mnt/nube` | archivos de Nextcloud | no |
| `/mnt/repositorio` | grabaciones de cámaras y archivo | LUKS |
| `/mnt/git` | repositorios de Forgejo | LUKS |

## Paso 1 · Particiones ext4
```bash
lsblk -f
sudo mkfs.ext4 -L datos <DISCO_DATOS>        # solo si está vacío o confirmado
```

## Paso 2 · Volumen LUKS
```bash
sudo cryptsetup luksFormat <DISCO_GIT>
sudo cryptsetup open <DISCO_GIT> git
sudo mkfs.ext4 /dev/mapper/git
```
La frase la teclea el usuario. Respalda la cabecera y las llaves en un archivo cifrado fuera del equipo (`gpg -c llaves-respaldo.tar`).

## Paso 3 · `/etc/fstab`
Usa UUID (`blkid`) para discos normales y `/dev/mapper/<nombre>` para LUKS. Añade `nofail` y `x-systemd.device-timeout=10` para que el arranque no se cuelgue si un disco falta:
```
UUID=<UUID_DATOS>  /mnt/data  ext4  defaults  0  2
UUID=<UUID_NUBE>   /mnt/nube  ext4  defaults,nofail,x-systemd.device-timeout=10  0  2
/dev/mapper/repositorio  /mnt/repositorio  ext4  defaults,nofail,x-systemd.device-timeout=10  0  2
/dev/mapper/git          /mnt/git          ext4  defaults,nofail  0  2
```
Los volúmenes LUKS necesitan `/etc/crypttab` o abrirse a mano tras cada arranque; decide con el usuario (más seguro: manual, con un script `reabrir-<nombre>.sh`).

## Paso 4 · Carpeta compartida entre equipos (SMB/CIFS)
En el equipo que comparte (p. ej. el de GPU): Samba con un recurso de trabajo y otro de usuario. En el servidor, archivo de credenciales `/root/.smb-equipo` (`chmod 600`, `username=` y `password=` los escribe el usuario) y:
```
//<IP_TS_GPU>/recurso  /mnt/equipo  cifs  credentials=/root/.smb-equipo,uid=1000,gid=1000,file_mode=0664,dir_mode=0775,iocharset=utf8,vers=3.0,_netdev,nofail,x-systemd.automount,x-systemd.idle-timeout=300,x-systemd.mount-timeout=20  0  0
```
Aviso: si el equipo que comparte se apaga, la carpeta desaparece.

## Verificación
`findmnt /mnt/data /mnt/git`, `lsblk -f`, reinicio de prueba con `sudo mount -a` sin errores.
