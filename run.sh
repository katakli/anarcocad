#!/bin/sh
# Dosya yollarını önce mutlak yap (aşağıda uygulama klasörüne geçiliyor), sonra başlat.
here="$(cd "$(dirname "$0")" && pwd)"
for a in "$@"; do
  case "$a" in /*) ;; *) a="$PWD/$a" ;; esac
  set -- "$@" "$a"; shift
done
cd "$here" && exec ./venv/bin/python -m cadapp "$@"
