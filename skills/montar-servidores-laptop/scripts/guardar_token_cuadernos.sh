#!/bin/bash
# Creado por Jorge Pozo Escobar, CuantIA Ingeniería SpA + Claude (Anthropic). Ver AUTORIA.md.
# SPDX-License-Identifier: Apache-2.0
# Guarda CIFRADO el token de larga duración que usará el Claude de los cuadernos (no el del usuario).
# Antes: en este equipo, `claude setup-token` y copia el token que muestra. Este script lo pide sin mostrarlo,
# lo cifra con AES-256 (clave aleatoria en un archivo aparte, 600) y no lo escribe en claro en ningún sitio.
set -euo pipefail
D="$HOME/.config/red-claude"; mkdir -p "$D"; umask 077
[ -f "$D/cuadernos.key" ] || openssl rand -base64 48 > "$D/cuadernos.key"
read -rsp "Pega el token (no se muestra) y Enter: " T; echo
[ "${#T}" -ge 20 ] || { echo "Token demasiado corto: no se guardó nada."; exit 1; }
printf %s "$T" | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass "file:$D/cuadernos.key" -out "$D/cuadernos.token.enc"
unset T; chmod 600 "$D/cuadernos.key" "$D/cuadernos.token.enc"
echo "Guardado: $D/cuadernos.token.enc (cifrado) y $D/cuadernos.key (clave, 600)."
echo "Copia la clave fuera del equipo si quieres poder restaurar; sin ella el token no se descifra."
