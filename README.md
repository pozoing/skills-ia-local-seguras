# Skills para montar y revisar una red de servidores con IA local

Tres *skills* para Claude: guiones que una IA ejecuta y verifica paso a paso. Todos los datos de ejemplo son ficticios; la IA te pide los reales y no los incluye en ningún archivo publicado.

| Skill | Qué hace |
|---|---|
| `reparto-tareas-red` | Plantilla para decidir en qué equipo y modelo corre cada tarea, con el hardware como entrada. Se completa con los datos reales de cada usuario. |
| `montar-servidores-laptop` | 18 guías para montar un servidor propio en un equipo Linux: Docker, Nextcloud, Forgejo, n8n, Ollama y LM Studio, Tailscale, respaldos, cifrado y seguridad de accesos. Incluye scripts de medición en paralelo de las IAs, un proxy con token y TLS, un filtro SSH de verbos fijos y el guardado cifrado de un token. |
| `revision-red-post-reinicio` | Revisión de solo lectura tras un reinicio: servicios, discos, IAs, comunicaciones y seguridad. Propone acciones y el usuario decide cuáles aplicar. |

## Qué las distingue
- Cada acceso entre IAs, equipos y discos con identidad validada y cifrado.
- El hardware es una **entrada**: la IA pide CPU, memoria, GPU y modelos, mide en paralelo y recién entonces reparte las tareas entre modelos.
- Agentes que leen fuentes no confiables dentro de un entorno aislado.
- Documentan lo que no protegen.

## Autoría
Creado por **Jorge Pozo Escobar, CuantIA Ingeniería SpA** + **Claude** (Anthropic). Ver `AUTORIA.md` para la declaración y cómo verificarla.

## Uso
Copia las carpetas de `skills/` a `~/.claude/skills/` y pide a Claude que las use. Los valores reales de la revisión van en un archivo local (`red.env`, a partir de `referencias/red.env.ejemplo`) que **no** debe subirse a ningún repositorio.

## Licencia
Apache License 2.0 (ver `LICENSE`). Conserva el archivo `NOTICE` y los avisos de autoría al redistribuir.

## Requisitos y avisos
- Linux con systemd, Docker y conocimientos básicos de red. Algunos pasos usan `sudo`, que ejecuta el usuario.
- Las cifras de rendimiento mencionadas en las guías vienen de un equipo concreto: mide el tuyo.
- Úsalas bajo tu responsabilidad: haz respaldos antes de cambiar discos, cifrado o accesos. Sin garantía.
