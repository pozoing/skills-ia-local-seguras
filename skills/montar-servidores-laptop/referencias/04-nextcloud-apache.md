# 04 · Nextcloud sobre Apache, publicado por túnel de Cloudflare

Variables: `<DOMINIO>`, `<SUBDOMINIO_NUBE>` (p. ej. `nube`), `<DISCO_NUBE>`, `<DISCO_DATOS>`. Requiere MariaDB (guía 03) y el túnel de la guía 05.

**Diseño:** Apache escucha solo en `127.0.0.1:80` (HTTP). El túnel de Cloudflare entrega ahí el tráfico de `https://<SUBDOMINIO_NUBE>.<DOMINIO>` y Cloudflare pone el HTTPS. **No se abren 80/443 en el router, no hay DDNS ni certificados propios (Let's Encrypt/certbot).**

## Paso 1 · Paquetes
`apache2`, `php` con módulos (`gd`, `mysql`, `curl`, `mbstring`, `xml`, `zip`, `intl`, `bcmath`, `gmp`, `imagick`). Habilitar `rewrite`, `headers`, `env`, `dir`, `mime`. No instales `certbot` ni habilites `ssl`.

## Paso 2 · Base de datos
```sql
CREATE DATABASE nextcloud CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER 'nextcloud'@'localhost' IDENTIFIED BY '<CLAVE_GENERADA>';
GRANT ALL ON nextcloud.* TO 'nextcloud'@'localhost';
```
La clave se genera localmente y no se muestra.

## Paso 3 · Código y datos
Descargar y verificar el release oficial en `/var/www/nextcloud`, dueño `www-data`. Carpeta de datos fuera del directorio web, en el disco `/mnt/nube` (`www-data`, `chmod 750`). **Si ese disco no está montado, Nextcloud responde 503**: monta primero, arranca después.

## Paso 4 · Apache solo en localhost
`/etc/apache2/ports.conf`:
```apache
Listen 127.0.0.1:80
```
(sin `Listen 443`). `/etc/apache2/sites-available/nextcloud.conf`:
```apache
<VirtualHost 127.0.0.1:80>
    ServerName <SUBDOMINIO_NUBE>.<DOMINIO>
    DocumentRoot /var/www/nextcloud
    <Directory /var/www/nextcloud/>
        Require all granted
        AllowOverride All
        Options FollowSymLinks MultiViews
    </Directory>
</VirtualHost>
```
`sudo a2dissite 000-default; sudo a2ensite nextcloud; sudo apache2ctl configtest && sudo systemctl restart apache2`.

## Paso 5 · Regla del túnel
En `/etc/cloudflared/config.yml` (guía 05), **antes** del comodín:
```yaml
  - hostname: <SUBDOMINIO_NUBE>.<DOMINIO>
    service: http://localhost:80
```
Y `cloudflared tunnel route dns <NOMBRE_TUNEL> <SUBDOMINIO_NUBE>.<DOMINIO>`.

## Paso 6 · Instalación y ajustes
Instalar con `sudo -u www-data php occ maintenance:install` (el usuario introduce la clave del admin). Luego, para que Nextcloud funcione detrás del túnel:
```bash
sudo -u www-data php occ config:system:set trusted_domains 1 --value=<SUBDOMINIO_NUBE>.<DOMINIO>
sudo -u www-data php occ config:system:set overwrite.cli.url --value=https://<SUBDOMINIO_NUBE>.<DOMINIO>
sudo -u www-data php occ config:system:set overwriteprotocol --value=https
sudo -u www-data php occ config:system:set trusted_proxies 0 --value=127.0.0.1
```
Más caché de memoria y cron del sistema para `cron.php` cada 5 min con `www-data`.

## Mantenimiento
- Cambiar la carpeta de datos de disco: parar Apache, `rsync -a`, actualizar `datadirectory` en `config.php`, `occ files:scan --all`.
- Si falla un acceso: revisar `trusted_domains`, `overwrite.cli.url`, que `/mnt/nube` esté montado y el estado del túnel (`systemctl status cloudflared`).
- Cloudflare puede devolver 403 a `/status.php` desde fuera según tus reglas; para ver la salud real usa el chequeo local.

## Verificación
- Local: `curl -s http://127.0.0.1/status.php -H 'Host: <SUBDOMINIO_NUBE>.<DOMINIO>'` devuelve JSON con `"installed":true`.
- `sudo -u www-data php occ status`.
- `ss -tlnp | grep -E ':(80|443) '` muestra solo `127.0.0.1:80`.
- Desde fuera, `https://<SUBDOMINIO_NUBE>.<DOMINIO>` abre el login.
