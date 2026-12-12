---
name: revision-red-post-reinicio
description: Revisa en modo solo lectura el estado completo de la red de servidores tras un reinicio (o cuando se pida un chequeo): servicios, contenedores, puertos, discos y volúmenes cifrados, nodo remoto con GPU, IAs (Ollama, LM Studio, Claude local y remoto, servidor MCP), comunicaciones por Tailscale y SMB, vulnerabilidades, y recomienda modelos para que las IAs trabajen en armonía y ahorren tokens. Presenta hallazgos con acciones propuestas y deja que el usuario decida cuáles aplicar. Usar cuando el usuario diga "revisa los servidores", "chequeo post reinicio", "¿todo quedó funcionando?", "qué modelos conviene usar" o tras un corte de luz o reinicio.
---

# Revisión de la red tras un reinicio

Cubre: servidor, nodo con GPU, IAs, discos compartidos, comunicaciones, vulnerabilidades y elección de modelos. **Solo lee; no cambia nada.** Lo que requiere `sudo` lo ejecuta el usuario.

## Requisitos
- Configuración local: `~/.config/revision-red/red.env` (permiso 600; aquí viven los datos reales, no en este skill). Si no existe, créala con el usuario a partir de [referencias/red.env.ejemplo](referencias/red.env.ejemplo).
- SSH sin contraseña hacia el nodo (alias en `NODO_SSH`).

## Procedimiento
1. **Ejecuta** el script y guarda la salida:
   ```bash
   python3 -I ~/.claude/skills/revision-red-post-reinicio/scripts/revisar_red.py
   ```
   - `--gen` agrega una generación mínima en cada modelo (usa CPU/GPU; úsalo en horas tranquilas).
   - `--solo servicios,discos,red,nodo,vulnerabilidades` limita las secciones.
   - Guarda además un JSON fechado en `~/.local/share/revision-red/` para comparar con revisiones anteriores.
2. **Interpreta** con [referencias/criterios-de-decision.md](referencias/criterios-de-decision.md): agrupa los hallazgos por prioridad (1 = afecta servicio o datos, 2 = seguridad, 3 = rendimiento/optimización) y busca causas comunes (p. ej. un disco sin montar explica varios fallos).
3. **Compara** con la revisión anterior si existe (lista el directorio de informes): marca qué es nuevo, qué se resolvió y qué persiste.
4. **Presenta** una tabla: *Hallazgo · Evidencia · Impacto · Acción propuesta · Riesgo · ¿Requiere sudo?*, con las acciones ordenadas por prioridad.
5. **Deja decidir al usuario.** Pregunta cuáles aplicar. Aplica solo lo aprobado, una acción a la vez, y solo lo que no requiera `sudo` o el usuario ya ejecutó. Entrega los comandos con `sudo` listos para que él los corra.
6. **Verifica** repitiendo las secciones afectadas (`--solo ...`) y reporta el antes y el después.

## Reglas
- Modificar archivos en el nodo remoto exige confirmación explícita.
- Nunca imprimas contraseñas, tokens ni frases de discos; si aparecen, avísalo.
- Un fallo de disco (errores de E/S, volumen sin montar) tiene prioridad sobre todo lo demás: puede ocultar o causar otros fallos. No ejecutes `fsck` ni formatees sin respaldo y confirmación.
- No reinicies servicios en producción sin avisar qué dejará de responder.
- Para las revisiones que el script lista como "con sudo", pide al usuario que pegue la salida o ejecútalas si ya hay sudo sin contraseña.

## Contraseñas y claves de recuperación
Si el informe recomienda poner passphrase a una llave, cifrar un disco o crear cualquier contraseña, recuérdale al usuario que la **anote en papel y la guarde en un lugar físico que recuerde** (no junto al equipo), por si debe reingresarla tras un reinicio o una restauración. Nunca le pidas el valor, solo que confirme que lo hizo.

## Recomendación de modelos (armonía y ahorro de tokens)
La sección `MODELOS` del informe usa hardware real, el registro de llamadas y las reglas del usuario. Aplica los criterios de [referencias/criterios-de-decision.md](referencias/criterios-de-decision.md#modelos-armonía-y-ahorro-de-tokens) y termina siempre con una propuesta concreta: qué modelo en qué equipo, para qué tareas, y qué cambiar en las reglas de reparto. Para medir latencias en paralelo antes de decidir, usa `montar-servidores-laptop/scripts/medir_ias_paralelo.py`.
