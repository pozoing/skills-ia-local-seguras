# 17 · Medir las 4 IAs en paralelo y proponer mejoras

Variables: `<IP_TS_SERVIDOR>`, `<IP_TS_GPU>`, `<MODELO_OLLAMA>`, `<MODELO_LOCAL>`, alias SSH `gpu`. Requiere guías 09, 12, 13 y 16.

Las 4 IAs: **Ollama** (equipo sin GPU), **LM Studio** (equipo con GPU), **Claude director** y **Claude remoto** (por SSH en el equipo con GPU). El objetivo es ver cuánto se retrasa cada una cuando las otras trabajan a la vez y qué le pasa a cada equipo.

## Paso 1 · Medir
Script de solo lectura: [../scripts/medir_ias_paralelo.py](../scripts/medir_ias_paralelo.py). Pide al usuario los valores reales y ejecuta (Python estándar, sin dependencias):
```bash
python3 -I scripts/medir_ias_paralelo.py \
  --ollama http://<IP_TS_SERVIDOR>:11434 --modelo-ollama <MODELO_OLLAMA> \
  --lmstudio http://<IP_TS_GPU>:1234   --modelo-lm <MODELO_LOCAL> \
  --ssh-gpu gpu --repeticiones 3 --salida resultados.json
```
- `--sin-claude` omite los dos Claude (no gasta tokens ni cuota). Úsalo si solo interesa el hardware.
- Cada ronda hace primero un **calentamiento** (carga de modelos), luego mide **una por una** (línea base) y después **las 4 a la vez** (paralelo).
- Mientras corre el paralelo, muestrea cada 1–2 s la carga de CPU, RAM libre y swap del servidor, y carga de CPU y uso de GPU del nodo remoto.
- Los modelos locales reciben un prompt de ~80 palabras para que haya carga real; los Claude, uno trivial (solo miden latencia de la ruta, no el modelo).
- Repite 3 veces o más y usa la mediana. Haz la medición en horas de uso normal y otra vez con el servidor tranquilo para comparar.

Requisitos que el script revela si fallan:
- **Claude local:** `claude -p` necesita una sesión activa. Si dice "sin sesion activa", el usuario debe iniciar sesión (`claude` → `/login`).
- **Claude remoto:** por SSH no se carga el PATH interactivo; usa la ruta completa (`--claude-remoto-bin ~/.local/bin/claude`). Además la sesión del nodo debe estar autenticada.
- Un modelo que **razona** puede tardar bastante; sube `--timeout`.

## Paso 2 · Cómo leer el resultado
| Columna | Qué indica |
|---|---|
| `solo (s)` | Latencia con todo lo demás en reposo (línea base) |
| `paralelo (s)` | Latencia con las otras 3 trabajando |
| `factor` | `paralelo / solo`. 1,0 = sin interferencia; 1,3 = 30 % más lento; ≥ 2 = problema |
| `tok/s` | Velocidad de generación; compárala con la esperada del hardware (guía 16) |
| Equipos | Carga máxima, RAM libre mínima, swap y uso máximo de GPU durante el paralelo |

Umbrales de decisión:
- `factor` ≤ 1,2 → sin sobrecarga relevante.
- 1,2–1,8 → hay competencia por un recurso; busca cuál con las columnas de equipos.
- ≥ 1,8 o carga de CPU **mayor que 2× el número de núcleos** o swap > 0 → saturación: actuar.
- `tok/s` solo por debajo de lo esperado (p. ej. un modelo 3 B en CPU < 5 tok/s) → el problema no es el paralelismo sino el modelo o el hardware.

## Paso 3 · Diagnóstico por síntoma → causa → mejora
| Síntoma | Causa probable | Propuesta |
|---|---|---|
| Ollama muy lento incluso solo (≈ 2 tok/s) | Modelo en CPU de pocos núcleos compitiendo con Frigate, n8n y bases de datos | Bajar a un modelo más pequeño (1–1,5 B), limitar hilos (`OLLAMA_NUM_THREAD`), o **mover las tareas al nodo con GPU**; reservar el modelo del servidor solo para scripts cortos |
| Carga de CPU del servidor muy superior a sus núcleos durante el paralelo | Ollama usa todos los núcleos y desplaza a los demás servicios | `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `CPUQuota=200%` en el override del servicio de Ollama; limitar `cpus` en contenedores secundarios |
| Swap en uso o RAM libre baja | Modelo + servicios exceden la memoria | Liberar con `OLLAMA_KEEP_ALIVE=1m` para descargar el modelo; `mem_limit` en contenedores; revisar el modelo elegido (guía 16) |
| LM Studio con `factor` ≈ 1 y GPU < 70 % | Sin interferencia; la GPU tiene holgura | Se puede subir el contexto o usar un modelo mayor si cabe en VRAM |
| LM Studio con `factor` > 1,3 y GPU ~100 % | Cola en la GPU (varias peticiones a la vez, o Frigate en la misma GPU) | Serializar peticiones en el MCP (una a la vez por GPU), bajar contexto, mover la decodificación de Frigate a otra GPU/CPU |
| Claude remoto lento y la carga del nodo alta | El nodo comparte CPU con LM Studio y con el servicio de correo | `nice`/`CPUQuota` al timer de sincronización de correo; ejecutar Claude remoto fuera de la hora de sincronización |
| Claude local/remoto fallan | Sesión caducada o PATH distinto por SSH | Reiniciar sesión; usar ruta completa del binario |
| Picos a una hora fija | Respaldo nocturno o sincronizaciones | Mover el respaldo o aplicarle `ionice -c3 nice -n19` |
| `factor` alto solo cuando se juntan dos IAs concretas | Competencia por el mismo recurso (CPU del servidor o GPU del nodo) | Reglas de **exclusión mutua** en el MCP: no lanzar a la vez dos tareas pesadas del mismo equipo |

## Paso 4 · Cambios de configuración típicos
**Ollama (servidor sin GPU)** — en `sudo systemctl edit ollama` (el usuario aplica):
```ini
[Service]
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_KEEP_ALIVE=2m"
CPUQuota=200%
Nice=10
```
**Servidor MCP:** añadir un **semáforo por equipo** (máximo 1 petición pesada simultánea por GPU y 1 por CPU del servidor), `timeout` por herramienta y mensaje claro si el nodo está ocupado o apagado.

**Contenedores secundarios** (compose): `cpus: "0.5"` y `mem_limit: 256m` en servicios poco críticos; `restart: unless-stopped` se mantiene.

**Tareas programadas:** `Nice=15` e `IOSchedulingClass=idle` en los servicios de sincronización y respaldo.

**Reparto de tareas:** si el nodo con GPU tiene holgura (GPU < 70 %), traslada lotes grandes allí y deja al servidor solo scripts cortos; actualiza el skill `reparto-tareas-red`.

## Paso 5 · Aplicar y volver a medir
1. Presenta al usuario una tabla **hallazgo → cambio propuesto → riesgo** y pide confirmación; no cambies servicios del servidor ni del nodo sin ella (en el nodo, modificar archivos exige confirmación).
2. Aplica **un cambio por vez** y repite la medición con los mismos parámetros.
3. Registra antes/después en una tabla (mediana de `solo`, `paralelo`, `factor`, carga máxima) y conserva el `resultados.json` con fecha.
4. Repite la medición tras cambios de hardware, nuevos modelos o servicios nuevos, y trimestralmente.

## Plantilla de informe
| IA | solo (s) | paralelo (s) | factor | tok/s | Veredicto |
|---|---|---|---|---|---|
| Ollama | | | | | |
| LM Studio | | | | | |
| Claude director | | | | n/a | |
| Claude remoto | | | | n/a | |

Equipos: carga máx., RAM libre mín., swap, GPU máx. · **Top 3 cambios propuestos** · **Qué se aplicó y cómo mejoró**.

## Aprendizajes aplicados en la instalación de referencia
Primera medición real (2 repeticiones): el servidor sin GPU generaba ~2 tok/s con Ollama y la carga llegó a ~5× sus núcleos; el nodo con GPU rindió ~32 tok/s con factor ≈ 1,0. Se aplicó:
1. **Exclusión mutua por nodo en el MCP:** candado de archivo (`fcntl.flock`) por nodo en `ollama_generar` y `correo_preguntar`, con espera máxima configurable (`RED_ESPERA_MAX`, 300 s) y aviso en la respuesta. Probado: dos peticiones simultáneas al mismo nodo, la segunda esperó su turno (7 s) en lugar de competir.
2. **`keep_alive` corto en Ollama** (`RED_OLLAMA_KEEP_ALIVE`, 2 m) para liberar RAM cuando no se usa.
3. **Límites del servicio de Ollama** (los aplica el usuario con `sudo`): `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=2m`, `CPUQuota=200%`, `Nice=10`.
4. **Reparto:** lo que supera un script muy corto va al nodo con GPU.
5. **Detalles operativos:** ruta completa de `claude` por SSH y sesión activa para `claude -p`.
Después de aplicar, repetir la medición con los mismos parámetros y comparar.
