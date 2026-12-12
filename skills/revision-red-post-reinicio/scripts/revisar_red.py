#!/usr/bin/env python3
# Creado por Jorge Pozo Escobar, CuantIA Ingeniería SpA + Claude (Anthropic). Ver AUTORIA.md.
# SPDX-License-Identifier: Apache-2.0
"""Revisión de solo lectura de servidores, nodo remoto, IAs, discos, comunicaciones y
vulnerabilidades. Pensada para ejecutarse después de un reinicio.

No modifica nada. Lo que requiere sudo se lista como pendiente para que lo ejecute el usuario.
Configuración: ~/.config/revision-red/red.env (CLAVE=valor, listas separadas por comas).
Uso: python3 -I revisar_red.py [--config RUTA] [--gen] [--json SALIDA] [--solo seccion,seccion]
"""
import urllib.parse, argparse, datetime, glob, json, os, re, shlex, shutil, socket, ssl, subprocess, sys, time, urllib.request

RES = []          # (sección, nivel, mensaje, acción)
SUDO_PENDIENTE = []
NODO_D = {}      # datos del nodo remoto, los llena s_nodo y los usa s_modelos
NIVELES = {"OK": 0, "INFO": 0, "AVISO": 1, "FALLO": 2}


def add(sec, nivel, msg, accion=""):
    RES.append((sec, nivel, msg, accion))


def sh(cmd, t=20):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "", "tiempo agotado"


def ssh(cfg, cmd, t=25):
    return sh(f"ssh -o BatchMode=yes -o ConnectTimeout=8 {cfg['NODO_SSH']} {shlex.quote(cmd)}", t)


def ssh_verbo(cfg, verbo, t=40):
    """Orden al nodo con la llave de automatización restringida (el nodo solo acepta verbos fijos)."""
    llave = os.path.expanduser(cfg.get("LLAVE_AUTOMATIZACION", "~/.ssh/id_ed25519_red"))
    if not os.path.isfile(llave):      # falla cerrado: sin la llave restringida no se entra al nodo
        return 1, "", f"falta la llave de automatización {llave} (no se usa el SSH libre)"
    return sh(f"ssh -o BatchMode=yes -o ConnectTimeout=8 -o IdentitiesOnly=yes -i {shlex.quote(llave)} "
              f"{cfg['NODO_SSH']} {shlex.quote(verbo)}", t)


def lista(cfg, k):
    return [x.strip() for x in cfg.get(k, "").split(",") if x.strip()]


HOSTS_IA = set()            # hosts de los motores de IA: los únicos que reciben el token
CA_IA = os.path.expanduser("~/.config/red-claude/ia-ca.pem")


def cargar(ruta):
    cfg = {}
    for l in open(os.path.expanduser(ruta)):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"')
    for k in ("URL_OLLAMA", "URL_LMSTUDIO"):
        if cfg.get(k):
            HOSTS_IA.add(urllib.parse.urlsplit(cfg[k]).hostname)
    return cfg


def _token():
    try:
        return open(os.path.expanduser("~/.config/red-claude/ia.token")).read().strip()
    except OSError:
        return ""


def http(url, t=6, datos=None, auth=True):
    """auth=False hace la llamada SIN credencial (para comprobar que el acceso está protegido)."""
    es_ia = urllib.parse.urlsplit(url).hostname in HOSTS_IA
    # Siempre se verifica el certificado: los motores de IA contra su CA fijada; el resto, contra la CA del sistema.
    ctx = ssl.create_default_context(cafile=CA_IA) if es_ia and os.path.isfile(CA_IA) else ssl.create_default_context()
    cab = {"Content-Type": "application/json"}
    if auth and es_ia and url.startswith("https://") and _token():   # el token solo viaja a los nodos de IA
        cab["Authorization"] = "Bearer " + _token()
    req = urllib.request.Request(url, data=json.dumps(datos).encode() if datos else None, headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=t, context=ctx) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return None, str(e)


# ------------------------------------------------------------------ secciones

def s_reinicio(cfg):
    _, up, _ = sh("uptime -p; uptime -s")
    add("reinicio", "INFO", "Servidor: " + up.replace("\n", " | desde "))
    _, estado, _ = sh("systemctl is-system-running")
    add("reinicio", "OK" if estado == "running" else "AVISO", f"Estado del sistema: {estado}",
        "" if estado == "running" else "Revisar `systemctl --failed`")
    _, f, _ = sh("systemctl --failed --no-legend --plain | awk '{print $1}'")
    _, fu, _ = sh("systemctl --user --failed --no-legend --plain | awk '{print $1}'")
    for u in [x for x in (f + "\n" + fu).splitlines() if x]:
        add("reinicio", "FALLO", f"Unidad fallida: {u}", f"journalctl -u {u} -b --no-pager | tail -30")
    if not f and not fu:
        add("reinicio", "OK", "Ninguna unidad fallida (sistema y usuario)")
    if os.path.exists("/var/run/reboot-required"):
        add("reinicio", "AVISO", "El sistema pide reiniciar (actualización de kernel o librerías pendiente)",
            "Programar un reinicio en horario tranquilo")
    rc, out, _ = sh("journalctl -p err -b --no-pager -q -o cat 2>/dev/null | sed -E 's/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -5")
    if out:
        add("reinicio", "AVISO", "Errores del registro desde el arranque (los 5 más repetidos):\n    " + out.replace("\n", "\n    "),
            "Ver detalle con `journalctl -p err -b`")


def s_servicios(cfg):
    for s in lista(cfg, "SERVICIOS_OPCIONALES"):
        rc, o, _ = sh(f"systemctl is-active {s}")
        add("servicios", "INFO", f"{s} (opcional): {o}" + ("" if o == "active" else " — retirado o detenido a propósito"))
    for s in lista(cfg, "SERVICIOS"):
        rc, o, _ = sh(f"systemctl is-active {s}")
        add("servicios", "OK" if o == "active" else "FALLO", f"{s}: {o}",
            "" if o == "active" else f"sudo systemctl status {s}; sudo systemctl restart {s}")
    rc, o, _ = sh("docker ps -aq | xargs -r docker inspect -f '{{.Name}}|{{.State.Status}}|{{.HostConfig.RestartPolicy.Name}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}'")
    if rc != 0:
        add("contenedores", "FALLO", "No se pudo consultar Docker", "Revisar `systemctl status docker` y pertenencia al grupo docker")
        return
    malos, total = [], 0
    for l in o.splitlines():
        n, est, pol, salud = (l.split("|") + ["", "", "", ""])[:4]
        n = n.lstrip("/"); total += 1
        if pol in ("always", "on-failure") and est != "running":
            malos.append((n, est, "debería estar corriendo (restart=" + pol + ")"))
        elif pol == "unless-stopped" and est != "running":
            add("contenedores", "AVISO", f"{n}: {est} (restart=unless-stopped; puede haberse detenido a mano)",
                f"Si debe estar activo: docker start {n}; si sobra: docker rm {n}")
        elif salud == "unhealthy":
            malos.append((n, est, "unhealthy"))
        elif est == "restarting":
            malos.append((n, est, "reiniciándose en bucle"))
    for n, est, m in malos:
        add("contenedores", "FALLO", f"{n}: {est}, {m}", f"docker logs --tail 50 {n}; docker compose -f <ruta> up -d")
    if not malos:
        add("contenedores", "OK", f"{total} contenedores, todos los esperados corriendo")


def s_puertos(cfg):
    _, o, _ = sh("ss -tlnH")
    permitidos = set(lista(cfg, "PUERTOS_PUBLICOS"))
    ip_ts = cfg.get("IP_TS_SERVIDOR", "")
    expuestos = []
    for l in o.splitlines():
        loc = l.split()[3]
        host, _, puerto = loc.rpartition(":")
        host = host.strip("[]")
        if host.startswith("127.") or host in ("::1",) or host.startswith("127.0.0.53") or "%lo" in host:
            continue
        if host.startswith(ip_ts) or host.startswith("fd7a") or "tailscale0" in host:
            continue
        if puerto not in permitidos:
            expuestos.append(loc)
    if expuestos:
        add("puertos", "AVISO", "Puertos accesibles desde la LAN/internet que no están en la lista permitida: " + ", ".join(sorted(set(expuestos))),
            "Acotar el servicio a 127.0.0.1 o a la IP de Tailscale, o añadirlo a PUERTOS_PUBLICOS si es intencional")
    else:
        add("puertos", "OK", "Solo escuchan hacia afuera los puertos permitidos (" + ", ".join(sorted(permitidos)) + ")")


def s_http(cfg):
    for par in lista(cfg, "URLS"):
        n, u = par.split("=", 1)
        t0 = time.time(); st, _ = http(u); ms = (time.time() - t0) * 1000
        if st is None:
            add("http", "FALLO", f"{n}: sin respuesta ({u})", "Ver el contenedor/servicio asociado")
        elif st >= 500:
            add("http", "FALLO", f"{n}: HTTP {st} ({u})", "Ver registros del servicio")
        else:
            add("http", "OK" if ms < 2000 else "AVISO", f"{n}: HTTP {st} en {ms:.0f} ms")


def s_discos(cfg):
    for m in lista(cfg, "LUKS"):
        ok = os.path.exists(f"/dev/mapper/{m}")
        add("discos", "OK" if ok else "FALLO", f"Volumen cifrado '{m}': {'abierto' if ok else 'CERRADO'}",
            "" if ok else f"Abrir con el script reabrir-* (pide la frase al usuario) y luego `sudo mount -a`")
    for m in lista(cfg, "MONTAJES"):
        rc, o, _ = sh(f"findmnt -n {m}")
        if rc != 0:
            add("discos", "FALLO", f"{m}: no montado", "sudo mount -a; revisar /etc/fstab y el disco")
            continue
        es_red = "cifs" in o or "autofs" in o
        if es_red:
            rc, _, e = sh(f"timeout 10 ls -A {m} | head -1", 15)
            add("discos", "OK" if rc == 0 else "FALLO", f"{m}: carpeta de red {'legible' if rc == 0 else 'no responde'}",
                "" if rc == 0 else "Revisar que el nodo esté encendido, Samba activo y Tailscale conectado")
            continue
        u = shutil.disk_usage(m); p = u.used * 100 // u.total
        niv = "FALLO" if p >= 90 else "AVISO" if p >= 80 else "OK"
        add("discos", niv, f"{m}: {p}% usado, {u.free // 2**30} GB libres",
            "" if niv == "OK" else "Liberar espacio o ampliar; revisar respaldos antiguos")
    _, o, _ = sh("sudo -n true 2>/dev/null && echo si || echo no")
    for linea in sh("df -h --output=target,pcent -x tmpfs -x devtmpfs -x squashfs | tail -n +2")[1].splitlines():
        pass


def s_red(cfg):
    ip = cfg["IP_TS_GPU"]
    rc, o, _ = sh("tailscale status 2>&1")
    linea = next((l for l in o.splitlines() if ip in l), "")
    if not linea:
        add("red", "FALLO", f"El nodo {ip} no aparece en Tailscale", "tailscale status; revisar que el nodo esté conectado")
    elif "offline" in linea:
        add("red", "FALLO", "Nodo remoto offline en Tailscale: " + linea.split()[1], "Encender o reconectar el nodo")
    else:
        add("red", "OK" if "direct" in linea else "AVISO",
            "Tailscale al nodo: " + ("conexión directa" if "direct" in linea else "vía relay (más lento)"),
            "" if "direct" in linea else "Revisar NAT/UDP 41641 en ambos equipos")
    rc, o, _ = sh(f"ping -c 3 -W 2 {ip} | tail -1")
    m = re.search(r"= [\d.]+/([\d.]+)/", o)
    if m:
        ms = float(m.group(1)); add("red", "OK" if ms < 30 else "AVISO", f"Latencia al nodo: {ms:.1f} ms")
    else:
        add("red", "FALLO", "El nodo no responde a ping", "Revisar red y firewall")
    rc, o, _ = sh(f"timeout 5 bash -c '</dev/tcp/{ip}/445' && echo ok")
    add("red", "OK" if "ok" in o else "FALLO", "Puerto SMB (445) del nodo: " + ("accesible" if "ok" in o else "inaccesible"),
        "" if "ok" in o else "Revisar Samba y el firewall del nodo (solo Tailscale/LAN)")
    rc, o, _ = sh(f"timeout 5 bash -c '</dev/tcp/{cfg['IP_TS_SERVIDOR']}/2223' && echo ok")
    add("red", "OK" if "ok" in o else "AVISO", "SSH de Forgejo (2223): " + ("responde" if "ok" in o else "sin respuesta"))


def s_nodo(cfg):
    script = (
        "echo HOST=$(hostname); echo UP=$(uptime -p); "
        "echo FALL=$(systemctl --failed --no-legend --plain | wc -l); echo FALLU=$(systemctl --user --failed --no-legend --plain | wc -l); echo FALLN=$( (systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain) | awk '{print $1}' | tr '\\n' ' '); "
        "echo LMS=$(systemctl --user is-active lmstudio); echo MAILT=$(systemctl --user is-active correo-sync.timer); "
        "echo SMB=$(systemctl is-active smbd); echo DISCO=$(df --output=pcent / | tail -1 | tr -d ' %'); "
        "echo RAM=$(free -m | awk '/Mem/{print $7}'); echo SWAP=$(free -m | awk '/Inter|Swap/{print $3}'); "
        "echo LOAD=$(cut -d' ' -f1 /proc/loadavg); echo NPROC=$(nproc); "
        "echo GPU=$(nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu --format=csv,noheader,nounits 2>/dev/null | tr -d ' '); "
        "echo REB=$([ -f /var/run/reboot-required ] && echo si || echo no); echo UPG=$(LC_ALL=C apt list --upgradable 2>/dev/null | grep -c upgradable); "
        "echo SEC=$(LC_ALL=C apt list --upgradable 2>/dev/null | grep -c security); "
        "echo SSHL=$(ss -tlnH | awk '{print $4}' | grep -E '^(0.0.0.0|\\*|\\[::\\]):(22|445|139)$' | tr '\\n' ' '); "
        "echo CLAUDE=$($HOME/.local/bin/claude --version 2>/dev/null | head -1)"
    )
    rc, o, e = ssh_verbo(cfg, "estado-nodo", 60)
    if rc != 0 or "HOST=" not in o:
        add("nodo", "FALLO", f"No se pudo entrar por SSH al nodo ({e[:80]})", "Encender el nodo; probar `ssh " + cfg["NODO_SSH"] + "`")
        return
    d = dict(l.split("=", 1) for l in o.splitlines() if "=" in l)
    NODO_D.update(d)
    add("nodo", "INFO", f"Nodo {d['HOST']}: {d['UP']}")
    n = int(d.get("FALL", 0)) + int(d.get("FALLU", 0))
    add("nodo", "OK" if n == 0 else "FALLO", "Unidades fallidas en el nodo: %d %s" % (n, d.get("FALLN", "")), "" if n == 0 else f"ssh {cfg['NODO_SSH']} 'journalctl -xeu <unidad> --no-pager | tail -30'")
    for k, nom in (("LMS", "Servicio LM Studio"), ("MAILT", "Temporizador de correo"), ("SMB", "Samba")):
        v = d.get(k, "?"); add("nodo", "OK" if v == "active" else "FALLO", f"{nom}: {v}",
                               "" if v == "active" else "ssh nodo systemctl --user restart lmstudio (o el servicio indicado)")
    carga, nproc = float(d.get("LOAD", 0)), int(d.get("NPROC", 1))
    add("nodo", "OK" if carga < nproc else "AVISO", f"Carga {carga} con {nproc} hilos; RAM disponible {d.get('RAM')} MB; swap {d.get('SWAP')} MB")
    if d.get("GPU"):
        u, mu, mt, t = d["GPU"].split(",")
        add("nodo", "OK" if int(t) < 85 else "AVISO", f"GPU: {u}% de uso, VRAM {mu}/{mt} MiB, {t} °C")
    else:
        add("nodo", "AVISO", "No se detecta la GPU (nvidia-smi sin datos)", "Revisar el controlador NVIDIA tras el reinicio")
    p = int(d.get("DISCO", 0)); add("nodo", "OK" if p < 80 else "AVISO", f"Disco del nodo: {p}% usado")
    if d.get("REB") == "si":
        add("nodo", "AVISO", "El nodo pide reiniciar", "Programar reinicio del nodo")
    if int(d.get("SEC", 0)) > 0:
        add("vulnerabilidades", "AVISO", f"Nodo: {d['SEC']} actualizaciones de seguridad pendientes ({d['UPG']} en total)",
            "ssh nodo: sudo apt upgrade (lo ejecuta el usuario)")
    if d.get("SSHL"):
        add("vulnerabilidades", "AVISO", "Nodo: escuchan en todas las interfaces los puertos " + d["SSHL"].strip(),
            "Atar SSH y Samba a Tailscale/LAN (ListenAddress; bind interfaces only = yes) y revisar el firewall")
    add("nodo", "OK" if d.get("CLAUDE") else "AVISO", "Claude remoto: " + (d.get("CLAUDE") or "no encontrado en ~/.local/bin/claude"))


def s_ias(cfg, gen):
    st, b = http(cfg["URL_OLLAMA"] + "/api/tags")
    if st == 200:
        mods = [m["name"] for m in json.loads(b).get("models", [])]
        add("ias", "OK", "Ollama responde. Modelos: " + (", ".join(mods) or "ninguno"))
    else:
        add("ias", "FALLO", "Ollama no responde", "sudo systemctl status ollama")
    st, b = http(cfg["URL_LMSTUDIO"] + "/v1/models")
    if st == 200:
        mods = [m["id"] for m in json.loads(b).get("data", [])]
        fam = [m for m in mods if "embed" not in m and cfg.get("MODELO_LM", "x")[:6] in m]
        if len(fam) > 1:
            add("modelos", "AVISO", "LM Studio lista dos entradas del mismo modelo (" + ", ".join(fam) + "): puede haber una copia duplicada en VRAM",
                "En el nodo: lms ps; descargar la sobrante con lms unload <id>")
        add("ias", "OK" if cfg.get("MODELO_LM") in mods else "AVISO", "LM Studio responde. Modelos cargados: " + (", ".join(mods) or "ninguno"),
            "" if cfg.get("MODELO_LM") in mods else f"Cargar {cfg.get('MODELO_LM')}: ssh nodo systemctl --user restart lmstudio")
    else:
        add("ias", "FALLO", "LM Studio no responde", "ssh nodo systemctl --user restart lmstudio")
    if gen:
        t0 = time.time(); st, b = http(cfg["URL_LMSTUDIO"] + "/v1/chat/completions", 120,
              {"model": cfg["MODELO_LM"], "max_tokens": 64, "messages": [{"role": "user", "content": "Responde OK"}]})
        add("ias", "OK" if st == 200 else "FALLO", f"Prueba de generación LM Studio: {'%.1f s' % (time.time() - t0) if st == 200 else 'falló'}")
        t0 = time.time(); st, b = http(cfg["URL_OLLAMA"] + "/api/generate", 180,
              {"model": cfg["MODELO_OLLAMA"], "prompt": "Responde OK", "stream": False, "options": {"num_predict": 16}})
        add("ias", "OK" if st == 200 else "FALLO", f"Prueba de generación Ollama: {'%.1f s' % (time.time() - t0) if st == 200 else 'falló'}")
    rc, o, _ = sh("claude --version")
    add("ias", "OK" if rc == 0 else "AVISO", "Claude local: " + (o or "no disponible"))
    mcp = os.path.expanduser(cfg.get("MCP_RUTA", ""))
    if mcp:
        rc, _, e = sh(f"python3 -I -m py_compile {mcp}")
        add("ias", "OK" if rc == 0 else "FALLO", "Servidor MCP: " + ("el código compila" if rc == 0 else "error: " + e[:80]))
    reg = os.path.expanduser(cfg.get("REGISTRO", ""))
    if reg and os.path.exists(reg):
        edad = (time.time() - os.path.getmtime(reg)) / 3600
        add("ias", "INFO", f"Última llamada registrada hace {edad:.1f} h (red_registro)")


def s_vulnerabilidades(cfg):
    _, o, _ = sh("LC_ALL=C apt list --upgradable 2>/dev/null | grep -c upgradable; LC_ALL=C apt list --upgradable 2>/dev/null | grep -c security")
    tot, sec = (o.split() + ["0", "0"])[:2]
    add("vulnerabilidades", "AVISO" if int(sec) else "OK", f"Servidor: {sec} actualizaciones de seguridad pendientes ({tot} en total)",
        "sudo apt upgrade; reiniciar si lo pide" if int(sec) else "")
    _, o, _ = sh("docker ps --format '{{.Names}}|{{.Image}}' | grep -E ':latest$|^[^|]*\\|[^:]*$' | cut -d'|' -f1 | tr '\\n' ' '")
    if o:
        add("vulnerabilidades", "INFO", "Contenedores con imagen sin versión fija (:latest): " + o,
            "Fijar versiones en los compose y reconstruir con --pull")
    _, o, _ = sh("docker ps -q | xargs -r docker inspect -f '{{.Name}} {{range .Mounts}}{{.Source}} {{end}}' | grep docker.sock | awk '{print $1}' | tr -d / | tr '\\n' ' '")
    if o:
        add("vulnerabilidades", "INFO", "Contenedores con el socket de Docker (equivale a control del host): " + o,
            "Mantener solo los necesarios y en solo lectura (:ro) cuando se pueda")
    _, o, _ = sh("find ~ -maxdepth 4 -name '.env*' -type f ! -path '*/node_modules/*' ! -perm 600 ! -name '*.example' ! -name '*.ejemplo' 2>/dev/null | head")
    if o:
        add("vulnerabilidades", "AVISO", "Archivos .env con permisos distintos de 600:\n    " + o.replace("\n", "\n    "), "chmod 600 <archivo>")
    else:
        add("vulnerabilidades", "OK", "Archivos .env con permisos 600")
    dom = cfg.get("DOMINIO_HTTPS", "")
    if dom:
        rc, o, _ = sh(f"echo | timeout 10 openssl s_client -servername {dom} -connect 127.0.0.1:443 2>/dev/null | openssl x509 -noout -enddate")
        m = re.search(r"notAfter=(.*)", o)
        if m:
            dias = (datetime.datetime.strptime(m.group(1).strip(), "%b %d %H:%M:%S %Y %Z") - datetime.datetime.utcnow()).days
            add("vulnerabilidades", "OK" if dias > 21 else "FALLO" if dias < 7 else "AVISO", f"Certificado de {dom}: vence en {dias} días",
                "" if dias > 21 else "sudo certbot renew --dry-run; revisar certbot.timer")
        else:
            add("vulnerabilidades", "AVISO", f"No se pudo leer el certificado de {dom}", "Revisar Apache y el reenvío de puertos 80/443")
    rc, _, _ = sh("sudo -n true")
    cmds = ["sudo fail2ban-client status sshd", "sudo ufw status verbose",
            "sudo sshd -T | grep -Ei 'passwordauthentication|permitrootlogin|allowusers|^port'",
            "sudo needrestart -r l", "sudo lynis audit system --quick"]
    if dom:
        cmds.insert(3, "sudo certbot certificates")
    if rc == 0:
        for c in cmds[:3]:
            _, o, _ = sh(c); add("vulnerabilidades", "INFO", f"{c}\n    " + o.replace("\n", "\n    ")[:600])
        SUDO_PENDIENTE.extend(cmds[3:])
    else:
        SUDO_PENDIENTE.extend(cmds)


def s_modelos(cfg):
    """Recomienda modelos y reparto para que las IAs trabajen en armonía y se ahorren tokens de Claude."""
    # --- capacidad real medida
    _, ram, _ = sh("free -m | awk '/Mem/{print $2, $7}'")
    ram_tot, ram_disp = [int(x) for x in (ram.split() + ["0", "0"])[:2]]
    nproc = os.cpu_count() or 1
    _, g, _ = sh("lspci | grep -Eic 'nvidia|amd.*(radeon|vga)'")
    srv_gpu = g.strip() not in ("", "0")
    add("modelos", "INFO", f"Servidor: {nproc} núcleos, {ram_tot // 1024} GB de RAM ({ram_disp // 1024} GB disponibles), {'con' if srv_gpu else 'sin'} GPU dedicada")
    # servidor sin GPU: techo de modelo
    st, b = http(cfg["URL_OLLAMA"] + "/api/tags")
    if st == 200:
        for m in json.loads(b).get("models", []):
            gb = m.get("size", 0) / 1e9
            if not srv_gpu and nproc <= 8 and gb > 1.3:
                add("modelos", "AVISO", f"Ollama: '{m['name']}' ({gb:.1f} GB) es grande para un servidor de {nproc} núcleos sin GPU (≈2 tok/s medidos)",
                    "Usar un modelo de 0,5–1,5 B (p. ej. qwen2.5-coder:1.5b) solo para tareas triviales, o derivar todo al nodo con GPU")
            else:
                add("modelos", "OK", f"Ollama: '{m['name']}' ({gb:.1f} GB) acorde al hardware")
    # nodo con GPU: cuánto cabe
    if NODO_D.get("GPU"):
        u, mu, mt, t = [float(x) for x in NODO_D["GPU"].split(",")]
        libre = mt - mu
        max_b = max(0, (mt / 1024 * 0.8 - 1.5) / 0.6)
        add("modelos", "INFO", f"Nodo GPU: {mt / 1024:.1f} GB de VRAM ({libre / 1024:.1f} GB libres con el modelo cargado). Cabe un modelo de hasta ~{max_b:.0f} B en Q4 con contexto 8k")
        if libre < 1500:
            add("modelos", "AVISO", "VRAM casi llena: riesgo de fallos o expulsión del modelo", "Bajar contexto, cuantización o tamaño; cerrar otros usos de la GPU")
        elif libre > 3500:
            add("modelos", "INFO", f"Hay {libre / 1024:.1f} GB de VRAM libres", "Se puede subir el contexto (p. ej. 16k) o probar un modelo mayor en Q4 si la calidad lo exige; medir antes con medir_ias_paralelo.py")
    # --- uso real y ahorro (registro de llamadas)
    reg = os.path.expanduser(cfg.get("REGISTRO", ""))
    filas = []
    if reg and os.path.exists(reg):
        for l in open(reg):
            try:
                filas.append(json.loads(l))
            except Exception:
                pass
    if not filas:
        add("modelos", "INFO", "Sin llamadas registradas todavía: no hay datos de uso para calibrar el reparto")
        return
    g = {}
    for f in filas:
        k = f"{f.get('nodo')}/{f.get('modelo')}"
        x = g.setdefault(k, dict(n=0, err=0, ent=0, sal=0, seg=0.0))
        x["n"] += 1; x["err"] += 0 if f.get("ok") else 1
        x["ent"] += f.get("tokens_entrada") or 0; x["sal"] += f.get("tokens_salida") or 0; x["seg"] += f.get("segundos") or 0
    for k, x in g.items():
        tps = x["sal"] / x["seg"] if x["seg"] else 0
        add("modelos", "AVISO" if x["err"] / x["n"] > 0.1 else "INFO",
            f"{k}: {x['n']} llamadas, {x['err']} errores, {tps:.0f} tok/s efectivos, {x['ent']} tokens leídos, {x['sal']} generados",
            "Revisar errores y tiempos de espera" if x["err"] / x["n"] > 0.1 else "")
    loc = [f for f in filas if f.get("herramienta") == "ollama_generar" and f.get("ok")]
    leido = sum((f.get("chars_respuesta") or 0) / 4 for f in loc)
    escrito = sum((f.get("chars_prompt") or 0) / 4 for f in loc)
    neto = leido - escrito - leido * 0.2
    leidos_ext = sum(f.get("tokens_entrada") or 0 for f in filas if f.get("herramienta", "").startswith(("correo", "cuaderno")))
    add("modelos", "INFO", f"Ahorro estimado de tokens de Claude: ~{max(neto, 0):.0f} por generación delegada y ~{leidos_ext} tokens de correo/cuadernos leídos fuera del contexto del director")
    ratio = (sum(f.get("tokens_entrada") or 0 for f in loc) / max(sum(f.get("tokens_salida") or 0 for f in loc), 1))
    if loc and ratio < 1:
        add("modelos", "INFO", "Las delegaciones generan más texto del que leen: ahorran poco",
            "Delegar cuando el modelo local LEE mucho y devuelve poco (clasificar, extraer, resumir lotes); redactar y razonar queda con Claude")
    # --- coherencia entre configuración y reglas
    cl = os.path.expanduser("~/.claude/CLAUDE.md")
    if os.path.exists(cl):
        t = open(cl).read()
        if cfg.get("MODELO_LM", "") and cfg["MODELO_LM"] not in t:
            add("modelos", "AVISO", f"El modelo cargado ('{cfg['MODELO_LM']}') no aparece en tu CLAUDE.md", "Alinear las reglas con el modelo real")
        if re.search(r"Scripts chicos.*qwen", t) and not srv_gpu:
            add("modelos", "AVISO", "CLAUDE.md manda los scripts chicos a qwen (servidor sin GPU, ≈2 tok/s)",
                "Cambiar a: scripts muy cortos en qwen; el resto en el nodo GPU. El skill reparto-tareas-red ya lo indica")
    add("modelos", "INFO", "Reparto recomendado: Claude = razonar/redactar/código; modelo del nodo GPU = lotes, confidencial, correo y cuadernos; "
                           "modelo pequeño del servidor = solo tareas triviales. Un modelo por GPU, sin duplicar el mismo modelo en ambos equipos")


def s_accesos(cfg):
    """Autorización validada + cifrado en cada ruta de acceso: IAs, SSH, SMB, Tailscale, discos, MQTT."""
    # 1. IAs: una llamada sin credencial no debería funcionar
    for nombre, u in (("Ollama", cfg["URL_OLLAMA"] + "/api/tags"), ("LM Studio", cfg["URL_LMSTUDIO"] + "/v1/models")):
        st, _ = http(u, auth=False)
        if st == 200:
            add("accesos", "AVISO", f"{nombre} responde SIN credencial (HTTP 200) y por HTTP: cualquier dispositivo de la tailnet puede usarlo; el cifrado es solo el de Tailscale",
                "Dejarlo en 127.0.0.1 y publicarlo con un proxy que exija token (Bearer) y TLS, o `tailscale serve`; limitar con ACL de Tailscale (guía 18)")
        elif st in (401, 403):
            add("accesos", "OK", f"{nombre} exige credencial (HTTP {st})" + (" y usa TLS" if u.startswith("https://") else " (sin TLS)"))
        else:
            add("accesos", "INFO", f"{nombre}: sin respuesta al comprobar autenticación")
    # 2. SSH local: clave sin contraseña de acceso + llave privada sin passphrase
    rc, o, _ = sh("grep -hEi '^(PasswordAuthentication|PermitRootLogin|AllowUsers)' /etc/ssh/sshd_config.d/*.conf /etc/ssh/sshd_config 2>/dev/null")
    ok = "PasswordAuthentication no" in o
    add("accesos", "OK" if ok else "AVISO", "SSH del servidor: " + ("solo clave pública" if ok else "puede aceptar contraseña"),
        "" if ok else "PasswordAuthentication no en /etc/ssh/sshd_config.d/")
    aut = os.path.basename(cfg.get("LLAVE_AUTOMATIZACION", "id_ed25519_red"))  # restringida en el destino: sin passphrase a propósito
    sinp = [k for k in glob.glob(os.path.expanduser("~/.ssh/id_*")) if not k.endswith(".pub")
            and os.path.basename(k) != aut
            and sh(f"ssh-keygen -y -P '' -f {shlex.quote(k)}")[0] == 0]
    if sinp:
        add("accesos", "AVISO", "Llaves SSH privadas sin passphrase en el servidor: " + ", ".join(os.path.basename(k) for k in sinp),
            "Agregar passphrase (ssh-keygen -p) y usar ssh-agent, o restringir la clave en authorized_keys con from=<IP>,no-port-forwarding,no-agent-forwarding")
    # 3. Nodo: SSH, llaves y SMB
    rc, o, _ = ssh_verbo(cfg, "accesos-nodo", 40)
    if rc == 0:
        add("accesos", "OK" if "PasswordAuthentication no" in o else "AVISO", "SSH del nodo: " + ("solo clave pública" if "PasswordAuthentication no" in o else "puede aceptar contraseña"))
        ak = re.search(r"AKSIN=(\d+)", o)
        if ak:
            add("accesos", "OK" if int(ak.group(1)) == 0 else "AVISO",
                "authorized_keys del nodo: " + ("todas las llaves con restricción from=" if int(ak.group(1)) == 0 else f"{ak.group(1)} llave(s) sin restricción from= (acceso desde cualquier origen)"),
                "" if int(ak.group(1)) == 0 else "Restringir con from=<IP>,restrict o retirar las llaves que no se usen")
        m = re.search(r"SINP=(\d+)", o)
        if m and int(m.group(1)) > 0:
            add("accesos", "AVISO", f"Nodo: {m.group(1)} llave(s) SSH privada(s) sin passphrase", "Agregar passphrase o restringir la clave con from=<IP>")
        enc = re.search(r"smb encrypt\s*=\s*(\w+)", o)
        minp = re.search(r"server min protocol\s*=\s*(\w+)", o)
        bind = re.findall(r"bind interfaces only\s*=\s*(\w+)", o)
        add("accesos", "OK" if enc and enc.group(1) in ("required", "mandatory") else "AVISO",
            f"Samba del nodo: cifrado SMB {'obligatorio' if enc and enc.group(1) in ('required','mandatory') else 'no obligatorio'}; protocolo mínimo {minp.group(1) if minp else 'por defecto'}; bind interfaces only={bind[-1] if bind else 'no definido'}",
            "En smb.conf [global]: smb encrypt = required; server min protocol = SMB3; bind interfaces only = yes (lo aplica el usuario con sudo)")
    # 4. Montajes SMB del servidor
    for l in sh("findmnt -rn -t cifs -o TARGET,OPTIONS")[1].splitlines():
        t, _, opts = l.partition(" ")
        sello = "seal" in opts
        ver = re.search(r"vers=([\d.]+)", opts)
        add("accesos", "OK" if sello else "AVISO", f"Montaje SMB {t}: SMB {ver.group(1) if ver else '?'}, cifrado de protocolo {'activo (seal)' if sello else 'no activo'}",
            "" if sello else "Agregar `seal` en las opciones de /etc/fstab (requiere SMB3)")
    # 5. Discos: ¿cifrados en reposo?
    _, o, _ = sh("lsblk -rno NAME,TYPE,MOUNTPOINT | awk '$3!=\"\"'")
    cifrados = {l.split()[2] for l in o.splitlines() if len(l.split()) > 2 and l.split()[1] == "crypt"}
    sin = [m for m in lista(cfg, "MONTAJES") + ["/"] if os.path.ismount(m) and m not in cifrados and not sh(f"findmnt -no FSTYPE {m}")[1].startswith(("cifs", "autofs"))]
    if sin:
        add("accesos", "AVISO", "Discos sin cifrado en reposo: " + ", ".join(sin) + (" (cifrados: " + ", ".join(sorted(cifrados)) + ")" if cifrados else ""),
            "Cifrar con LUKS los que guarden datos sensibles; como mínimo, mover llaves y secretos a un volumen cifrado")
    if os.path.exists("/root") and sh("sudo -n test -d /root/llaves && echo si")[1] == "si":
        add("accesos", "AVISO", "Hay llaves de volúmenes cifrados guardadas en el disco del sistema (/root/llaves)",
            "Si el disco del sistema no está cifrado, quien tenga el equipo puede abrir los volúmenes; usar frase tecleada o mover la llave a un medio aparte")
    # 6. Tailscale: dispositivos viejos o sin ACL verificable
    for l in sh("tailscale status")[1].splitlines():
        m = re.search(r"offline, last seen (\d+)d", l)
        if m and int(m.group(1)) >= 7:
            add("accesos", "AVISO", f"Dispositivo de Tailscale sin conexión hace {m.group(1)} días: {l.split()[1]}",
                "Si ya no se usa, quitarlo en el panel de Tailscale (revoca su acceso)")
    add("accesos", "INFO", "Las ACL de Tailscale no se pueden leer desde la línea de comandos: revísalas en el panel de administración (etiquetas y puertos permitidos por origen)")
    # 7. MQTT
    mq = os.path.expanduser(cfg.get("MQTT_CONF", ""))
    if mq and os.path.exists(mq):
        t = open(mq).read()
        anon = re.search(r"allow_anonymous\s+(\w+)", t)
        add("accesos", "OK" if anon and anon.group(1) == "false" else "FALLO", "MQTT: " + ("exige usuario y contraseña" if anon and anon.group(1) == "false" else "permite acceso anónimo"),
            "" if anon and anon.group(1) == "false" else "allow_anonymous false y password_file")
        loc = [x for x in sh("ss -tlnH")[1].splitlines() if ":1883" in x]
        pub = [x for x in loc if not x.split()[3].startswith("127.")]
        if pub and "cafile" not in t and "certfile" not in t:
            add("accesos", "AVISO", "MQTT escucha fuera de localhost sin TLS", "Agregar listener 8883 con TLS o dejarlo en 127.0.0.1")


SECCIONES = {"accesos": s_accesos, "reinicio": s_reinicio, "servicios": s_servicios, "puertos": s_puertos, "http": s_http, "discos": s_discos,
             "red": s_red, "nodo": s_nodo, "vulnerabilidades": s_vulnerabilidades}

ORDEN = ["reinicio", "servicios", "contenedores", "puertos", "http", "discos", "red", "nodo", "ias", "modelos", "accesos", "vulnerabilidades"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="~/.config/revision-red/red.env")
    ap.add_argument("--gen", action="store_true", help="incluye una generación mínima en cada modelo (usa CPU/GPU)")
    ap.add_argument("--solo", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    cfg = cargar(a.config)
    quedan = [s.strip() for s in a.solo.split(",") if s.strip()] or None
    for n, f in SECCIONES.items():
        if quedan and n not in quedan and n != "ias":
            continue
        try:
            f(cfg)
        except Exception as e:
            add(n, "FALLO", f"La revisión '{n}' falló: {str(e)[:100]}", "Revisar la configuración")
        if n == "nodo" and (not quedan or "ias" in quedan):
            try:
                s_ias(cfg, a.gen)
                s_modelos(cfg)
            except Exception as e:
                add("ias", "FALLO", f"La revisión 'ias' falló: {str(e)[:100]}")
    marca = {"OK": "[ OK ]", "INFO": "[info]", "AVISO": "[AVISO]", "FALLO": "[FALLO]"}
    sec_actual = None
    for sec, niv, msg, acc in sorted(RES, key=lambda r: ORDEN.index(r[0]) if r[0] in ORDEN else 99):
        if sec != sec_actual:
            print(f"\n== {sec.upper()} =="); sec_actual = sec
        print(f"{marca[niv]} {msg}" + (f"\n         -> {acc}" if acc and niv in ('AVISO', 'FALLO') else ""))
    n = {k: sum(1 for r in RES if r[1] == k) for k in NIVELES}
    print(f"\nRESUMEN: {n['OK']} ok, {n['AVISO']} avisos, {n['FALLO']} fallos")
    if SUDO_PENDIENTE:
        print("\nREVISIONES CON SUDO (las ejecuta el usuario):")
        for c in SUDO_PENDIENTE:
            print("  " + c)
    destino = a.json or os.path.expanduser(f"~/.local/share/revision-red/{datetime.datetime.now():%Y%m%d-%H%M%S}.json")
    json.dump({"fecha": datetime.datetime.now().isoformat(), "resultados": RES, "sudo": SUDO_PENDIENTE}, open(destino, "w"), indent=1, ensure_ascii=False)
    print(f"\nInforme guardado en {destino}")


if __name__ == "__main__":
    main()
