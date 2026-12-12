# 08 · Homelab: Mosquitto, Frigate, Home Assistant

Variables: `<IP_TS_SERVIDOR>`, `<CAMARAS>`, disco `/mnt/repositorio` (guía 02). Requiere guía 03.

## Paso 1 · Credenciales
Genera localmente contraseñas para MQTT y cámaras; van en `~/homelab/.env` (`chmod 600`) y en el archivo de contraseñas de Mosquitto (`mosquitto_passwd -c mosquitto/config/passwd <USUARIO_MQTT>`).

## Paso 2 · Compose (`~/homelab/docker-compose.yml`)
```yaml
services:
  mosquitto:
    container_name: mosquitto
    image: eclipse-mosquitto:2
    restart: unless-stopped
    ports: ["127.0.0.1:1883:1883"]
    volumes:
      - ./mosquitto/config:/mosquitto/config
      - ./mosquitto/data:/mosquitto/data
      - ./mosquitto/log:/mosquitto/log
    networks: [homelab]
  frigate:
    container_name: frigate
    restart: unless-stopped
    stop_grace_period: 30s
    image: ghcr.io/blakeblackshear/frigate:stable
    shm_size: "256mb"
    devices:
      - /dev/dri/renderD128:/dev/dri/renderD128     # aceleración de vídeo Intel (si existe)
    volumes:
      - ./frigate/config:/config
      - /mnt/repositorio/frigate:/media/frigate
      - type: tmpfs
        target: /tmp/cache
        tmpfs: { size: 1000000000 }
    ports:
      - "<IP_TS_SERVIDOR>:8971:8971"                # interfaz autenticada, solo por Tailscale
      - "127.0.0.1:8554:8554"                       # RTSP local
    environment:
      - FRIGATE_RTSP_PASSWORD=${FRIGATE_RTSP_PASSWORD}
      - FRIGATE_MQTT_PASSWORD=${FRIGATE_MQTT_PASSWORD}
    depends_on: [mosquitto]
    networks: [homelab]
  homeassistant:
    container_name: homeassistant
    image: ghcr.io/home-assistant/home-assistant:stable
    restart: unless-stopped
    privileged: true
    network_mode: host
    volumes:
      - ./homeassistant:/config
      - /etc/localtime:/etc/localtime:ro
    depends_on: [mosquitto]
networks:
  homelab: { driver: bridge }
```
`privileged` y `network_mode: host` en Home Assistant son necesarios para descubrir dispositivos; acepta ese riesgo solo si lo necesitas.

## Paso 3 · `frigate/config/config.yml`
Define `mqtt` (host `mosquitto`, usuario y `{FRIGATE_MQTT_PASSWORD}`), `cameras` con `<CAMARAS>` usando `{FRIGATE_RTSP_PASSWORD}`, `record` con retención en días y `detect` por cámara. Ajusta según el hardware.

## Verificación
`docker compose ps`; `https://<IP_TS_SERVIDOR>:8971` desde un equipo de la tailnet; `mosquitto_sub -h 127.0.0.1 -u <USUARIO_MQTT> -t 'frigate/#'` muestra eventos; los clips aparecen en `/mnt/repositorio/frigate`.
