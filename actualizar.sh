#!/usr/bin/env bash
# Actualiza Backlog Infinito en el servidor: código, imagen del servidor y versión web.
# Uso:  ./actualizar.sh
# La web se descarga de la Release "ultima" de GitHub. Como el repo es privado, necesita un token
# de GitHub con permiso de lectura (el mismo con el que clonaste) en el fichero .github-token
# (una sola línea) o en la variable GH_TOKEN.
set -euo pipefail
cd "$(dirname "$0")"

REPO="b4nerj3e-eng/backlog-infinito-app"
TOKEN="${GH_TOKEN:-$(tr -d ' \r\n' < .github-token 2>/dev/null || true)}"

# El mismo acceso que usa git para el pull (si lo tiene guardado), como alternativa al fichero.
git_token() {
  printf 'protocol=https\nhost=github.com\npath=%s.git\n\n' "$REPO" \
    | GIT_TERMINAL_PROMPT=0 git credential fill 2>/dev/null | sed -n 's/^password=//p'
}

release_code() {
  curl -sS -o /tmp/bi-release.json -w '%{http_code}' -H "Authorization: Bearer $1" \
    "https://api.github.com/repos/$REPO/releases/tags/ultima"
}

echo "==> Bajando el código"
git pull --ff-only

echo "==> Construyendo la imagen del servidor"
podman build -t localhost/backlog-infinito:latest ./server

fetch_web() {
echo "==> Descargando la versión web"
api="https://api.github.com/repos/$REPO"
code="000"
[ -n "$TOKEN" ] && code="$(release_code "$TOKEN")"
if [ "$code" != "200" ]; then
  GT="$(git_token || true)"
  if [ -n "$GT" ] && [ "$GT" != "$TOKEN" ]; then
    c2="$(release_code "$GT")"
    if [ "$c2" = "200" ]; then TOKEN="$GT"; code=200; echo "  (uso el acceso guardado de git)"; fi
  fi
fi
if [ "$code" != "200" ] && [ -t 0 ]; then
  # Último intento: pedirlo aquí (lo mismo que pegas cuando git pide la contraseña) y guardarlo.
  read -rsp "  Pega el token de GitHub (no se verá al escribir) o pulsa Intro para saltar: " typed; echo
  typed="$(printf '%s' "$typed" | tr -d ' \r\n')"
  if [ -n "$typed" ]; then
    c3="$(release_code "$typed")"
    if [ "$c3" = "200" ]; then
      TOKEN="$typed"; code=200
      ( umask 077; printf '%s' "$typed" > .github-token )
      echo "  Token correcto: guardado en .github-token para la próxima vez."
    else
      code="$c3"
    fi
  fi
fi
if [ -n "$TOKEN" ] || [ "$code" = "200" ]; then
  if [ "$code" != "200" ]; then
    echo "  GitHub ha respondido $code al pedir la web."
    [ "$code" = "401" ] && echo "  El token de .github-token no es válido o ha caducado: crea otro y vuelve a guardarlo."
    [ "$code" = "404" ] && echo "  El token no tiene acceso al repo: dale permiso Contents (lectura) sobre backlog-infinito-app."
    echo "  Sigo sin actualizar la web."
    return 0
  fi
  asset_id="$(python3 -c 'import json,sys; print(next(a["id"] for a in json.load(open(sys.argv[1]))["assets"] if a["name"].endswith("-web.zip")))' /tmp/bi-release.json)"
  rm -f /tmp/bi-release.json
  tmp="$(mktemp -d)"
  curl -fsSL -H "Authorization: Bearer $TOKEN" -H "Accept: application/octet-stream" \
    "$api/releases/assets/$asset_id" -o "$tmp/web.zip"
  rm -rf data/web.nueva && mkdir -p data/web.nueva
  python3 -c 'import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$tmp/web.zip" data/web.nueva
  rm -rf data/web.vieja; [ -d data/web ] && mv data/web data/web.vieja
  mv data/web.nueva data/web && rm -rf data/web.vieja "$tmp"
else
  echo "  (Sin token de GitHub: no actualizo la web. Pon el token en $(pwd)/.github-token)"
fi
}
fetch_web

echo "==> Reiniciando"
systemctl --user restart backlog-infinito
for i in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8787/health >/dev/null 2>&1; then echo "  listo"; exit 0; fi
  sleep 1
done
echo "  El servidor no responde todavía. Mira: journalctl --user -u backlog-infinito -n 30"
