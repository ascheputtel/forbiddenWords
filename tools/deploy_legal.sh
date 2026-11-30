#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

mode=${1:---dry-run}
case "$mode" in
  --check|--dry-run|--apply) ;;
  *) echo "Aufruf: $0 [--check|--dry-run|--apply]" >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ]; then
  echo "Aufruf: $0 [--check|--dry-run|--apply]" >&2
  exit 2
fi

set -- web/impressum.html web/datenschutz.html web/support.html web/legal.css
for lang in en fr es it; do
  set -- "$@" "web/impressum-$lang.html" "web/datenschutz-$lang.html" "web/support-$lang.html"
done
for file do
  if [ ! -s "$file" ]; then
    echo "Datei fehlt oder ist leer: $file" >&2
    exit 1
  fi
done
if grep -lE '\{\{[A-Z_]+\}\}' "$@"; then
  echo "Bitte vor dem Deployment alle Platzhalter ausfüllen." >&2
  exit 1
fi
if [ "$mode" = --check ]; then
  printf '%s\n' "$@"
  exit 0
fi

config=${DEPLOY_ENV:-store/deploy.env}
if [ ! -f "$config" ]; then
  echo "SSH-Konfiguration fehlt: $config (siehe store/deploy.env.example)." >&2
  exit 1
fi
case "$config" in /*) ;; *) config=./$config ;; esac
. "$config"

: "${TARGET:?TARGET fehlt in der SSH-Konfiguration}"
: "${DIR:?DIR fehlt in der SSH-Konfiguration}"
PORT=${PORT:-222}
DIR=${DIR%/}
case "$TARGET" in
  -*|*[!a-zA-Z0-9@_.-]*) echo "Ungültiges SSH-Ziel." >&2; exit 1 ;;
esac
case "$PORT" in
  *[!0-9]*) echo "Ungültiger SSH-Port." >&2; exit 1 ;;
esac
case "$DIR" in
  *..*|*/./*|*//*|*[!a-zA-Z0-9_/.-]*) echo "Ungültiger Zielordner." >&2; exit 1 ;;
  public_html/nogo|public_html/*/nogo) ;;
  *) echo "Das Ziel muss ein NoGo-Ordner unter public_html sein." >&2; exit 1 ;;
esac

# openrsync auf macOS übernimmt die Rechte der Quelldateien.
staging=$(mktemp -d "${TMPDIR:-/tmp}/nogo-legal.XXXXXX")
trap 'rm -rf "$staging"' 0
trap 'exit 1' HUP INT TERM
install -m 644 "$@" "$staging/"
set -- -avz
if [ "$mode" = --dry-run ]; then
  set -- "$@" --dry-run
fi
rsync "$@" -e "ssh -p $PORT -o BatchMode=yes -o StrictHostKeyChecking=yes" \
  "$staging/"*.html "$staging/legal.css" "$TARGET:$DIR/"
