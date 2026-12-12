# 09 · IA local: Ollama, LM Studio y servidor MCP de reparto

Variables: `<IP_TS_SERVIDOR>`, `<IP_TS_GPU>`, `<NODO_GPU_USUARIO>`, `<MODELO_LOCAL>`.

Arquitectura: el equipo **director** (sin GPU) corre Claude Code y Ollama con un modelo pequeño. El equipo **GPU** corre LM Studio con un modelo más capaz. Un servidor MCP en Python expone ambos como herramientas.

## Paso 1 · Ollama en el director
```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl edit ollama
```
Override para que escuche solo en la IP de Tailscale y espere a que exista:
```ini
[Unit]
After=tailscaled.service network-online.target
Wants=tailscaled.service
[Service]
ExecStartPre=/bin/bash -c 'for i in $(seq 60); do ip -4 addr show tailscale0 2>/dev/null | grep -q "<IP_TS_SERVIDOR>/" && exit 0; sleep 2; done; exit 1'
Environment="OLLAMA_HOST=<IP_TS_SERVIDOR>:11434"
```
> **Transitorio:** este paso deja el motor en la IP de Tailscale **sin autenticar**. Aplica de inmediato la guía 18 (paso 2): motor en `127.0.0.1` y proxy con token y TLS. No dejes el motor así más allá de las pruebas.

Modelo de scripts chicos: `OLLAMA_HOST=<IP_TS_SERVIDOR>:11434 ollama pull qwen2.5-coder:3b`.

## Paso 2 · LM Studio en el equipo GPU (servicio de usuario, sin sudo)
`~/.config/systemd/user/lmstudio.service`: levanta el servidor en `<IP_TS_GPU>:1234` y carga `<MODELO_LOCAL>` con contexto 8192 (con 8 GB de VRAM). Habilitar con `systemctl --user enable --now lmstudio` y `loginctl enable-linger <USUARIO>` para que arranque sin sesión.

Pruebas: `curl http://<IP_TS_GPU>:1234/v1/models`. Si el modelo razona antes de responder, deja margen de tiempo y de longitud en las llamadas.

## Paso 3 · SSH sin contraseña hacia el equipo GPU
En el director (llave **personal**, con passphrase; la de automatización del MCP es otra, restringida, guía 18 paso 3): `ssh-keygen -t ed25519`, `ssh-copy-id <NODO_GPU_USUARIO>@<IP_TS_GPU>` y un alias en `~/.ssh/config` (`Host gpu`, `HostName <IP_TS_GPU>`, `User <NODO_GPU_USUARIO>`).

## Paso 4 · Servidor MCP `red-ollama` (Python, stdio)
Archivo `~/.local/share/red-claude/ollama_mcp.py`, JSON-RPC por stdin/stdout (`initialize`, `tools/list`, `tools/call`). Herramientas:

| Herramienta | Función |
|---|---|
| `ollama_estado` | Consulta qué nodos y modelos responden |
| `ollama_generar(nodo, modelo, prompt)` | Genera con Ollama (director) o LM Studio (GPU) |
| `cuaderno_listar`, `cuaderno_guia`, `cuaderno_preguntar` | Cuadernos tipo NotebookLM: cada carpeta de `cuadernos/` es un cuaderno; responde un Claude remoto en modo solo lectura citando las fuentes |
| `correo_buscar(consulta)` | Busca en notmuch y devuelve solo fecha, remitente, asunto y carpeta |
| `correo_preguntar(consulta, pregunta)` | El modelo local lee los correos en el equipo GPU y responde con citas, sin pasar el contenido por Claude |
| `red_registro` | Resume llamadas a modelos locales (registro `registro.jsonl`) y estima el ahorro de tokens |

Diseño: un diccionario de nodos (nombre → motor y URL) cargado de un archivo de configuración; función `http()` con timeout; cada llamada se anota en `registro.jsonl`; las herramientas que ejecutan en otro equipo usan `ssh` con alias.

Registrar en Claude Code (`~/.claude.json`, claves `mcpServers`): comando `python3`, argumento la ruta del script. Haz copia antes de editar el archivo.

## Paso 5 · Correo indexado (opcional)
En el equipo GPU: `mbsync`/`offlineimap` por IMAP cada 15 min con un timer de usuario (`correo-sync.timer`), `notmuch` para indexar, y los PST antiguos convertidos con `readpst`. Las contraseñas IMAP las guarda el usuario en su gestor, no en el chat.

## Acceso autenticado
Los motores escuchan solo en `127.0.0.1` y se publican por un proxy con token y TLS (guía 18, paso 2). En el servidor MCP los nodos se declaran con `https://` (p. ej. `RED_OLLAMA_NODOS="nodo-a=https://<IP_TS_A>:11434,nodo-b=lmstudio:https://<IP_TS_B>:1234"`); el MCP lee el token de `~/.config/red-claude/ia.token` y verifica el certificado con `~/.config/red-claude/ia-ca.pem`.

## Reglas de uso
- Contexto de los modelos locales: 8192 tokens; no delegues textos más largos.
- El resultado de un modelo local lo revisa siempre el director.
- Pide confirmación antes de modificar archivos en el equipo GPU.

## Verificación
`ollama_estado` lista ambos nodos; `ollama_generar` con un prompt corto responde; `red_registro` muestra las llamadas.
