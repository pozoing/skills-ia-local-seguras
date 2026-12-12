# 15 · Revisión de vulnerabilidades

Variables: `<IP_TS_SERVIDOR>`, `<IP_PUBLICA>`, `<DOMINIO>`.

Hazla al terminar el montaje y después de cada cambio importante, en **ambos equipos**. Solo audita equipos propios. Los comandos con `sudo` los ejecuta el usuario. Entrega un informe con hallazgos ordenados por gravedad y una acción por cada uno; no apliques correcciones sin confirmación.

## 1. Superficie expuesta
```bash
ss -tlnp                                  # quién escucha y en qué dirección
sudo ufw status verbose
docker ps --format '{{.Names}}\t{{.Ports}}'
```
Criterio: salvo el SSH elegido, todo debe escuchar en `127.0.0.1` o en la IP de Tailscale; con túnel de Cloudflare, Apache va en `127.0.0.1:80` y no hay 80/443 públicos. Marca todo `0.0.0.0`/`*` y justifica cada caso. Revisa también 139/445 (Samba) y el puerto de RustDesk (21118).

Desde **fuera** (otra red o un móvil sin Tailscale):
```bash
nmap -Pn -p- <IP_PUBLICA>
```
Esperado: ningún puerto abierto (con túnel de Cloudflare). Si no hay túnel, solo 80 y 443. Nada de SSH, SMB, Ollama, LM Studio, MQTT, Frigate o bases de datos.

## 2. Parches del sistema
```bash
sudo apt update && apt list --upgradable
sudo apt install -y unattended-upgrades && sudo dpkg-reconfigure -plow unattended-upgrades
needrestart -r l
```
Actualizaciones de seguridad automáticas activas; reiniciar si hay kernel nuevo.

## 3. Contenedores e imágenes
```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity HIGH,CRITICAL <imagen>
docker ps --format '{{.Image}}' | sort -u     # revisar imágenes con :latest
```
Revisar cada imagen, fijar versiones en lugar de `latest`, y reconstruir las propias (`docker compose build --pull`). Atención especial a:
- **Socket de Docker montado** (Caddy, runner de CI): equivale a control total del host. Mantén `:ro` donde se pueda y limita quién edita flujos.
- **Contenedores `privileged` o `network_mode: host`** (Home Assistant).
- Contenedores que corren como root sin necesidad.

## 4. Auditoría del host
```bash
sudo apt install -y lynis && sudo lynis audit system
sudo apt install -y debsums && sudo debsums -s
```
Lee la sección de sugerencias de `lynis` y atiende las de alta prioridad.

## 5. SSH y autenticación
```bash
sudo sshd -T | grep -Ei 'passwordauthentication|permitrootlogin|allowusers|port|maxauthtries'
sudo fail2ban-client status sshd
sudo journalctl -u ssh --since '7 days ago' | grep -Ei 'failed|invalid' | tail
```
Esperado: sin contraseñas, sin root, `AllowUsers` mínimo, fail2ban baneando. Revisa `~/.ssh/authorized_keys` y quita claves que no se reconozcan.

## 6. Web y certificados (solo si el servidor emite certificados propios)
```bash
curl -sI https://<DOMINIO> | grep -Ei 'strict-transport|x-frame|x-content|server'
sudo certbot certificates          # omitir si todo va por túnel de Cloudflare
sudo -u www-data php /var/www/nextcloud/occ status
sudo -u www-data php /var/www/nextcloud/occ app:list
```
Nextcloud y sus apps al día; en el panel de administración, "Resumen" sin avisos de seguridad; HSTS activo; versión de Apache/PHP sin exponer (`ServerTokens Prod`, `expose_php=Off`). Las apps tras Cloudflare: activar el cifrado completo y, si procede, Cloudflare Access para paneles internos (n8n, Forgejo).

## 7. Secretos
```bash
find ~ -maxdepth 4 -name '.env*' -exec stat -c '%a %U %n' {} \;
grep -rIlE '(password|passwd|token|secret)\s*[:=]\s*\S+' ~/apps ~/homelab ~/proyectos 2>/dev/null | head
git -C <repo> log -p -S'password' --all | head       # secretos en el historial de Git
```
Archivos `.env` en `600`; ningún secreto en compose, scripts ni repositorios; respaldo cifrado de llaves; rota todo lo que aparezca en texto plano o se haya pegado en un chat.

## 8. Bases de datos y MQTT
- MariaDB solo por socket o `127.0.0.1`; sin usuarios `@'%'` (`SELECT user,host FROM mysql.user;`).
- Postgres de n8n sin puertos publicados.
- Mosquitto con `allow_anonymous false` y contraseña.

## 9. IA y compartición
- Ollama y LM Studio escuchan solo en la IP de Tailscale (`ss -tlnp | grep -E '11434|1234'`).
- Samba con `bind interfaces only = yes`, SMB3, sin invitados (guía 14).
- ACL de Tailscale mínima; nodos con clave sin vencer solo si es necesario; revisar `tailscale status` y retirar dispositivos desconocidos.
- Credenciales SMB en archivo `600` de root.

## 10. Respaldos
Último respaldo reciente y con tamaño correcto, restauración probada, copia de llaves fuera del equipo.

## Informe de salida
Tabla: **Hallazgo · Equipo · Gravedad (alta/media/baja) · Evidencia (comando y resultado) · Acción propuesta**. Termina con las 3 acciones más urgentes y pregunta cuáles aplicar. No ejecutes cambios de firewall, SSH o Samba sin confirmación y sin una sesión de respaldo abierta.
