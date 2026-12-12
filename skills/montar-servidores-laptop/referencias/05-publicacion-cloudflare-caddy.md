# 05 · Publicación: túnel Cloudflare + Caddy

Variables: `<DOMINIO>`, `<NOMBRE_TUNEL>`, `<SUBDOMINIO_NUBE>`. Requiere que el dominio esté en Cloudflare y la red Docker `web` (guía 03).

Idea: un túnel recibe `*.<DOMINIO>` y lo entrega a Caddy (`127.0.0.1:8088`). Caddy lee **etiquetas de Docker** y enruta a cada app. Publicar una app nueva no exige tocar el túnel.

## Paso 1 · Túnel del sistema
```bash
sudo apt install cloudflared        # o el .deb oficial
cloudflared tunnel login            # el usuario autoriza en el navegador
cloudflared tunnel create <NOMBRE_TUNEL>
```
`/etc/cloudflared/config.yml` (las reglas específicas van **antes** del comodín y del 404 final):
```yaml
tunnel: <ID_TUNEL>
credentials-file: /etc/cloudflared/<ID_TUNEL>.json
ingress:
  - hostname: git.<DOMINIO>
    service: http://127.0.0.1:3000
  - hostname: <SUBDOMINIO_NUBE>.<DOMINIO>     # Nextcloud (guía 04), Apache en localhost:80
    service: http://localhost:80
  - hostname: "*.<DOMINIO>"
    service: http://127.0.0.1:8088
  - service: http_status:404
```
Validar: `cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate`. Servicio: `sudo cloudflared service install` o unit propia con `ExecStart=/usr/bin/cloudflared --no-autoupdate --config /etc/cloudflared/config.yml tunnel run`, `Type=notify`, `Restart=on-failure`.

## Paso 2 · DNS
```bash
cloudflared tunnel route dns <NOMBRE_TUNEL> '*.<DOMINIO>'
cloudflared tunnel route dns <NOMBRE_TUNEL> git.<DOMINIO>
```
Si dice que el registro ya existe, está bien.

## Paso 3 · Caddy con etiquetas
`~/apps/caddy/docker-compose.yml`:
```yaml
services:
  caddy:
    image: lucaslorentz/caddy-docker-proxy:2.13-alpine
    container_name: caddy
    restart: unless-stopped
    ports: ["127.0.0.1:8088:80"]
    environment:
      CADDY_INGRESS_NETWORKS: web
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - caddy_data:/data
    networks: [web]
    labels:
      caddy.auto_https: "off"
      caddy.servers.trusted_proxies: "static private_ranges"
      caddy.servers.client_ip_headers: "Cf-Connecting-Ip X-Forwarded-For"
      caddy_1: "http://"
      caddy_1.respond: "\"No hay ninguna app en esta dirección\" 404"
networks:
  web: { name: web, external: true }
volumes:
  caddy_data:
```
HTTPS lo pone Cloudflare; Caddy habla HTTP (`auto_https: off`).

## Paso 4 · Publicar una app con etiquetas
En el compose de la app, en la red `web`:
```yaml
labels:
  caddy: http://<app>.<DOMINIO>
  caddy.reverse_proxy: "{{upstreams <PUERTO_INTERNO>}}"
```
Variantes usadas:
- **Alias** de varias direcciones: `caddy: http://a.<DOMINIO> http://b.<DOMINIO>`.
- **Redirección** `dominio.cl` → `www.dominio.cl`: `caddy_1: http://<DOMINIO>` + `caddy_1.redir: "https://www.<DOMINIO>{uri} permanent"`.
- **Streaming**: `caddy.reverse_proxy.flush_interval: "-1"`.
- **Subidas grandes**: `caddy.request_body.max_size: 45MB`.
- **Proxy a otra máquina** (p. ej. app en el equipo GPU): un contenedor mínimo en la red `web` con `caddy.reverse_proxy: <IP_TS_GPU>:<PUERTO>` y `health_uri`/`health_interval`.

## Paso 5 · Túnel por contenedor (apps con túnel propio)
Algunas apps llevan su propio `cloudflared` en el compose con `TUNNEL_TOKEN` en `.env` (`network_mode: "service:app"`). El token lo crea el usuario en el panel de Cloudflare Zero Trust y lo guarda en `.env` (`chmod 600`).

## Verificación
`systemctl is-active cloudflared`, `docker ps | grep caddy`; despliega un `nginx:alpine` de prueba con etiqueta `prueba.<DOMINIO>`, abre la URL y bórralo.
