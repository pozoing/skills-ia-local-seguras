# 03 · Docker y MariaDB

Variables: `<USUARIO>`, `<ZONA_HORARIA>`.

## Paso 1 · Docker y Compose v2
Instalar desde el repositorio oficial de Docker (`docker-ce`, `docker-compose-plugin`). Añadir al usuario al grupo `docker`: `sudo usermod -aG docker <USUARIO>` y reabrir sesión.

Red compartida para publicar apps (la usan Caddy y las apps):
```bash
docker network create web
```

## Paso 2 · MariaDB en el host
```bash
sudo apt install -y mariadb-server
sudo mysql_secure_installation      # lo responde el usuario
```
Los contenedores se conectan por **socket** (no por red): montar `/run/mysqld:/run/mysqld` en el compose.

## Paso 3 · Script para crear base y usuario por app
`~/apps/nueva-bd.sh <app>` (se ejecuta con `sudo`). Lógica:
1. Valida que `<app>` cumpla `^[a-z][a-z0-9_]{1,30}$`.
2. Aborta si ya existe el archivo o el usuario (no sobrescribe).
3. Genera la contraseña con `openssl rand` (no se muestra).
4. `CREATE DATABASE` con `utf8mb4_unicode_ci`, `CREATE USER '<app>'@'localhost'`, `GRANT ALL ... ON <app>.*`.
5. Escribe `~/apps/bd/<app>.env` (`umask 077`) con `DB_SOCKET=/run/mysqld/mysqld.sock`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.

La app copia ese `.env` a su carpeta. Las bases entran solas en el respaldo nocturno (guía 11).

## Verificación
`docker run --rm hello-world`, `docker network ls | grep web`, `sudo mysql -e 'SHOW DATABASES'`.
