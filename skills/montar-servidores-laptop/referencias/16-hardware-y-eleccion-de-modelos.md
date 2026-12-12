# 16 · Análisis de hardware y elección de modelos (Ollama y LM Studio)

Hazlo **antes** de la guía 09/12 y repítelo si cambia el hardware o se agregan nodos. Resultado: una tabla "equipo → motor → modelo → contexto" que el usuario aprueba.

## Paso 1 · Inventario de cada equipo
Ejecuta en cada nodo (directo o por `ssh`); son comandos de solo lectura:
```bash
lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Flags' | cut -c1-120   # núcleos y AVX2/AVX512
free -h                                                              # RAM total y disponible
lspci | grep -Ei 'vga|3d'                                            # GPU
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv,noheader   # si hay NVIDIA
df -h / /mnt/*                                                       # espacio para modelos
systemctl list-units --type=service --state=running --no-pager | wc -l   # carga de servicios ya corriendo
```
Registra por equipo: **CPU (núcleos, AVX2), RAM total/libre, GPU y VRAM total/libre, disco libre**, y qué otros servicios compiten por esos recursos (Docker, Frigate, bases de datos).

Tabla a rellenar:
| Equipo | CPU | RAM libre | GPU / VRAM libre | Disco libre | Servicios competidores |
|---|---|---|---|---|---|
| `<EQUIPO_A>` | | | | | |
| `<EQUIPO_B>` | | | | | |

## Paso 2 · Cuánta memoria necesita un modelo
Regla práctica (pesos cuantizados Q4_K_M ≈ 0,6 GB por cada mil millones de parámetros):
`memoria ≈ parámetros(B) × 0,6 GB + caché de contexto + ~1 GB de margen`

| Tamaño del modelo | Pesos Q4 | Memoria total con contexto 8k |
|---|---|---|
| 1–3 B | 1–2 GB | 2–3 GB |
| 4–8 B | 2,5–5 GB | 4–7 GB |
| 12–14 B | 7–9 GB | 9–11 GB |
| 30 B+ | 18 GB+ | 20 GB+ |

El contexto largo cuesta memoria extra (la caché crece con los tokens). Con VRAM justa, baja el contexto antes de bajar el modelo. Los modelos de "razonamiento" gastan muchos tokens antes de responder: súmalo al tiempo y a la longitud máxima.

## Paso 3 · Reglas de decisión
1. **GPU con VRAM libre ≥ memoria total del modelo** → córrelo en GPU (rápido, 20–60 tok/s en modelos de 4–8 B). Motor recomendado: **LM Studio** (servidor compatible con OpenAI, carga y descarga de modelos por línea de comandos).
2. **GPU con VRAM justa** → modelo de menor tamaño o cuantización más agresiva (Q4 → Q3) y contexto de 4k–8k. No mezcles GPU y RAM (offload parcial) salvo que acepte ir lento.
3. **Sin GPU (solo CPU)** → modelos pequeños (1–3 B) en **Ollama**; esperan 3–10 tok/s según núcleos y RAM. Útil para scripts cortos y tareas simples, no para razonar.
4. **RAM libre baja** (otros servicios usan mucha): un modelo grande en CPU provoca swap y vuelve lento todo el servidor. Deja siempre ≥ 25 % de RAM libre.
5. **Un solo modelo grande a la vez por GPU.** Dos modelos cargados en la misma VRAM se expulsan entre sí. Si el equipo también corre Frigate (decodificación de vídeo), descuenta esa VRAM.
6. **Distribución entre equipos:** el modelo más capaz en el equipo con GPU; el más pequeño en el equipo sin GPU para tareas de bajo costo. Evita duplicar el mismo modelo en ambos.

## Paso 4 · Motor por equipo
| Situación | Motor |
|---|---|
| Equipo con GPU, uso interactivo o por API | LM Studio (`lms server start --bind <IP_TS>`) |
| Equipo sin GPU, servicio siempre activo | Ollama (servicio del sistema) |
| Ambos en el mismo equipo | Elige uno; no los dejes cargando modelos a la vez |

Mantén **un solo motor activo por GPU** (si se pasa de Ollama a LM Studio, desactiva `ollama` con `sudo systemctl disable --now ollama`; los modelos de Ollama siguen en disco).

## Paso 5 · Candidatos por categoría de tarea
No fijes nombres sin comprobar disponibilidad en ese momento: revisa los catálogos de Ollama y LM Studio. Criterios de elección:
| Tarea | Qué buscar | Tamaño típico |
|---|---|---|
| Scripts y código pequeño | modelo "coder" | 1,5–7 B |
| Extracción, clasificación, resumen en lote | instrucción general, buen español | 4–8 B |
| Razonamiento o tareas largas | modelo con razonamiento, contexto ≥ 8k | 8–14 B (si cabe) |
| Documentos confidenciales | cualquiera local; nunca nube | según equipo |

Pide al usuario el **idioma principal** y si los textos son técnicos: para español, prefiere modelos multilingües.

## Paso 6 · Prueba de rendimiento antes de decidir
Con el modelo candidato cargado y un prompt de prueba representativo (~500 tokens):
- LM Studio: `lms log stream` o la salida de `curl` con `usage` para medir tokens/s.
- Ollama: `ollama run <modelo> --verbose "<prompt>"` y leer `eval rate`.
- Vigila la GPU con `watch -n1 nvidia-smi` y la RAM con `free -h` durante la prueba.
Criterio de aceptación sugerido: ≥ 15 tok/s para uso interactivo, sin swap, y VRAM/RAM con margen.

## Paso 7 · Decisión y registro
Presenta al usuario la tabla final:
| Equipo | Motor | Modelo | Cuantización | Contexto | Uso asignado | tok/s medidos |
|---|---|---|---|---|---|---|
Aprobada, configura `ollama_generar` (guía 09) con esos nodos y actualiza el skill `reparto-tareas-red` (contexto máximo, qué va a cada modelo). Anota la fecha y el hardware: si agregas RAM, GPU o un tercer nodo, vuelve a este paso.

## Señales de que hay que revisar la elección
Respuestas lentas o cortadas, swap en uso, `nvidia-smi` cerca del 100 % de VRAM, errores de memoria al cargar, otros servicios degradados mientras el modelo trabaja.
