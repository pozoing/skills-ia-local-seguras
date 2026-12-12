# 06 · Forgejo (Git), runner de CI y plantilla de app

Variables: `<DOMINIO>`, `<SUBDOMINIO_GIT>`, `<IP_TS_SERVIDOR>`, `<IP_LAN>`, `<EMAIL_ADMIN>`. Requiere guías 02 (disco `git`), 03 y 05.

## Paso 1 · Base de datos
Crea base y usuario `forgejo` con `nueva-bd.sh forgejo` (guía 03). Pasa la clave al `.env` de Forgejo (`chmod 600`).

## Paso 2 · Compose de Forgejo
`~/apps/forgejo/docker-compose.yml`:
```yaml
services:
  forgejo:
    container_name: forgejo
    image: codeberg.org/forgejo/forgejo:15
    restart: unless-stopped
    environment:
      - USER_UID=1000
      - USER_GID=1000
      - FORGEJO__database__DB_TYPE=mysql
      - FORGEJO__database__HOST=/run/mysqld/mysqld.sock
      - FORGEJO__database__NAME=forgejo
      - FORGEJO__database__USER=forgejo
      - FORGEJO__database__PASSWD=${FORGEJO_DB_CLAVE}
      - FORGEJO__database__CHARSET=utf8mb4
      - FORGEJO__server__DOMAIN=<SUBDOMINIO_GIT>.<DOMINIO>
      - FORGEJO__server__ROOT_URL=https://<SUBDOMINIO_GIT>.<DOMINIO>/
      - FORGEJO__server__HTTP_PORT=3000
      - FORGEJO__server__SSH_DOMAIN=<IP_LAN>
      - FORGEJO__server__SSH_PORT=2223
      - FORGEJO__server__SSH_LISTEN_PORT=22
      - FORGEJO__security__INSTALL_LOCK=true
      - FORGEJO__service__DISABLE_REGISTRATION=true
      - FORGEJO__service__REQUIRE_SIGNIN_VIEW=true
      - FORGEJO__repository__DEFAULT_PRIVATE=private
    volumes:
      - /mnt/git/forgejo:/data
      - /run/mysqld:/run/mysqld
      - /etc/localtime:/etc/localtime:ro
    ports:
      - "127.0.0.1:3000:3000"
      - "<IP_TS_SERVIDOR>:2223:22"
```
`docker compose --env-file .env up -d`. Crear el admin: `docker exec -u git forgejo forgejo admin user create --admin --username <ADMIN> --email <EMAIL_ADMIN> --random-password` (la clave la define o cambia el usuario; no se muestra en el chat). Publicar con la regla del túnel (guía 05).

Registro público desactivado, vista solo con sesión y repositorios privados por defecto.

## Paso 3 · Runner de CI
Token de registro: lo genera el usuario en Forgejo (Administración → Acciones → Runners). Compose `~/apps/runner/`:
```yaml
services:
  runner:
    image: data.forgejo.org/forgejo/runner:13.2.1
    container_name: forgejo-runner
    restart: unless-stopped
    user: "1000:<GID_DOCKER>"
    working_dir: /data
    command: forgejo-runner daemon --config /data/config.yml
    volumes:
      - ./data:/data
      - ./config.yml:/data/config.yml:ro
      - /var/run/docker.sock:/var/run/docker.sock
    networks: [forgejo_default]
networks:
  forgejo_default: { external: true }
```
El runner usa el socket de Docker: quien pueda ejecutar flujos tiene control sobre el host. Limita quién puede crear repos y flujos.

## Paso 4 · Plantilla de app
`~/apps/plantilla/` con `Dockerfile`, `public/index.html` y este compose (nombre de app = nombre del repositorio, lo inyecta el flujo):
```yaml
services:
  app:
    build: .
    container_name: ${APP:?falta APP}
    restart: unless-stopped
    env_file:
      - path: .env
        required: false
    networks: [web]
    labels:
      caddy: http://${APP}.<DOMINIO>
      caddy.reverse_proxy: "{{upstreams 80}}"   # 3000 Node, 8000 Django
    volumes:
      - datos:/datos
      # - /run/mysqld:/run/mysqld   # MariaDB por socket
networks:
  web: { external: true }
volumes:
  datos:
    labels: { respaldo: "si" }
```
Flujo `.forgejo/workflows/publicar.yml`: al hacer push a `main`, exporta `APP=<nombre del repo>` y ejecuta `docker compose up -d --build` en la carpeta de la app.

## Verificación
`https://<SUBDOMINIO_GIT>.<DOMINIO>` pide sesión; `ssh -p 2223 git@<IP_TS_SERVIDOR>` autentica con clave; un repo de prueba con la plantilla publica `https://<app>.<DOMINIO>`.
