# 11 · Respaldos y acceso remoto

Variables: `<DISCO_DATOS>` (destino en `/mnt/data`), `<USUARIO>`.

## Respaldo nocturno (timer de systemd, root)
Reglas del diseño original:
- Un servicio `respaldo-nocturno.service` y un timer `respaldo-nocturno.timer` (`OnCalendar=*-*-* 03:00:00`, `Persistent=true`).
- Respalda: bases MariaDB (`mysqldump`), Postgres de n8n (`pg_dump`), carpeta de datos de Nextcloud (según tamaño) y **todos los volúmenes Docker con la etiqueta `respaldo=si`** (`docker volume ls --filter label=respaldo=si`).
- Destino `/mnt/data/respaldos/<fecha>/`, con rotación (borrar lo más antiguo que N días).
- Retira cron viejos que generaban respaldos vacíos (`crontab -l | grep -v <script_viejo> | crontab -`).
- Ejecuta una primera vez de prueba y revisa que los archivos no estén vacíos.

Esqueleto del script `/usr/local/sbin/respaldo-nocturno.sh`:
```bash
#!/bin/bash
set -euo pipefail
DEST=/mnt/data/respaldos/$(date +%F); mkdir -p "$DEST"
mysqldump --all-databases --single-transaction | gzip > "$DEST/mariadb.sql.gz"
docker exec n8n-postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$DEST/n8n.sql.gz"
for v in $(docker volume ls -q --filter label=respaldo=si); do
  docker run --rm -v "$v":/v:ro -v "$DEST":/d alpine tar czf "/d/vol-$v.tgz" -C /v .
done
find /mnt/data/respaldos -mindepth 1 -maxdepth 1 -mtime +<DIAS_RETENCION> -exec rm -rf {} +
```
Ajusta credenciales de Postgres desde un archivo `600` (no hay variables en el chat). Pide confirmación antes de activar la rotación con borrado.

Instalación (el usuario ejecuta): `sudo systemctl enable --now respaldo-nocturno.timer`; comprobar con `systemctl list-timers respaldo-nocturno.timer`.

**Prueba de restauración:** una vez al año restaura una base y un volumen en un entorno de prueba. Un respaldo sin probar no cuenta.

Además: copia fuera del equipo (otro disco o nube) de las llaves LUKS, `N8N_ENCRYPTION_KEY` y los `.env`.

## RustDesk (escritorio remoto)
Instalar el `.deb` oficial; el servicio `rustdesk --service` corre como root. Define una contraseña permanente en la aplicación. Úsalo solo por Tailscale; no abras su puerto (21118) en el router.

## Verificación
Resultado del primer respaldo con tamaños distintos de cero; `systemctl list-timers` muestra el siguiente disparo; restauración de prueba exitosa.
