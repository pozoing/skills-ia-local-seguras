# 01 · Base: SSH, Tailscale, firewall, fail2ban

Variables: `<USUARIO>`, `<PUERTO_SSH>`, `<IP_TS_SERVIDOR>`.

## Paso 1 · SSH endurecido
Antes: el usuario debe tener su clave pública instalada (`ssh-copy-id`) y probar que entra con clave.

`/etc/ssh/sshd_config.d/00-endurecer.conf`:
```
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
X11Forwarding no
AllowUsers <USUARIO>
MaxAuthTries 3
LoginGraceTime 20
```
En `/etc/ssh/sshd_config`: `Port <PUERTO_SSH>`. Valida con `sudo sshd -t` y reinicia con `sudo systemctl restart ssh`. **Mantén una segunda sesión abierta** hasta comprobar que se puede entrar por el puerto nuevo.

## Paso 2 · Tailscale
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale ip -4          # anota <IP_TS_SERVIDOR>
```
El usuario inicia sesión en el navegador. Repite en cada equipo de la red.

## Paso 3 · Firewall
Permitir SSH solo desde Tailscale. Los servicios web se publican por el túnel de Cloudflare (guía 05), así que **no se abren 80/443**:
```bash
sudo ufw allow in on tailscale0 to any port <PUERTO_SSH> proto tcp
sudo ufw enable
```
Verifica con `sudo ufw status verbose`.

## Paso 4 · fail2ban
```bash
sudo apt install -y fail2ban
```
`/etc/fail2ban/jail.local` con `[sshd]` apuntando a `port = <PUERTO_SSH>`, `maxretry = 3`. `sudo systemctl enable --now fail2ban`.

## Nota · Sin DDNS ni IP fija
No hace falta un cliente DDNS (No-IP u otro): el túnel de Cloudflare sale desde el servidor y funciona con IP dinámica. Si un dominio dinámico queda sin uso, desactiva su cliente (`sudo systemctl disable --now noip2`) y retira su VirtualHost y certificado.

## Verificación
- `ss -tlnp | grep <PUERTO_SSH>` escucha.
- Desde otro equipo de la tailnet: `ssh -p <PUERTO_SSH> <USUARIO>@<IP_TS_SERVIDOR>`.
- `sudo sshd -T | grep -E 'passwordauth|permitroot'` muestra `no`.
- `systemctl is-active fail2ban tailscaled`.
