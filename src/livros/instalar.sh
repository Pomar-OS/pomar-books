#!/usr/bin/env bash
# Livros do Pomar OS (biblioteca e leitor de EPUB e PDF). Idempotente.
#   /usr/local/bin/macbook-livros                                   o app
#   /usr/local/share/pomar/livros/livrosdoc.py                      o motor (EPUB, PDF, paginação, biblioteca)
#   /usr/local/share/applications/macbook-livros.desktop            EPUB e PDF; padrão só do EPUB (PDF fica na Pré-Visualização)
#   /usr/local/share/icons/hicolor/scalable/apps/macbook-livros.svg o ícone (desenho próprio)
# Motor do PDF: python3-poppler-qt5 (o mesmo da Pré-Visualização). Os livros de cada usuário ficam em
# ~/.local/share/pomar/livros (não são apagados ao remover).
# Uso (root): instalar.sh [usuário] | instalar.sh --remover [usuário]
. "$(cd "$(dirname "$0")/../.." && pwd)/lib.sh"
E=$ARQ/livros
LIB=/usr/local/share/pomar/livros
APPS=/usr/local/share/applications
ICO=/usr/local/share/icons/hicolor/scalable/apps
REMOVER=0
[ "${1:-}" = --remover ] && { REMOVER=1; shift; }
if [ -n "${1:-}" ]; then
  DESKTOP_USER=$1; UHOME=$(getent passwd "$DESKTOP_USER" | cut -d: -f6 || true)
  [ -n "$UHOME" ] || erro "usuário '$DESKTOP_USER' não existe"
fi
padrao(){ local app=$1 m; shift
  for m in "$@"; do como_user kwriteconfig5 --file mimeapps.list --group 'Default Applications' --key "$m" "$app" || true; done; }

if [ $REMOVER = 1 ]; then
  rm -rf "$LIB" /usr/local/bin/macbook-livros "$APPS/macbook-livros.desktop" "$ICO/macbook-livros.svg"
  if [ "$(como_user xdg-mime query default application/epub+zip 2>/dev/null)" = macbook-livros.desktop ]; then
    como_user kwriteconfig5 --file mimeapps.list --group 'Default Applications' --key application/epub+zip --delete || true
  fi
  update-desktop-database -q "$APPS" || true
  echo "livros: removido (os livros dos usuários ficam em ~/.local/share/pomar/livros)"; exit 0
fi

dpkg -s python3-poppler-qt5 >/dev/null 2>&1 || apt_i python3-poppler-qt5 \
  || aviso "Livros: sem python3-poppler-qt5, só EPUB (PDFs não entram na biblioteca)"
install -Dm644 "$E/livrosdoc.py" "$LIB/livrosdoc.py"
install -Dm755 "$E/livros.py" /usr/local/bin/macbook-livros
install -Dm644 "$E/macbook-livros.desktop" "$APPS/macbook-livros.desktop"
install -Dm644 "$E/macbook-livros.svg" "$ICO/macbook-livros.svg"
python3 -m py_compile "$LIB/livrosdoc.py" /usr/local/bin/macbook-livros
rm -rf /usr/local/bin/__pycache__
padrao macbook-livros.desktop application/epub+zip     # PDF continua com a Pré-Visualização
gtk-update-icon-cache -q /usr/local/share/icons/hicolor 2>/dev/null || true
update-desktop-database -q "$APPS" || true
echo "livros: instalado"
