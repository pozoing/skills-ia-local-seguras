#!/usr/bin/env python3
# Creado por Jorge Pozo Escobar, CuantIA Ingeniería SpA + Claude (Anthropic). Ver AUTORIA.md.
# SPDX-License-Identifier: Apache-2.0
"""Mide el tiempo de respuesta de 4 IAs, una a una (línea base) y las 4 a la vez,
y muestra la sobrecarga del paralelismo junto con la carga de cada equipo.

IAs: Ollama (equipo A), LM Studio (equipo B), Claude local y Claude remoto (por SSH).
Solo lectura: no modifica archivos de los equipos. Los valores reales se pasan por argumentos.

Ejemplo (valores ficticios):
  python3 medir_ias_paralelo.py \
    --ollama http://100.64.0.10:11434 --modelo-ollama modelo-pequeno \
    --lmstudio http://100.64.0.20:1234 --modelo-lm modelo-local \
    --ssh-gpu gpu --repeticiones 2 --salida resultados.json
"""
import argparse, sys, json, os, ssl, statistics, subprocess, threading, time, urllib.request

PROMPT = "Responde solo con la palabra OK."
PROMPT_CARGA = "Escribe un párrafo de unas 80 palabras sobre las ventajas de las redes privadas virtuales."


TOKEN_ARCHIVO = os.path.expanduser("~/.config/red-claude/ia.token")
CA_ARCHIVO = os.path.expanduser("~/.config/red-claude/ia-ca.pem")


def post(url, datos, timeout):
    cab = {"Content-Type": "application/json"}
    ctx = None
    if url.startswith("https://"):                       # IAs protegidas: token Bearer + certificado propio verificado
        cab["Authorization"] = "Bearer " + open(TOKEN_ARCHIVO).read().strip()
        ctx = ssl.create_default_context(cafile=CA_ARCHIVO)
    req = urllib.request.Request(url, json.dumps(datos).encode(), cab)
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return json.loads(r.read())


def ia_ollama(a):
    t = time.time()
    r = post(a.ollama + "/api/generate", {"model": a.modelo_ollama, "prompt": PROMPT_CARGA, "stream": False,
                                          "options": {"num_predict": a.tokens}}, a.timeout)
    tok = r.get("eval_count"); dur = r.get("eval_duration")
    return time.time() - t, (tok / (dur / 1e9) if tok and dur else None)


def ia_lmstudio(a):
    t = time.time()
    r = post(a.lmstudio + "/v1/chat/completions", {"model": a.modelo_lm, "max_tokens": a.tokens_lm,
             "messages": [{"role": "user", "content": PROMPT_CARGA}]}, a.timeout)
    el = time.time() - t
    tok = (r.get("usage") or {}).get("completion_tokens")
    return el, (tok / el if tok else None)


def ia_claude(cmd):
    def f(a):
        t = time.time()
        r = subprocess.run(cmd(a), capture_output=True, text=True, timeout=a.timeout, stdin=subprocess.DEVNULL)
        if r.returncode != 0 or "Failed to authenticate" in r.stdout:
            raise RuntimeError(("Claude sin sesion activa: " + r.stdout.strip()[:60]) if "Failed to authenticate" in r.stdout else ((r.stderr or r.stdout).strip()[-80:] or f"codigo {r.returncode}"))
        return time.time() - t, None
    return f


LLAVE_AUT = os.path.expanduser(os.environ.get("RED_SSH_LLAVE", "~/.ssh/id_ed25519_red"))


def _ssh_cmd(a, verbo, comando_libre=None):
    """Solo se piden verbos fijos (claude-ping, carga-nodo) con la llave de automatización restringida.
    Sin esa llave no se usa el SSH libre: se aborta."""
    if not os.path.isfile(LLAVE_AUT):
        sys.exit(f"Falta la llave de automatización {LLAVE_AUT}: no se mide el nodo remoto (no se usa el SSH libre).")
    return ["ssh", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-i", LLAVE_AUT, a.ssh_gpu, verbo]


IAS = {
    "ollama": ia_ollama,
    "lmstudio": ia_lmstudio,
    "claude_local": ia_claude(lambda a: [a.claude_bin, "-p", PROMPT]),
    "claude_remoto": ia_claude(lambda a: _ssh_cmd(a, "claude-ping", f'{a.claude_remoto_bin} -p "{PROMPT}"')),
}


def una(nombre, a, salida):
    try:
        salida[nombre] = IAS[nombre](a)
    except Exception as e:
        salida[nombre] = (None, None, str(e)[:80])


def ronda(nombres, a, paralelo):
    res = {}
    if paralelo:
        hilos = [threading.Thread(target=una, args=(n, a, res)) for n in nombres]
        [h.start() for h in hilos]; [h.join() for h in hilos]
    else:
        for n in nombres:
            una(n, a, res)
    return res


def muestrear_local(cola, parar):
    while not parar.is_set():
        carga = float(open("/proc/loadavg").read().split()[0])
        mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
        cola.append((carga, (mem["MemAvailable"] // 1024), (mem["SwapTotal"] - mem["SwapFree"]) // 1024))
        time.sleep(1)


def muestrear_remoto(a, cola, parar):
    cmd = ("cat /proc/loadavg | cut -d' ' -f1; "
           "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits 2>/dev/null || echo '- -'")
    while not parar.is_set():
        try:
            o = subprocess.run(_ssh_cmd(a, "carga-nodo", cmd), capture_output=True, text=True, timeout=15).stdout.split()
            cola.append((float(o[0]), o[1].strip(",") , o[2] if len(o) > 2 else "-"))
        except Exception:
            pass
        time.sleep(2)


def med(v):
    v = [x for x in v if x is not None]
    return round(statistics.median(v), 2) if v else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ollama"); p.add_argument("--modelo-ollama")
    p.add_argument("--lmstudio"); p.add_argument("--modelo-lm")
    p.add_argument("--ssh-gpu", help="alias SSH del equipo con GPU")
    p.add_argument("--claude-bin", default="claude")
    p.add_argument("--claude-remoto-bin", default="~/.local/bin/claude", help="ruta completa: SSH no carga el PATH interactivo")
    p.add_argument("--repeticiones", type=int, default=2)
    p.add_argument("--tokens", type=int, default=128); p.add_argument("--tokens-lm", type=int, default=512)
    p.add_argument("--timeout", type=int, default=240)
    p.add_argument("--sin-claude", action="store_true", help="omite los dos Claude (no gasta tokens)")
    p.add_argument("--salida", default="resultados.json")
    a = p.parse_args()

    activos = [n for n, ok in [("ollama", a.ollama), ("lmstudio", a.lmstudio),
                               ("claude_local", not a.sin_claude), ("claude_remoto", a.ssh_gpu and not a.sin_claude)] if ok]
    # calentamiento: carga los modelos para no medir la primera carga
    ronda([n for n in activos if n in ("ollama", "lmstudio")], a, False)

    datos = {n: {"sec": [], "par": [], "tps_sec": [], "tps_par": [], "err": []} for n in activos}
    for _ in range(a.repeticiones):
        for n, v in ronda(activos, a, False).items():
            (datos[n]["sec"].append(v[0]), datos[n]["tps_sec"].append(v[1])) if v[0] else datos[n]["err"].append(v[2])

    loc, rem, parar = [], [], threading.Event()
    hilos = [threading.Thread(target=muestrear_local, args=(loc, parar))]
    if a.ssh_gpu:
        hilos.append(threading.Thread(target=muestrear_remoto, args=(a, rem, parar)))
    [h.start() for h in hilos]
    for _ in range(a.repeticiones):
        for n, v in ronda(activos, a, True).items():
            (datos[n]["par"].append(v[0]), datos[n]["tps_par"].append(v[1])) if v[0] else datos[n]["err"].append(v[2])
    parar.set(); [h.join() for h in hilos]

    filas = []
    for n in activos:
        s, q = med(datos[n]["sec"]), med(datos[n]["par"])
        filas.append({"ia": n, "seg_solo": s, "seg_paralelo": q,
                      "factor": round(q / s, 2) if s and q else None,
                      "tps_solo": med(datos[n]["tps_sec"]), "tps_paralelo": med(datos[n]["tps_par"]),
                      "errores": datos[n]["err"][:2]})
    resumen = {"local": {"carga_max": max((x[0] for x in loc), default=None),
                         "ram_libre_min_mb": min((x[1] for x in loc), default=None),
                         "swap_max_mb": max((x[2] for x in loc), default=None)},
               "remoto": {"carga_max": max((x[0] for x in rem), default=None),
                          "gpu_util_max": max((float(x[1]) for x in rem if x[1].replace('.','').isdigit()), default=None)}}
    json.dump({"filas": filas, "equipos": resumen}, open(a.salida, "w"), indent=2)

    print(f"{'IA':<14}{'solo (s)':>10}{'paralelo (s)':>14}{'factor':>8}{'tok/s solo':>12}{'tok/s par.':>12}")
    for f in filas:
        print(f"{f['ia']:<14}{str(f['seg_solo']):>10}{str(f['seg_paralelo']):>14}{str(f['factor']):>8}"
              f"{str(f['tps_solo']):>12}{str(f['tps_paralelo']):>12}")
        if f["errores"]:
            print("   errores:", f["errores"])
    print("\nEquipos durante la prueba en paralelo:", json.dumps(resumen))


if __name__ == "__main__":
    main()
