#!/bin/zsh
cd -- "${0:A:h}"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 bulunamadı. https://www.python.org/downloads/ adresinden Python 3.11 veya 3.12 yükleyin."
  read -r "?Kapatmak için Enter..."
  exit 1
fi
python3 bootstrap.py "$@"
read -r "?Kapatmak için Enter..."
