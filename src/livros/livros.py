#!/usr/bin/env python3
"""Livros: biblioteca e leitor de EPUB e PDF do Pomar OS, no jeito de um leitor de livros do macOS.

- Biblioteca: barra lateral (Lendo Agora, Biblioteca, Quero Ler, Concluídos, Livros, PDFs e as suas coleções),
  grade de capas com o progresso embaixo, ordenar por recentes, título ou autor, buscar (⌘F). Adicionar por
  Arquivo ▸ Adicionar à Biblioteca (⇧⌘A), arrastando arquivos ou pelo "Abrir com" do app Arquivos. Remover manda a cópia
  para a Lixeira (com pergunta).
- Leitor: páginas de verdade (duas lado a lado em janela larga), temas Original, Sépia, Cinza e Noite, fonte e
  tamanho no botão "Aa" (⌘+ / ⌘-), índice (⇧⌘T), régua de páginas embaixo, marcadores (⌘D), destaques em cores com
  notas, painel "Notas e Destaques", buscar no livro (⌘F); lembra a página de cada livro. Setas e o trackpad
  viram as páginas.
- O motor (EPUB, PDF, paginação, índice da biblioteca) está em livrosdoc.py.
"""
import json
import os
import sys
import time
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, '/usr/local/share/pomar/livros', os.path.join(AQUI, '..', 'comum')):
    if _p not in sys.path and os.path.isdir(_p):
        sys.path.append(_p)
import livrosdoc as D  # noqa: E402
try:
    import macmenu
except ImportError:
    macmenu = None
try:
    import marca
except ImportError:
    marca = None

from PyQt5.QtCore import (QEvent, QFileSystemWatcher, QMimeData, QPoint, QPointF, QRect, QRectF, QSize,  # noqa
                          QSizeF, QTimer, QUrl, Qt, pyqtSignal)
from PyQt5.QtGui import (QBrush, QColor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QIcon, QImage,  # noqa
                         QKeySequence, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF,
                         QTextCharFormat)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PyQt5.QtWidgets import (QAbstractItemView, QAction, QActionGroup, QApplication, QFileDialog, QFrame,  # noqa
                             QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                             QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSlider,
                             QStyledItemDelegate, QStyle, QToolButton, QVBoxLayout, QWidget)

__version__ = '1.0.0'
APP_ID = 'macbook-livros'
LARANJA = QColor('#ff9500')
CFG_DIR = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
APARENCIA = os.path.join(CFG_DIR, 'macbook-aparencia')
CONFIG = os.path.join(CFG_DIR, 'macbook-livros.json')
MIME_LIVROS = 'application/x-pomar-livros'

# Temas de leitura: fundo, texto, texto fraco, links, a barra de cima
TEMAS = {
    'original': dict(nome='Original', fundo='#ffffff', texto='#1d1d1f', sub='#86868b', link='#0a66d8',
                     barra='#f6f6f6', linha='#e3e3e6', escuro=False),
    'sepia': dict(nome='Sépia', fundo='#f8f1e3', texto='#4f3824', sub='#9c8a72', link='#8a5a1c',
                  barra='#efe6d3', linha='#e2d6bd', escuro=False),
    'cinza': dict(nome='Cinza', fundo='#4a4a4d', texto='#dedee0', sub='#a4a4a8', link='#8fc2ff',
                  barra='#424245', linha='#5a5a5e', escuro=True),
    'noite': dict(nome='Noite', fundo='#141414', texto='#c8c8ca', sub='#7b7b80', link='#68a8ff',
                  barra='#1e1e1f', linha='#2e2e30', escuro=True),
}
ORDEM_TEMAS = ['original', 'sepia', 'cinza', 'noite']
# Cores de destaque: (chave, nome, cor no claro, cor no escuro)
DESTAQUES = [('amarelo', 'Amarelo', '#ffe14d', '#8a7414'), ('verde', 'Verde', '#a8e27c', '#3f6b2a'),
             ('azul', 'Azul', '#9fcdff', '#2c5a8a'), ('rosa', 'Rosa', '#ffa3c4', '#8a3456'),
             ('roxo', 'Roxo', '#d5b0ff', '#5b3a8a'), ('sublinhado', 'Sublinhado', '#ff3b30', '#ff6961')]
TAMANHOS = [13, 15, 17, 19, 21, 24, 27, 31, 36, 42]
TAM_PADRAO = 3
# Fontes oferecidas no "Aa" (rótulo, famílias em ordem de preferência); só aparecem as instaladas
FONTES = [('Original', ['']), ('Palatino', ['Palatino Linotype', 'Palatino', 'P052', 'TeX Gyre Pagella']),
          ('Charter', ['Charter', 'Bitstream Charter', 'Charis SIL']), ('Georgia', ['Georgia', 'Gelasio']),
          ('Century', ['Century Schoolbook', 'C059', 'TeX Gyre Schola']),
          ('Times', ['Times New Roman', 'Liberation Serif', 'Nimbus Roman', 'Tinos']),
          ('Bookman', ['URW Bookman', 'Bookman Old Style', 'TeX Gyre Bonum']),
          ('Inter', ['Inter', 'SF Pro Text']), ('Ubuntu', ['Ubuntu'])]
VISTAS = [('lendo', 'Lendo Agora', 'lendo'), ('biblioteca', 'Biblioteca', 'biblioteca'),
          (None, 'Coleções', None), ('quero', 'Quero Ler', 'quero'), ('concluidos', 'Concluídos', 'concluido'),
          ('livros', 'Livros', 'livro'), ('pdfs', 'PDFs', 'pdf')]
ORDENS = [('recentes', 'Recentes'), ('titulo', 'Título'), ('autor', 'Autor')]
MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
JANELAS = {}


def nome_app():
    return marca.nome('livros', 'Livros') if marca else 'Livros'


def servidor():
    return os.environ.get('MACBOOK_LIVROS_SERVIDOR') or f'{APP_ID}-{os.getuid()}'


def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(APARENCIA) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        app = QApplication.instance()
        return bool(app) and app.palette().color(QPalette.Window).lightness() < 128


def cores():
    if tema_escuro():
        c = dict(fundo='#1e1e1e', lateral='#2a292c', texto='#f2f2f4', sub='#98989d', fraco='#5c5c60',
                 linha='#38383a', sel='#46464a', campo='#3a393c', barra='#262628', sombra='#000000')
    else:
        c = dict(fundo='#ffffff', lateral='#ecebee', texto='#1c1c1e', sub='#86868b', fraco='#c7c7cc',
                 linha='#e2e2e6', sel='#d9d8dc', campo='#e3e2e6', barra='#f6f6f7', sombra='#000000')
    return {k: QColor(v) for k, v in c.items()}


def css(c):
    c = QColor(c)
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})'


def paleta():
    c = cores()
    p = QPalette()
    for papel, k in ((QPalette.Window, 'fundo'), (QPalette.Base, 'fundo'), (QPalette.AlternateBase, 'lateral'),
                     (QPalette.Button, 'campo'), (QPalette.ToolTipBase, 'barra')):
        p.setColor(papel, c[k])
    for papel in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.ToolTipText):
        p.setColor(papel, c['texto'])
    p.setColor(QPalette.PlaceholderText, c['sub'])
    p.setColor(QPalette.Highlight, QColor('#0a84ff'))
    p.setColor(QPalette.HighlightedText, QColor('#ffffff'))
    return p


def fonte(px, peso=QFont.Normal, familia=None):
    f = QFont(familia) if familia else QFont()
    f.setPixelSize(int(px))
    f.setWeight(peso)
    return f


def fonte_serifa(px, peso=QFont.Normal):
    for fam in ('P052', 'Palatino', 'C059', 'Liberation Serif', 'DejaVu Serif'):
        if fam in QFontDatabase().families():
            return fonte(px, peso, fam)
    f = fonte(px, peso)
    f.setStyleHint(QFont.Serif)
    return f


def fontes_disponiveis():
    fams = set(QFontDatabase().families())
    out = []
    for rot, cands in FONTES:
        for c in cands:
            if c == '' or c in fams:
                out.append((rot, c))
                break
    return out


def ler_cfg():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_cfg(d):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(CONFIG + '.tmp', CONFIG)
    except OSError:
        pass


CFG = {}


def cfg():
    if not CFG:
        CFG.update(ler_cfg() or {'_': 1})
    return CFG


def mudar_cfg(**k):
    cfg().update(k)
    gravar_cfg(CFG)


def tema_efetivo(chave=None):
    """O tema Original acompanha o modo escuro do sistema (vira Noite), como o "Combinar com o sistema" do Mac."""
    chave = chave or cfg().get('tema', 'original')
    if chave not in TEMAS:
        chave = 'original'
    if chave == 'original' and tema_escuro():
        return 'noite'
    return chave


def cor_destaque(chave, escuro):
    for k, _, claro, esc in DESTAQUES:
        if k == chave:
            return QColor(esc if escuro else claro)
    return QColor('#ffe14d')


def data_curta(ts):
    if not ts:
        return ''
    d = datetime.fromtimestamp(ts)
    return f'{d.day} de {MESES[d.month - 1]}. de {d.year}'


# ---------------------------------------------------------------- símbolos (desenho próprio)

def glifo(p, nome, r, cor, larg=1.5):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    cor = QColor(cor)
    k = r.width() / 18
    pen = QPen(cor, larg * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    P = lambda a, b: QPointF(x + a * w, y + b * h)          # noqa: E731
    R = lambda a, b, c, d: QRectF(x + a * w, y + b * h, c * w, d * h)  # noqa: E731
    if nome == 'lendo':            # livro aberto
        for lado in (-1, 1):
            c = QPainterPath(P(0.5, 0.28))
            c.cubicTo(P(0.5 - lado * 0.12, 0.2), P(0.5 - lado * 0.3, 0.2), P(0.5 - lado * 0.4, 0.24))
            c.lineTo(P(0.5 - lado * 0.4, 0.78))
            c.cubicTo(P(0.5 - lado * 0.3, 0.74), P(0.5 - lado * 0.12, 0.74), P(0.5, 0.82))
            p.drawPath(c)
        p.drawLine(P(0.5, 0.28), P(0.5, 0.82))
    elif nome == 'biblioteca':     # livros em pé
        p.drawRoundedRect(R(0.14, 0.18, 0.16, 0.66), 0.03 * w, 0.03 * w)
        p.drawRoundedRect(R(0.36, 0.18, 0.16, 0.66), 0.03 * w, 0.03 * w)
        t = QPainterPath(P(0.6, 0.26))
        t.lineTo(P(0.74, 0.22))
        t.lineTo(P(0.9, 0.8))
        t.lineTo(P(0.76, 0.84))
        t.closeSubpath()
        p.drawPath(t)
    elif nome == 'quero':          # círculo com seta para baixo à direita (quero ler)
        p.drawEllipse(R(0.14, 0.14, 0.72, 0.72))
        p.drawLine(P(0.5, 0.32), P(0.5, 0.5))
        p.drawLine(P(0.5, 0.5), P(0.64, 0.6))
    elif nome == 'concluido':
        p.drawEllipse(R(0.14, 0.14, 0.72, 0.72))
        p.drawPolyline(QPolygonF([P(0.34, 0.52), P(0.46, 0.63), P(0.67, 0.38)]))
    elif nome == 'livro':
        p.drawRoundedRect(R(0.22, 0.12, 0.58, 0.76), 0.06 * w, 0.06 * w)
        p.drawLine(P(0.32, 0.12), P(0.32, 0.88))
        p.drawLine(P(0.44, 0.32), P(0.7, 0.32))
    elif nome == 'pdf':
        c = QPainterPath(P(0.24, 0.1))
        c.lineTo(P(0.58, 0.1))
        c.lineTo(P(0.78, 0.3))
        c.lineTo(P(0.78, 0.9))
        c.lineTo(P(0.24, 0.9))
        c.closeSubpath()
        p.drawPath(c)
        p.drawPolyline(QPolygonF([P(0.58, 0.1), P(0.58, 0.3), P(0.78, 0.3)]))
        for yy in (0.5, 0.64, 0.78):
            p.drawLine(P(0.36, yy), P(0.66, yy))
    elif nome == 'colecao':
        for yy in (0.28, 0.5, 0.72):
            p.drawLine(P(0.36, yy), P(0.84, yy))
            p.save()
            p.setBrush(cor)
            p.drawEllipse(P(0.18, yy), 0.035 * w, 0.035 * w)
            p.restore()
    elif nome == 'mais':
        p.drawLine(P(0.5, 0.2), P(0.5, 0.8))
        p.drawLine(P(0.2, 0.5), P(0.8, 0.5))
    elif nome == 'busca':
        p.drawEllipse(R(0.16, 0.16, 0.5, 0.5))
        p.drawLine(P(0.6, 0.6), P(0.84, 0.84))
    elif nome == 'indice':
        for yy in (0.27, 0.5, 0.73):
            p.drawLine(P(0.36, yy), P(0.86, yy))
            p.save()
            p.setBrush(cor)
            p.drawEllipse(P(0.17, yy), 0.04 * w, 0.04 * w)
            p.restore()
    elif nome == 'notas':           # balão de nota
        p.drawRoundedRect(R(0.12, 0.14, 0.76, 0.58), 0.14 * w, 0.14 * w)
        p.drawPolyline(QPolygonF([P(0.32, 0.72), P(0.3, 0.88), P(0.48, 0.72)]))
        p.drawLine(P(0.28, 0.36), P(0.72, 0.36))
        p.drawLine(P(0.28, 0.52), P(0.58, 0.52))
    elif nome in ('marcador', 'marcador-cheio'):
        c = QPainterPath(P(0.28, 0.1))
        c.lineTo(P(0.72, 0.1))
        c.lineTo(P(0.72, 0.9))
        c.lineTo(P(0.5, 0.72))
        c.lineTo(P(0.28, 0.9))
        c.closeSubpath()
        if nome == 'marcador-cheio':
            p.setBrush(cor)
        p.drawPath(c)
    elif nome == 'Aa':
        p.setPen(cor)
        p.setFont(fonte(h * 0.66, QFont.Medium))
        p.drawText(r, Qt.AlignCenter, 'Aa')
    elif nome == 'voltar':
        p.drawPolyline(QPolygonF([P(0.62, 0.2), P(0.34, 0.5), P(0.62, 0.8)]))
    elif nome == 'lateral':
        p.drawRoundedRect(R(0.08, 0.2, 0.84, 0.62), 0.12 * w, 0.12 * w)
        p.drawLine(P(0.38, 0.2), P(0.38, 0.82))
    elif nome == 'reticencias':
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        for xx in (0.25, 0.5, 0.75):
            p.drawEllipse(P(xx, 0.5), 0.065 * w, 0.065 * w)
    elif nome == 'grade':
        for a in (0.14, 0.54):
            for b in (0.14, 0.54):
                p.drawRoundedRect(R(a, b, 0.32, 0.32), 0.06 * w, 0.06 * w)
    elif nome == 'nota':            # quadradinho de nota
        p.setBrush(cor)
        p.drawRoundedRect(R(0.16, 0.16, 0.68, 0.68), 0.1 * w, 0.1 * w)
    elif nome == 'tela-cheia':
        p.drawPolyline(QPolygonF([P(0.2, 0.42), P(0.2, 0.2), P(0.42, 0.2)]))
        p.drawPolyline(QPolygonF([P(0.58, 0.8), P(0.8, 0.8), P(0.8, 0.58)]))
    p.restore()


def simbolo(nome, cor, tam=18):
    px = QPixmap(tam * 2, tam * 2)
    px.setDevicePixelRatio(2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    glifo(p, nome, QRectF(0, 0, tam, tam), cor)
    p.end()
    return QIcon(px)


class Botao(QToolButton):
    def __init__(self, nome, dica, f=None, cor=None):
        super().__init__()
        self.nome, self.cor = nome, cor
        self.setToolTip(dica)
        self.setAutoRaise(True)
        self.setIconSize(QSize(18, 18))
        self.setFixedSize(34, 30)
        self.setFocusPolicy(Qt.NoFocus)
        if f:
            self.clicked.connect(f)
        self.pintar()

    def pintar(self, cor=None, nome=None):
        if cor is not None:
            self.cor = cor
        if nome:
            self.nome = nome
        self.setIcon(simbolo(self.nome, self.cor or cores()['sub'], 18))


# ---------------------------------------------------------------- popover (a "bolha" do macOS)

class Popover(QFrame):
    fechou = pyqtSignal()

    def __init__(self, pai, fundo=None, borda=None, raio=12):
        super().__init__(pai, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.fundo = QColor(fundo or ('#2c2c2e' if tema_escuro() else '#fbfbfd'))
        self.borda = QColor(borda or (QColor(255, 255, 255, 40) if self.fundo.lightness() < 128 else QColor(0, 0, 0, 38)))
        self.raio = raio
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(12, 12, 12, 12)
        self.lay.setSpacing(8)

    def escuro(self):
        return self.fundo.lightness() < 128

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        for k in range(3, 0, -1):          # sombra curta e macia
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 10 * (4 - k)))
            p.drawRoundedRect(r.adjusted(-k + 1, -k + 2, k - 1, k), self.raio + k, self.raio + k)
        p.setBrush(self.fundo)
        p.setPen(QPen(self.borda, 1))
        p.drawRoundedRect(r, self.raio, self.raio)

    def abrir(self, ancora):
        """Abre embaixo do widget (ou do QRect global), centrado, sem sair da tela."""
        self.adjustSize()
        if isinstance(ancora, QWidget):
            g = QRect(ancora.mapToGlobal(QPoint(0, 0)), ancora.size())
        else:
            g = QRect(ancora)
        x = g.center().x() - self.width() // 2
        y = g.bottom() + 6
        tela = QApplication.screenAt(g.center()) or QApplication.primaryScreen()
        a = tela.availableGeometry()
        if y + self.height() > a.bottom():
            y = max(a.top(), g.top() - self.height() - 6)
        x = max(a.left() + 4, min(x, a.right() - self.width() - 4))
        self.move(x, y)
        self.show()
        self.raise_()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.fechou.emit()


# ---------------------------------------------------------------- biblioteca

class DelegadoLateral(QStyledItemDelegate):
    def __init__(self, lista):
        super().__init__(lista)
        self.lista = lista

    def sizeHint(self, op, ix):
        tipo = ix.data(Qt.UserRole + 1)
        return QSize(200, 30 if tipo == 'titulo' else 30)

    def paint(self, p, op, ix):
        c = cores()
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(op.rect)
        tipo = ix.data(Qt.UserRole + 1)
        if tipo == 'titulo':
            p.setPen(c['sub'])
            p.setFont(fonte(11, QFont.DemiBold))
            p.drawText(r.adjusted(18, 8, -8, 0), Qt.AlignLeft | Qt.AlignVCenter, ix.data(Qt.DisplayRole))
            p.restore()
            return
        sel = op.state & QStyle.State_Selected
        alvo = self.lista.alvo_soltar == ix.row()
        if sel or alvo:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LARANJA.red(), LARANJA.green(), LARANJA.blue(), 70) if alvo else c['sel'])
            p.drawRoundedRect(r.adjusted(10, 1, -10, -1), 6, 6)
        ic = ix.data(Qt.UserRole + 2)
        if ic:
            glifo(p, ic, QRectF(r.x() + 20, r.center().y() - 8, 16, 16), LARANJA if tipo != 'nova' else c['sub'])
        p.setPen(c['texto'] if tipo != 'nova' else c['sub'])
        p.setFont(fonte(13))
        fm = QFontMetrics(p.font())
        p.drawText(r.adjusted(44, 0, -40, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(ix.data(Qt.DisplayRole), Qt.ElideRight, int(r.width() - 86)))
        n = ix.data(Qt.UserRole + 3)
        if n:
            p.setPen(c['sub'])
            p.setFont(fonte(12))
            p.drawText(r.adjusted(0, 0, -20, 0), Qt.AlignRight | Qt.AlignVCenter, str(n))
        p.restore()


class ListaLateral(QListWidget):
    soltou_livros = pyqtSignal(str, list)     # coleção, ids
    soltou_arquivos = pyqtSignal(str, list)   # vista, caminhos

    def __init__(self):
        super().__init__()
        self.alvo_soltar = -1
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setFrameShape(QFrame.NoFrame)
        self.setItemDelegate(DelegadoLateral(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def _alvo(self, pos):
        it = self.itemAt(pos)
        return it if it is not None and str(it.data(Qt.UserRole) or '').startswith(('col:', 'biblioteca')) else None

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME_LIVROS) or e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        it = self._alvo(e.pos())
        livros = e.mimeData().hasFormat(MIME_LIVROS)
        ok = it is not None and (not livros or str(it.data(Qt.UserRole)).startswith('col:'))
        n = self.row(it) if ok else -1
        if n != self.alvo_soltar:
            self.alvo_soltar = n
            self.viewport().update()
        e.setAccepted(ok or (not livros and e.mimeData().hasUrls()))

    def dragLeaveEvent(self, e):
        self.alvo_soltar = -1
        self.viewport().update()

    def dropEvent(self, e):
        it = self._alvo(e.pos())
        self.alvo_soltar = -1
        self.viewport().update()
        md = e.mimeData()
        if md.hasFormat(MIME_LIVROS):
            if it is not None and str(it.data(Qt.UserRole)).startswith('col:'):
                ids = bytes(md.data(MIME_LIVROS)).decode().split()
                self.soltou_livros.emit(str(it.data(Qt.UserRole))[4:], ids)
                e.acceptProposedAction()
            return
        if md.hasUrls():
            cs = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            self.soltou_arquivos.emit(str(it.data(Qt.UserRole)) if it is not None else 'biblioteca', cs)
            e.acceptProposedAction()


CEL_W, CEL_H, CAPA_W, CAPA_H = 176, 262, 136, 200


class DelegadoCapas(QStyledItemDelegate):
    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela

    def sizeHint(self, op, ix):
        return QSize(CEL_W, CEL_H)

    def area_capa(self, r, img):
        if img is None or img.isNull():
            w, h = CAPA_W, CAPA_H
        else:
            k = min(CAPA_W / img.width(), CAPA_H / img.height())
            w, h = img.width() * k, img.height() * k
        x = r.x() + (r.width() - w) / 2
        y = r.y() + 14 + CAPA_H - h            # as capas ficam apoiadas na mesma linha, como numa estante
        return QRectF(x, y, w, h)

    def area_mais(self, r, img):
        a = self.area_capa(r, img)
        return QRectF(a.right() - 22, a.bottom() + 6, 22, 18)

    def paint(self, p, op, ix):
        c = cores()
        l = ix.data(Qt.UserRole + 1)
        if not l:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(op.rect)
        img = self.j.capa(l['id'])
        a = self.area_capa(r, img)
        sel = op.state & QStyle.State_Selected
        if sel:
            p.setPen(Qt.NoPen)
            p.setBrush(c['sel'])
            p.drawRoundedRect(a.adjusted(-7, -7, 7, 7), 8, 8)
        for k in range(6, 0, -1):               # sombra da capa
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 7 if not tema_escuro() else 18))
            p.drawRoundedRect(a.adjusted(-k * 0.6, -k * 0.2 + 1, k * 0.6, k * 0.9 + 1), 3 + k * 0.5, 3 + k * 0.5)
        cam = QPainterPath()
        cam.addRoundedRect(a, 3, 3)
        p.setClipPath(cam)
        if img is not None and not img.isNull():
            p.drawImage(a, img)
        if l['tipo'] == 'epub':                  # a lombada: brilho e dobra à esquerda, como um livro de capa dura
            g = QLinearGradient(a.left(), 0, a.left() + 12, 0)
            g.setColorAt(0, QColor(0, 0, 0, 60))
            g.setColorAt(0.3, QColor(255, 255, 255, 50))
            g.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(a.left(), a.top(), 12, a.height()), g)
        p.setClipping(False)
        p.setPen(QPen(QColor(0, 0, 0, 30), 0.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(a, 3, 3)
        # embaixo: NOVO / 23% / LIDO e o "⋯"
        y = a.bottom() + 6
        prog = l.get('progresso') or 0
        if l.get('estado') == 'concluido':
            txt, cor, selo = 'LIDO', c['sub'], False
        elif not l.get('aberto'):
            txt, cor, selo = 'NOVO', QColor('#0a84ff'), True
        elif prog <= 0:
            txt, cor, selo = 'INICIADO', c['sub'], False
        else:
            txt, cor, selo = f'{max(1, int(prog * 100))}%', c['sub'], False
        p.setFont(fonte(10, QFont.DemiBold))
        fm = QFontMetrics(p.font())
        if selo:
            w = fm.horizontalAdvance(txt) + 10
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawRoundedRect(QRectF(a.left(), y + 1, w, 15), 7.5, 7.5)
            p.setPen(QColor('#ffffff'))
            p.drawText(QRectF(a.left(), y + 1, w, 15), Qt.AlignCenter, txt)
        else:
            p.setPen(cor)
            p.drawText(QRectF(a.left(), y, a.width(), 17), Qt.AlignLeft | Qt.AlignVCenter, txt)
        glifo(p, 'reticencias', self.area_mais(r, img), c['sub'])
        # título e autor (duas linhas curtas, como no Mac quando a capa é desenhada)
        p.setPen(c['texto'])
        p.setFont(fonte(12, QFont.Medium))
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(r.x() + 12, y + 20, r.width() - 24, 16), Qt.AlignHCenter | Qt.AlignVCenter,
                   fm.elidedText(l.get('titulo', ''), Qt.ElideRight, int(r.width() - 24)))
        p.setPen(c['sub'])
        p.setFont(fonte(11))
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(r.x() + 12, y + 36, r.width() - 24, 15), Qt.AlignHCenter | Qt.AlignVCenter,
                   fm.elidedText(l.get('autor', '') or ('PDF' if l['tipo'] == 'pdf' else ''), Qt.ElideRight,
                                 int(r.width() - 24)))
        p.restore()


class GradeLivros(QListWidget):
    mais = pyqtSignal(object, QPoint)

    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(CEL_W, CEL_H))
        self.setSpacing(0)
        self.setFrameShape(QFrame.NoFrame)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setAcceptDrops(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.delegado = DelegadoCapas(janela)
        self.setItemDelegate(self.delegado)

    def mimeData(self, itens):
        md = QMimeData()
        md.setData(MIME_LIVROS, ' '.join(i.data(Qt.UserRole) for i in itens).encode())
        return md

    def mimeTypes(self):
        return [MIME_LIVROS]

    def mousePressEvent(self, e):
        it = self.itemAt(e.pos())
        if it is not None and e.button() == Qt.LeftButton:
            l = it.data(Qt.UserRole + 1)
            r = QRectF(self.visualItemRect(it))
            if self.delegado.area_mais(r, self.j.capa(l['id'])).adjusted(-4, -4, 4, 4).contains(QPointF(e.pos())):
                self.setCurrentItem(it)
                self.mais.emit(it, self.viewport().mapToGlobal(e.pos()))
                return
        super().mousePressEvent(e)


class JanelaBiblioteca(QMainWindow):
    def __init__(self, bib=None):
        super().__init__()
        self.bib = bib or D.Biblioteca()
        self.vista = cfg().get('vista', 'biblioteca')
        self.ordem = cfg().get('ordem', 'recentes')
        self.capas = {}
        self.setWindowTitle(nome_app())
        self.setAcceptDrops(True)
        self.resize(*cfg().get('tam_biblioteca', [1080, 720]))
        self._montar()
        self._menus()
        self._aparencia()
        self.vigia = QFileSystemWatcher(self)
        if os.path.exists(APARENCIA):
            self.vigia.addPath(APARENCIA)
        self.vigia.fileChanged.connect(lambda *_: (QTimer.singleShot(150, self.mudou_aparencia),
                                                    os.path.exists(APARENCIA) and self.vigia.addPath(APARENCIA)))
        self.encher_lateral()
        self.escolher_vista(self.vista if self.vista_existe(self.vista) else 'biblioteca')

    # ---------- montagem
    def _montar(self):
        raiz = QWidget()
        h = QHBoxLayout(raiz)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        lat = QWidget()
        lat.setObjectName('lateral')
        lat.setAttribute(Qt.WA_StyledBackground, True)
        lat.setFixedWidth(224)
        vl = QVBoxLayout(lat)
        vl.setContentsMargins(0, 10, 0, 10)
        vl.setSpacing(6)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.addAction(simbolo('busca', cores()['sub'], 14), QLineEdit.LeadingPosition)
        self.busca.textChanged.connect(lambda *_: self.encher_grade())
        hb = QHBoxLayout()
        hb.setContentsMargins(14, 0, 14, 4)
        hb.addWidget(self.busca)
        vl.addLayout(hb)
        self.lateral = ListaLateral()
        self.lateral.setObjectName('lista-lateral')
        self.lateral.currentItemChanged.connect(self._vista_mudou)
        self.lateral.itemClicked.connect(self._clicou_lateral)
        self.lateral.soltou_livros.connect(self._soltou_na_colecao)
        self.lateral.soltou_arquivos.connect(self._soltou_arquivos_lateral)
        self.lateral.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lateral.customContextMenuRequested.connect(self._menu_lateral)
        vl.addWidget(self.lateral, 1)
        h.addWidget(lat)
        self.painel_lateral = lat
        dir_ = QWidget()
        dir_.setObjectName('conteudo')
        dir_.setAttribute(Qt.WA_StyledBackground, True)
        vd = QVBoxLayout(dir_)
        vd.setContentsMargins(0, 0, 0, 0)
        vd.setSpacing(0)
        barra = QWidget()
        barra.setObjectName('barra')
        barra.setAttribute(Qt.WA_StyledBackground, True)
        barra.setFixedHeight(52)
        hb = QHBoxLayout(barra)
        hb.setContentsMargins(12, 6, 16, 6)
        hb.setSpacing(4)
        self.b_lateral = Botao('lateral', 'Mostrar/Ocultar Barra Lateral (⌃⌘S)', self.alternar_lateral)
        hb.addWidget(self.b_lateral)
        hb.addSpacing(6)
        tt = QVBoxLayout()
        tt.setSpacing(0)
        self.titulo = QLabel('Biblioteca')
        self.titulo.setFont(fonte(15, QFont.Bold))
        self.subtitulo = QLabel('')
        self.subtitulo.setFont(fonte(11))
        self.subtitulo.setObjectName('sub')
        tt.addWidget(self.titulo)
        tt.addWidget(self.subtitulo)
        hb.addLayout(tt)
        hb.addStretch(1)
        self.b_ordem = QToolButton()
        self.b_ordem.setObjectName('ordem')
        self.b_ordem.setPopupMode(QToolButton.InstantPopup)
        self.b_ordem.setFocusPolicy(Qt.NoFocus)
        self.m_ordem = QMenu(self)
        grupo = QActionGroup(self)
        self.a_ordem = {}
        for k, n in ORDENS:
            a = self.m_ordem.addAction(n, lambda k=k: self.ordenar(k))
            a.setCheckable(True)
            grupo.addAction(a)
            self.a_ordem[k] = a
        self.b_ordem.setMenu(self.m_ordem)
        hb.addWidget(self.b_ordem)
        self.b_adicionar = Botao('mais', 'Adicionar à Biblioteca (⇧⌘A)', self.adicionar)
        hb.addWidget(self.b_adicionar)
        vd.addWidget(barra)
        self.barra = barra
        self.grade = GradeLivros(self)
        self.grade.setObjectName('grade')
        self.grade.setViewportMargins(18, 14, 18, 14)
        self.grade.itemActivated.connect(lambda it: self.abrir_livro(it.data(Qt.UserRole)))
        self.grade.itemDoubleClicked.connect(lambda it: self.abrir_livro(it.data(Qt.UserRole)))
        self.grade.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grade.customContextMenuRequested.connect(
            lambda pos: self._menu_livro(self.grade.itemAt(pos), self.grade.viewport().mapToGlobal(pos)))
        self.grade.mais.connect(self._menu_livro)
        vd.addWidget(self.grade, 1)
        self.vazio = QLabel('')
        self.vazio.setObjectName('vazio')
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setWordWrap(True)
        vd.addWidget(self.vazio, 1)
        self.vazio.hide()
        h.addWidget(dir_, 1)
        self.setCentralWidget(raiz)
        self.painel_lateral.setVisible(cfg().get('lateral', True))

    def _menus(self):
        b = self.menuBar()
        self.acoes = {}

        def acao(m, nome, tecla, f, chave=None):
            a = QAction(nome, self)
            if tecla:
                a.setShortcut(QKeySequence(tecla))
            a.triggered.connect(f)
            m.addAction(a)
            if chave:
                self.acoes[chave] = a
            return a
        m = b.addMenu('Arquivo')
        acao(m, 'Adicionar à Biblioteca…', 'Ctrl+Shift+A', self.adicionar, 'adicionar')
        acao(m, 'Nova Coleção', 'Ctrl+N', self.nova_colecao, 'colecao')
        m.addSeparator()
        acao(m, 'Abrir Livro', 'Ctrl+O', self.abrir_selecionado)
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        m = b.addMenu('Editar')
        acao(m, 'Selecionar Tudo', 'Ctrl+A', self.grade.selectAll)
        m.addSeparator()
        a = acao(m, 'Remover…', 'Ctrl+Backspace', lambda: self.remover(self.selecionados()), 'remover')
        a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.grade.addAction(a)
        m.addSeparator()
        acao(m, 'Buscar', 'Ctrl+F', lambda: (self.busca.setFocus(), self.busca.selectAll()), 'buscar')
        m = b.addMenu('Visualizar')
        o = m.addMenu('Ordenar Por')
        for k, n in ORDENS:
            o.addAction(self.a_ordem[k])
        m.addSeparator()
        acao(m, 'Mostrar/Ocultar Barra Lateral', 'Ctrl+Meta+S', self.alternar_lateral)
        m = b.addMenu('Livro')
        acao(m, 'Marcar como Concluído', None, lambda: self.marcar(self.selecionados(), 'concluido'))
        acao(m, 'Marcar como Não Concluído', None, lambda: self.marcar(self.selecionados(), None))
        acao(m, 'Adicionar a Quero Ler', None, lambda: self.marcar(self.selecionados(), 'quero'))
        m = b.addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)
        acao(m, 'Biblioteca', 'Ctrl+Shift+L', lambda: (self.show(), self.raise_(), self.activateWindow()))
        m = b.addMenu('Ajuda')
        acao(m, f'Sobre {nome_app()}', None, lambda: QMessageBox.about(
            self, nome_app(), f'<b>{nome_app()}</b> {__version__}<br>Biblioteca e leitor de EPUB e PDF.'))

    def _aparencia(self):
        QApplication.instance().setPalette(paleta())
        c = cores()
        self.setStyleSheet(f"""
            QMainWindow, QWidget#conteudo, QListWidget#grade {{ background: {css(c['fundo'])}; }}
            QWidget#lateral, QListWidget#lista-lateral {{ background: {css(c['lateral'])}; }}
            QWidget#lateral {{ border-right: 1px solid {css(c['linha'])}; }}
            QListWidget {{ border: none; outline: none; }}
            QWidget#barra {{ background: {css(c['fundo'])}; border-bottom: 1px solid {css(c['linha'])}; }}
            QLabel {{ color: {css(c['texto'])}; }}
            QLabel#sub, QLabel#vazio {{ color: {css(c['sub'])}; }}
            QLabel#vazio {{ font-size: 14px; }}
            QLineEdit#busca {{ background: {css(c['campo'])}; border: none; border-radius: 7px; padding: 5px 6px;
                color: {css(c['texto'])}; font-size: 13px; }}
            QToolButton {{ border: none; border-radius: 6px; color: {css(c['texto'])}; }}
            QToolButton:hover {{ background: {css(c['campo'])}; }}
            QToolButton#ordem {{ padding: 4px 10px; font-size: 12px; color: {css(c['sub'])}; }}
            QToolButton::menu-indicator {{ image: none; width: 0; }}
        """)
        for bt in self.findChildren(Botao):
            bt.pintar(c['sub'])
        self.grade.viewport().update()
        self.lateral.viewport().update()

    def mudou_aparencia(self):
        self._aparencia()
        for j in list(JANELAS.values()):
            j.aplicar_tema()

    # ---------- capas
    def capa(self, ident):
        if ident not in self.capas:
            self.capas[ident] = self.bib.capa(ident)
        return self.capas[ident]

    # ---------- lateral
    def vista_existe(self, v):
        return v in D.Biblioteca.VISTAS or (v.startswith('col:') and self.bib.colecao(v[4:]) is not None)

    def encher_lateral(self):
        self.lateral.blockSignals(True)
        self.lateral.clear()

        def item(ident, nome, tipo, icone, conta=None):
            it = QListWidgetItem(nome)
            it.setData(Qt.UserRole, ident)
            it.setData(Qt.UserRole + 1, tipo)
            it.setData(Qt.UserRole + 2, icone)
            it.setData(Qt.UserRole + 3, conta)
            if tipo == 'titulo':
                it.setFlags(Qt.NoItemFlags)
            self.lateral.addItem(it)
            return it
        for ident, nome, ic in VISTAS:
            if ident is None:
                item(None, nome, 'titulo', None)
            else:
                item(ident, nome, 'vista', ic)
        item(None, 'Minhas Coleções', 'titulo', None)
        for col in self.bib.colecoes:
            item('col:' + col['id'], col['nome'], 'colecao', 'colecao', len(col.get('livros', [])) or None)
        item('nova', 'Nova Coleção', 'nova', 'mais')
        for i in range(self.lateral.count()):
            if self.lateral.item(i).data(Qt.UserRole) == self.vista:
                self.lateral.setCurrentRow(i)
        self.lateral.blockSignals(False)

    def escolher_vista(self, v):
        for i in range(self.lateral.count()):
            if self.lateral.item(i).data(Qt.UserRole) == v:
                self.lateral.setCurrentRow(i)
                break
        self.vista = v
        self.encher_grade()

    def _vista_mudou(self, it, _ant=None):
        if it is None:
            return
        v = it.data(Qt.UserRole)
        if v == 'nova':
            return
        if v:
            self.vista = v
            mudar_cfg(vista=v)
            self.encher_grade()

    def _clicou_lateral(self, it):
        if it.data(Qt.UserRole) == 'nova':
            self.nova_colecao()

    def nome_vista(self, v=None):
        v = v or self.vista
        for ident, nome, _ in VISTAS:
            if ident == v:
                return nome
        if v.startswith('col:'):
            c = self.bib.colecao(v[4:])
            return c['nome'] if c else ''
        return ''

    def _menu_lateral(self, pos):
        it = self.lateral.itemAt(pos)
        if it is None:
            return
        v = str(it.data(Qt.UserRole) or '')
        m = macmenu.Menu(self) if macmenu and hasattr(macmenu, 'Menu') else QMenu(self)
        if v.startswith('col:'):
            m.addAction('Renomear Coleção…', lambda: self.renomear_colecao(v[4:]))
            m.addAction('Apagar Coleção', lambda: self.apagar_colecao(v[4:]))
        else:
            m.addAction('Nova Coleção', self.nova_colecao)
        m.exec_(self.lateral.viewport().mapToGlobal(pos))

    # ---------- grade
    def encher_grade(self):
        sel = set(self.selecionados())
        ls = self.bib.lista(self.vista, self.busca.text(), self.ordem)
        self.grade.clear()
        for l in ls:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, l['id'])
            it.setData(Qt.UserRole + 1, l)
            it.setToolTip(f"{l.get('titulo', '')}\n{l.get('autor', '')}".strip())
            it.setSizeHint(QSize(CEL_W, CEL_H))
            self.grade.addItem(it)
            if l['id'] in sel:
                it.setSelected(True)
        self.titulo.setText(self.nome_vista())
        n = len(ls)
        self.subtitulo.setText('' if not n else f'{n} {"item" if n == 1 else "itens"}')
        self.a_ordem[self.ordem].setChecked(True)
        self.b_ordem.setText(f'Ordenar por {dict(ORDENS)[self.ordem]}  ⌄')
        vazio = not ls
        self.grade.setVisible(not vazio)
        self.vazio.setVisible(vazio)
        if vazio:
            if self.busca.text():
                self.vazio.setText(f'Nenhum resultado para “{self.busca.text()}”')
            elif self.vista == 'lendo':
                self.vazio.setText('<span style="font-size:20px; font-weight:600">Nada sendo lido</span><br><br>'
                                   'Os livros que você abrir aparecem aqui.')
            elif self.vista.startswith('col:'):
                self.vazio.setText('<span style="font-size:20px; font-weight:600">Coleção vazia</span><br><br>'
                                   'Arraste livros até a coleção na barra lateral.')
            else:
                self.vazio.setText('<span style="font-size:20px; font-weight:600">Nenhum livro</span><br><br>'
                                   'Arraste arquivos EPUB ou PDF para esta janela<br>'
                                   'ou use Arquivo ▸ Adicionar à Biblioteca…')
        self.encher_contagens()

    def encher_contagens(self):
        for i in range(self.lateral.count()):
            it = self.lateral.item(i)
            v = str(it.data(Qt.UserRole) or '')
            if v.startswith('col:'):
                c = self.bib.colecao(v[4:])
                it.setData(Qt.UserRole + 3, len(c.get('livros', [])) if c and c.get('livros') else None)

    def recarregar(self, ident=None):
        if ident:
            self.capas.pop(ident, None)
        self.encher_grade()

    def selecionados(self):
        return [it.data(Qt.UserRole) for it in self.grade.selectedItems()] if hasattr(self, 'grade') else []

    def abrir_selecionado(self):
        s = self.selecionados()
        if s:
            self.abrir_livro(s[0])

    def ordenar(self, k):
        self.ordem = k
        mudar_cfg(ordem=k)
        self.encher_grade()

    def alternar_lateral(self):
        v = not self.painel_lateral.isVisible()
        self.painel_lateral.setVisible(v)
        mudar_cfg(lateral=v)

    def _menu_livro(self, it, pos_global):
        if it is None:
            return
        ident = it.data(Qt.UserRole)
        if ident not in self.selecionados():
            self.grade.clearSelection()
            it.setSelected(True)
        ids = self.selecionados() or [ident]
        l = self.bib.livros[ident]
        m = macmenu.Menu(self) if macmenu and hasattr(macmenu, 'Menu') else QMenu(self)
        m.addAction('Abrir', lambda: self.abrir_livro(ident))
        m.addSeparator()
        if l.get('estado') == 'concluido':
            m.addAction('Marcar como Não Concluído', lambda: self.marcar(ids, None))
        else:
            m.addAction('Marcar como Concluído', lambda: self.marcar(ids, 'concluido'))
        if l.get('estado') == 'quero':
            m.addAction('Remover de Quero Ler', lambda: self.marcar(ids, None))
        else:
            m.addAction('Adicionar a Quero Ler', lambda: self.marcar(ids, 'quero'))
        sub = m.addMenu('Adicionar à Coleção')
        for col in self.bib.colecoes:
            sub.addAction(col['nome'], lambda cid=col['id']: self._soltou_na_colecao(cid, ids))
        if self.bib.colecoes:
            sub.addSeparator()
        sub.addAction('Nova Coleção…', lambda: self.nova_colecao(ids))
        if self.vista.startswith('col:'):
            m.addAction('Remover Desta Coleção', lambda: (self.bib.tirar_da_colecao(self.vista[4:], ids),
                                                          self.encher_grade()))
        m.addSeparator()
        m.addAction('Renomear…', lambda: self.renomear_livro(ident))
        m.addSeparator()
        m.addAction('Remover…', lambda: self.remover(ids))
        m.exec_(pos_global)

    def marcar(self, ids, estado):
        for i in ids:
            self.bib.marcar(i, estado)
        self.encher_grade()

    def renomear_livro(self, ident):
        l = self.bib.livros[ident]
        t, ok = QInputDialog.getText(self, 'Renomear', 'Título:', text=l.get('titulo', ''))
        if ok and t.strip():
            self.bib.atualizar(ident, titulo=t.strip())
            self.encher_grade()

    # ---------- coleções
    def nova_colecao(self, ids=None):
        nome, ok = QInputDialog.getText(self, 'Nova Coleção', 'Nome da coleção:', text='Nova Coleção')
        if not ok:
            self.encher_lateral()
            return None
        cid = self.bib.nova_colecao(nome)
        if ids:
            self.bib.adicionar_a_colecao(cid, ids)
        self.encher_lateral()
        self.escolher_vista('col:' + cid)
        return cid

    def renomear_colecao(self, cid):
        c = self.bib.colecao(cid)
        nome, ok = QInputDialog.getText(self, 'Renomear Coleção', 'Nome da coleção:', text=c['nome'])
        if ok:
            self.bib.renomear_colecao(cid, nome)
            self.encher_lateral()
            self.encher_grade()

    def apagar_colecao(self, cid):
        c = self.bib.colecao(cid)
        r = QMessageBox.question(self, 'Apagar Coleção', f'Apagar a coleção “{c["nome"]}”?\n\n'
                                 'Os livros continuam na biblioteca.', QMessageBox.Yes | QMessageBox.Cancel)
        if r == QMessageBox.Yes:
            self.bib.apagar_colecao(cid)
            if self.vista == 'col:' + cid:
                self.vista = 'biblioteca'
            self.encher_lateral()
            self.escolher_vista(self.vista)

    def _soltou_na_colecao(self, cid, ids):
        self.bib.adicionar_a_colecao(cid, ids)
        self.encher_lateral()
        self.encher_grade()

    def _soltou_arquivos_lateral(self, vista, caminhos):
        ids = self.importar(caminhos)
        if vista.startswith('col:') and ids:
            self.bib.adicionar_a_colecao(vista[4:], ids)
            self.encher_lateral()
            self.encher_grade()

    # ---------- importar e remover
    def adicionar(self):
        cs, _ = QFileDialog.getOpenFileNames(self, 'Adicionar à Biblioteca', os.path.expanduser('~'),
                                             'Livros (*.epub *.pdf);;EPUB (*.epub);;PDF (*.pdf)')
        if cs:
            self.importar(cs)

    def importar(self, caminhos):
        ids, erros = [], []
        for c in caminhos:
            if os.path.isdir(c):
                continue
            try:
                ids.append(self.bib.importar(c))
            except (D.ErroLivro, OSError) as e:
                erros.append(str(e))
        if ids:
            if self.vista.startswith('col:'):
                self.bib.adicionar_a_colecao(self.vista[4:], ids)
                self.encher_lateral()
            elif self.vista not in ('biblioteca', 'livros', 'pdfs'):
                self.escolher_vista('biblioteca')
            self.encher_grade()
        if erros:
            QMessageBox.warning(self, 'Adicionar à Biblioteca', '\n'.join(erros[:6]))
        return ids

    def remover(self, ids, perguntar=True):
        ids = [i for i in ids if i in self.bib.livros]
        if not ids:
            return False
        if perguntar:
            if len(ids) == 1:
                t = f'Remover “{self.bib.livros[ids[0]]["titulo"]}” da biblioteca?'
            else:
                t = f'Remover {len(ids)} itens da biblioteca?'
            caixa = QMessageBox(QMessageBox.Warning, 'Remover', t, parent=self)
            caixa.setInformativeText('A cópia vai para a Lixeira. Os destaques, notas e marcadores serão perdidos.')
            sim = caixa.addButton('Remover', QMessageBox.DestructiveRole)
            caixa.addButton('Cancelar', QMessageBox.RejectRole)
            caixa.exec_()
            if caixa.clickedButton() is not sim:
                return False
        falhas = []
        for i in ids:
            j = JANELAS.pop(i, None)
            if j:
                j.close()
            titulo = self.bib.livros[i]['titulo']
            if not self.bib.remover(i):
                falhas.append(titulo)
            self.capas.pop(i, None)
        self.encher_lateral()
        self.encher_grade()
        if falhas:
            QMessageBox.warning(self, 'Remover', 'Não foi possível mover para a Lixeira:\n' + '\n'.join(falhas))
        return not falhas

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        cs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if cs:
            self.importar(cs)
            e.acceptProposedAction()

    # ---------- abrir
    def abrir_livro(self, ident):
        j = JANELAS.get(ident)
        if j is None:
            try:
                j = JanelaLeitor(self.bib, ident, self)
            except (D.ErroLivro, OSError) as e:
                QMessageBox.warning(self, nome_app(), str(e))
                return None
            JANELAS[ident] = j
        j.show()
        j.raise_()
        j.activateWindow()
        QTimer.singleShot(0, self.encher_grade)
        return j

    def closeEvent(self, e):
        mudar_cfg(tam_biblioteca=[self.width(), self.height()])
        super().closeEvent(e)


# ---------------------------------------------------------------- modelos do leitor

class ModeloEpub:
    tipo = 'epub'

    def __init__(self, caminho):
        self.ep = D.Epub(caminho)
        self.pg = D.Paginador(self.ep)
        self.cap, self.pag, self.ancora = 0, 0, 0
        self.contagens = [None] * self.pg.capitulos()
        self.tamanhos = [self.ep.tamanho_texto(i) for i in range(self.pg.capitulos())]
        self.total_texto = sum(self.tamanhos)

    def configurar(self, tam, estilo):
        if self.pg.configurar(tam, estilo):
            self.contagens = [None] * self.pg.capitulos()
            self.pag = self.pg.pagina_de(self.cap, self.ancora)
            return True
        return False

    def paginas(self, i):
        n = self.pg.paginas(i)
        self.contagens[i] = n
        return n

    def paginar_passo(self):
        """Pagina o próximo capítulo que falta (em segundo plano). True quando tudo está paginado."""
        for i, n in enumerate(self.contagens):
            if n is None:
                self.paginas(i)
                return False
        return True

    def total(self):
        return sum(self.contagens) if None not in self.contagens else None

    def global_(self, cap, pag):
        if None in self.contagens[:cap]:
            return None
        return sum(self.contagens[:cap]) + pag

    def de_global(self, n):
        for i, c in enumerate(self.contagens):
            if c is None:
                return None
            if n < c:
                return i, n
            n -= c
        return len(self.contagens) - 1, self.contagens[-1] - 1

    def _depois(self, cap, pag):
        if pag + 1 < self.paginas(cap):
            return cap, pag + 1
        if cap + 1 < self.pg.capitulos():
            return cap + 1, 0
        return None

    def _antes(self, cap, pag):
        if pag > 0:
            return cap, pag - 1
        if cap > 0:
            return cap - 1, self.paginas(cap - 1) - 1
        return None

    def folhas(self, n):
        out = [(self.cap, self.pag)]
        while len(out) < n:
            d = self._depois(*out[-1])
            if d is None:
                break
            out.append(d)
        return out

    def _fixar(self, cap, pag):
        self.cap, self.pag = cap, pag
        self.ancora = self.pg.inicio_da_pagina(cap, pag)

    def avancar(self, n=1):
        alvo = (self.cap, self.pag)
        for _ in range(n):
            d = self._depois(*alvo)
            if d is None:
                break
            alvo = d
        if alvo == (self.cap, self.pag):
            return False
        self._fixar(*alvo)
        return True

    def voltar(self, n=1):
        alvo = (self.cap, self.pag)
        for _ in range(n):
            a = self._antes(*alvo)
            if a is None:
                break
            alvo = a
        if alvo == (self.cap, self.pag):
            return False
        self._fixar(*alvo)
        return True

    def no_fim(self, n=1):
        f = self.folhas(n)
        return self._depois(*f[-1]) is None

    def posicao(self):
        return {'cap': self.cap, 'pos': self.ancora}

    def ir(self, pos):
        if not pos:
            return
        cap = max(0, min(int(pos.get('cap', 0)), self.pg.capitulos() - 1))
        p = int(pos.get('pos', 0))
        self.cap, self.ancora = cap, p
        self.pag = self.pg.pagina_de(cap, p)

    def ir_global(self, n):
        a = self.de_global(n)
        if a:
            self._fixar(*a)

    def ir_capitulo(self, cap, ancora=''):
        self.cap = cap
        self.ancora = self.pg.ancora(cap, ancora)
        self.pag = self.pg.pagina_de(cap, self.ancora)

    def progresso(self, n=1):
        f = self.folhas(n)[-1]
        t = self.total()
        if t:
            return min(1.0, (self.global_(*f) + 1) / t)
        antes = sum(self.tamanhos[:f[0]])
        pags = self.paginas(f[0])
        return min(1.0, (antes + self.tamanhos[f[0]] * (f[1] + 1) / pags) / max(1, self.total_texto))

    def rotulo(self, cap=None):
        cap = self.cap if cap is None else cap
        melhor = ''
        for t, c, frag, n in self.ep.indice():
            if c == cap and n == 0:
                return t
            if c <= cap and n == 0:
                melhor = t
        return melhor or self.ep.titulo_capitulo(cap) or f'Capítulo {cap + 1}'

    def indice(self):
        """[(título, posição, nível, página global ou None)]"""
        out = []
        for t, c, frag, n in self.ep.indice():
            pos = self.pg.ancora(c, frag) if frag else 0
            g = self.global_(c, self.pg.pagina_de(c, pos)) if self.contagens[c] is not None else None
            out.append((t, {'cap': c, 'pos': pos}, n, g))
        return out

    def capitulo_atual_no_indice(self, itens):
        atual = -1
        for k, (t, pos, n, g) in enumerate(itens):
            if (pos['cap'], pos['pos']) <= (self.cap, self.ancora):
                atual = k
        return atual

    def restantes_no_capitulo(self, n=1):
        f = self.folhas(n)[-1]
        if f[0] != self.cap:
            return 0
        return self.paginas(self.cap) - 1 - f[1]

    def buscar(self, termo):
        return [(dict(cap=c, pos=ini), dict(cap=c, ini=ini, fim=fim), trecho, self.rotulo(c))
                for c, ini, fim, trecho in self.pg.buscar(termo)]

    def texto(self, loc):
        return self.pg.texto(loc['cap'], loc['ini'], loc['fim'])

    def loc_posicao(self, loc):
        return {'cap': loc['cap'], 'pos': loc['ini']}

    def visivel(self, pos, n):
        """A posição (de um marcador) está numa das folhas da tela?"""
        for cap, pag in self.folhas(n):
            if pos.get('cap') == cap and self.pg.pagina_de(cap, pos.get('pos', 0)) == pag:
                return True
        return False


class ModeloPdf:
    tipo = 'pdf'

    def __init__(self, caminho):
        self.doc = D.Pdf(caminho)
        self.pag = 0
        self.cache = {}

    def configurar(self, tam, estilo):
        return False

    def paginar_passo(self):
        return True

    def total(self):
        return self.doc.paginas()

    def global_(self, cap, pag):
        return pag

    def folhas(self, n):
        return [(0, p) for p in range(self.pag, min(self.doc.paginas(), self.pag + n))]

    def avancar(self, n=1):
        alvo = min(self.doc.paginas() - 1, self.pag + n)
        if alvo == self.pag:
            return False
        self.pag = alvo
        return True

    def voltar(self, n=1):
        alvo = max(0, self.pag - n)
        if alvo == self.pag:
            return False
        self.pag = alvo
        return True

    def no_fim(self, n=1):
        return self.pag + n >= self.doc.paginas()

    def posicao(self):
        return {'pag': self.pag}

    def ir(self, pos):
        if pos:
            self.pag = max(0, min(int(pos.get('pag', 0)), self.doc.paginas() - 1))

    def ir_global(self, n):
        self.ir({'pag': n})

    def progresso(self, n=1):
        return min(1.0, (min(self.doc.paginas(), self.pag + n)) / self.doc.paginas())

    def rotulo(self, cap=None, pag=None):
        pag = self.pag if pag is None else pag
        nome = ''
        for t, p, n in self.doc.indice():
            if 0 <= p <= pag:
                nome = t
        return nome or f'Página {pag + 1}'

    def indice(self):
        return [(t, {'pag': p}, n, p) for t, p, n in self.doc.indice() if p >= 0]

    def capitulo_atual_no_indice(self, itens):
        atual = -1
        for k, (t, pos, n, g) in enumerate(itens):
            if pos['pag'] <= self.pag:
                atual = k
        return atual

    def restantes_no_capitulo(self, n=1):
        return 0

    def buscar(self, termo):
        return [(dict(pag=p), dict(pag=p, ini=ini, fim=fim), trecho, f'Página {p + 1}')
                for p, ini, fim, trecho in self.doc.buscar(termo)]

    def texto(self, loc):
        return self.doc.texto(loc['pag'], loc['ini'], loc['fim'])

    def loc_posicao(self, loc):
        return {'pag': loc['pag']}

    def visivel(self, pos, n):
        return any(pos.get('pag') == p for _, p in self.folhas(n))

    def imagem(self, i, tam, inverter=False):
        chave = (i, int(tam.width()), int(tam.height()), inverter)
        img = self.cache.get(chave)
        if img is None:
            s = self.doc.tamanho(i)
            k = min(tam.width() / s.width(), tam.height() / s.height())
            img = self.doc.renderizar(i, k * 2)          # 2×: nítido também em telas de alta densidade
            img.setDevicePixelRatio(2)
            if inverter:
                img.invertPixels()
            if len(self.cache) > 16:
                self.cache.clear()
            self.cache[chave] = img
        return img


def abrir_modelo(tipo, caminho):
    return ModeloEpub(caminho) if tipo == 'epub' else ModeloPdf(caminho)


# ---------------------------------------------------------------- área de leitura

class AreaLeitura(QWidget):
    mudou = pyqtSignal()
    selecionou = pyqtSignal(dict, QRect)      # loc, retângulo global do trecho
    clicou_destaque = pyqtSignal(dict, QRect)
    clicou_nota = pyqtSignal(dict, QRect)

    TOPO, BASE = 30, 54

    def __init__(self, janela, modelo):
        super().__init__()
        self.j, self.m = janela, modelo
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.sel = None            # (folha, ini, fim) durante o arraste
        self.busca = None          # loc do resultado da busca
        self.roda = 0
        self.roda_t = 0
        self.setMinimumSize(420, 360)

    # ---------- geometria
    def colunas(self):
        if not cfg().get('duas', True):
            return 1
        return 2 if self.width() >= 960 and self.width() > self.height() * 1.2 else 1

    def retangulos(self):
        W, H = self.width(), self.height()
        n = self.colunas()
        gap = 84 if n == 2 else 0
        lado = max(36.0, W * 0.07)
        colw = (W - 2 * lado - gap * (n - 1)) / n
        if self.m.tipo == 'epub':
            colw = min(colw, 660.0)
        h = H - self.TOPO - self.BASE
        total = colw * n + gap * (n - 1)
        x0 = (W - total) / 2
        return [QRectF(round(x0 + k * (colw + gap)), self.TOPO, round(colw), h) for k in range(n)]

    def configurar(self):
        rs = self.retangulos()
        return self.m.configurar(rs[0].size(), self.j.estilo())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.configurar():
            self.j.recomecar_paginacao()
        self.mudou.emit()

    # ---------- desenho
    def paintEvent(self, e):
        t = TEMAS[self.j.tema]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(t['fundo']))
        rs = self.retangulos()
        folhas = self.m.folhas(len(rs))
        if len(rs) == 2:     # a dobra do meio, bem de leve
            x = (rs[0].right() + rs[1].left()) / 2
            g = QLinearGradient(x - 18, 0, x + 18, 0)
            sombra = QColor(0, 0, 0, 13 if not t['escuro'] else 45)
            g.setColorAt(0, QColor(0, 0, 0, 0))
            g.setColorAt(0.5, sombra)
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(QRectF(x - 18, 0, 36, self.height()), g)
        for k, (cap, pag) in enumerate(folhas):
            if self.m.tipo == 'epub':
                self._desenhar_epub(p, rs[k], cap, pag, t)
            else:
                self._desenhar_pdf(p, rs[k], pag, t)
        # marcador (fita vermelha) no canto da última folha
        if self.j.marcador_visivel():
            r = rs[min(len(folhas), len(rs)) - 1]
            fx = r.right() + min(40, (self.width() - r.right()) * 0.45) - 14
            c = QPainterPath(QPointF(fx, 0))
            c.lineTo(QPointF(fx + 16, 0))
            c.lineTo(QPointF(fx + 16, 30))
            c.lineTo(QPointF(fx + 8, 24))
            c.lineTo(QPointF(fx, 30))
            c.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#ff3b30'))
            p.drawPath(c)
        p.end()

    def _formatos(self, cap_ou_pag, escuro):
        """Seleções a desenhar numa folha: destaques gravados, o resultado da busca e o trecho sendo selecionado."""
        out = []
        for d in self.j.destaques():
            loc = d['loc']
            if (loc.get('cap') if self.m.tipo == 'epub' else loc.get('pag')) != cap_ou_pag:
                continue
            out.append((loc['ini'], loc['fim'], d['cor']))
        if self.busca and (self.busca.get('cap') if self.m.tipo == 'epub' else self.busca.get('pag')) == cap_ou_pag:
            out.append((self.busca['ini'], self.busca['fim'], 'busca'))
        if self.sel and self.sel[0] == cap_ou_pag and self.sel[1] != self.sel[2]:
            a, b = sorted(self.sel[1:])
            out.append((a, b, 'selecao'))
        return out

    def _cor_formato(self, cor, escuro):
        if cor == 'busca':
            return QColor('#ffcc00') if not escuro else QColor('#9a7a00')
        if cor == 'selecao':
            return QColor(10, 132, 255, 70 if not escuro else 110)
        c = cor_destaque(cor, escuro)
        if not escuro:
            c.setAlpha(150)
        return c

    def _desenhar_epub(self, p, r, cap, pag, t):
        escuro = t['escuro']
        sels = []
        for ini, fim, cor in self._formatos(cap, escuro):
            f = QTextCharFormat()
            if cor == 'sublinhado':
                f.setUnderlineStyle(QTextCharFormat.SingleUnderline)
                f.setUnderlineColor(cor_destaque('sublinhado', escuro))
                f.setFontUnderline(True)
            else:
                f.setBackground(self._cor_formato(cor, escuro))
            sels.append((ini, fim, f))
        self.m.pg.desenhar(p, cap, pag, r, QColor(t['texto']), QColor(t['link']), sels)
        # notas: quadradinho amarelo na margem, na altura da linha
        for d in self.j.destaques():
            if d.get('nota') and d['loc'].get('cap') == cap:
                rets = self.m.pg.retangulos(cap, d['loc']['ini'], min(d['loc']['fim'], d['loc']['ini'] + 1))
                H = self.m.pg.tam.height()
                for q in rets[:1]:
                    if int(q.center().y() // H) == pag:
                        y = r.y() + q.y() - pag * H
                        glifo(p, 'nota', self._ret_nota(r, y), QColor('#ffcc00'))

    def _ret_nota(self, r, y):
        x = r.right() + 10 if r.right() + 30 < self.width() else r.left() - 28
        return QRectF(x, y + 1, 16, 16)

    def _area_pdf(self, r, pag):
        s = self.m.doc.tamanho(pag)
        k = min(r.width() / s.width(), r.height() / s.height())
        w, h = s.width() * k, s.height() * k
        if self.colunas() == 2:
            x = r.right() - w if pag == self.m.pag else r.left()   # as duas páginas encostadas na dobra
        else:
            x = r.x() + (r.width() - w) / 2
        return QRectF(x, r.y() + (r.height() - h) / 2, w, h), k

    def _desenhar_pdf(self, p, r, pag, t):
        a, k = self._area_pdf(r, pag)
        img = self.m.imagem(pag, a.size(), inverter=self.j.tema == 'noite')
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 25))
        p.drawRect(a.adjusted(-1, -1, 1, 2))
        p.drawImage(a, img)
        if self.j.tema == 'sepia':
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            p.fillRect(a, QColor('#f8f1e3'))
            p.restore()
        ws = self.m.doc.palavras(pag)
        for ini, fim, cor in self._formatos(pag, t['escuro']):
            for q in linhas_pdf(ws, ini, fim):
                q = QRectF(a.x() + q.x() * k, a.y() + q.y() * k, q.width() * k, q.height() * k)
                if cor == 'sublinhado':
                    p.fillRect(QRectF(q.left(), q.bottom() - 1.5, q.width(), 2), cor_destaque('sublinhado', False))
                else:
                    p.save()
                    p.setCompositionMode(QPainter.CompositionMode_Multiply if not t['escuro']
                                         else QPainter.CompositionMode_Screen)
                    c = self._cor_formato(cor, t['escuro'])
                    c.setAlpha(255 if not t['escuro'] else 150)
                    p.fillRect(q, c)
                    p.restore()
        for d in self.j.destaques():
            if d.get('nota') and d['loc'].get('pag') == pag:
                qs = linhas_pdf(ws, d['loc']['ini'], d['loc']['ini'])
                if qs:
                    glifo(p, 'nota', self._ret_nota(a, a.y() + qs[0].y() * k), QColor('#ffcc00'))

    # ---------- mouse: posição sob o ponteiro
    def alvo(self, pos):
        """(chave da folha — capítulo ou página —, índice: caractere ou palavra) sob o ponto, ou None."""
        rs = self.retangulos()
        folhas = self.m.folhas(len(rs))
        for k, (cap, pag) in enumerate(folhas):
            r = rs[k]
            if self.m.tipo == 'epub':
                if r.adjusted(-30, -10, 30, 10).contains(QPointF(pos)):
                    return cap, self.m.pg.posicao_em(cap, pag, QPointF(pos) - r.topLeft()), k
            else:
                a, esc = self._area_pdf(r, pag)
                if a.contains(QPointF(pos)):
                    pt = (QPointF(pos) - a.topLeft()) / esc
                    return pag, palavra_em(self.m.doc.palavras(pag), pt), k
        return None

    def destaque_em(self, pos):
        a = self.alvo(pos)
        if not a:
            return None
        chave, i, _ = a
        for d in self.j.destaques():
            loc = d['loc']
            if (loc.get('cap') if self.m.tipo == 'epub' else loc.get('pag')) == chave and loc['ini'] <= i < loc['fim'] + (
                    1 if self.m.tipo == 'pdf' else 0):
                return d
        return None

    def nota_em(self, pos):
        rs = self.retangulos()
        for k, (cap, pag) in enumerate(self.m.folhas(len(rs))):
            for d in self.j.destaques():
                if not d.get('nota'):
                    continue
                if self.m.tipo == 'epub' and d['loc'].get('cap') == cap:
                    H = self.m.pg.tam.height()
                    for q in self.m.pg.retangulos(cap, d['loc']['ini'], d['loc']['ini'] + 1)[:1]:
                        if int(q.center().y() // H) == pag and \
                                self._ret_nota(rs[k], rs[k].y() + q.y() - pag * H).adjusted(-4, -4, 4, 4).contains(QPointF(pos)):
                            return d
                elif self.m.tipo == 'pdf' and d['loc'].get('pag') == pag:
                    a, esc = self._area_pdf(rs[k], pag)
                    qs = linhas_pdf(self.m.doc.palavras(pag), d['loc']['ini'], d['loc']['ini'])
                    if qs and self._ret_nota(a, a.y() + qs[0].y() * esc).adjusted(-4, -4, 4, 4).contains(QPointF(pos)):
                        return d
        return None

    def ret_global(self, loc):
        """Retângulo (global) de um trecho visível, para posicionar a bolha."""
        rs = self.retangulos()
        for k, (cap, pag) in enumerate(self.m.folhas(len(rs))):
            if self.m.tipo == 'epub' and loc.get('cap') == cap:
                H = self.m.pg.tam.height()
                qs = [q for q in self.m.pg.retangulos(cap, loc['ini'], loc['fim']) if int(q.center().y() // H) == pag]
                if qs:
                    u = qs[0]
                    for q in qs[1:]:
                        u = u.united(q)
                    u.translate(rs[k].x(), rs[k].y() - pag * H)
                    return QRect(self.mapToGlobal(u.toRect().topLeft()), u.toRect().size())
            elif self.m.tipo == 'pdf' and loc.get('pag') == pag:
                a, esc = self._area_pdf(rs[k], pag)
                qs = linhas_pdf(self.m.doc.palavras(pag), loc['ini'], loc['fim'])
                if qs:
                    u = qs[0]
                    for q in qs[1:]:
                        u = u.united(q)
                    u = QRectF(a.x() + u.x() * esc, a.y() + u.y() * esc, u.width() * esc, u.height() * esc).toRect()
                    return QRect(self.mapToGlobal(u.topLeft()), u.size())
        c = self.mapToGlobal(self.rect().center())
        return QRect(c, QSize(1, 1))

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() != Qt.LeftButton:
            return
        a = self.alvo(e.pos())
        self.sel = (a[0], a[1], a[1]) if a else None
        self._press = e.pos()
        self.update()

    def mouseMoveEvent(self, e):
        if self.sel and e.buttons() & Qt.LeftButton:
            a = self.alvo(e.pos())
            if a and a[0] == self.sel[0]:
                self.sel = (self.sel[0], self.sel[1], a[1])
                self.update()
        else:
            d = self.nota_em(e.pos()) or (self.destaque_em(e.pos()) if self.m.tipo == 'epub' else None)
            link = None
            if self.m.tipo == 'epub':
                a = self.alvo(e.pos())
                if a:
                    rs = self.retangulos()
                    cap, pag = self.m.folhas(len(rs))[a[2]]
                    link = self.m.pg.link_em(cap, pag, QPointF(e.pos()) - rs[a[2]].topLeft())
            self.setCursor(Qt.PointingHandCursor if d or link else Qt.IBeamCursor if self.alvo(e.pos()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        s, self.sel = self.sel, None
        if s and s[1] != s[2]:
            a, b = sorted(s[1:])
            loc = dict(cap=s[0], ini=a, fim=b) if self.m.tipo == 'epub' else dict(pag=s[0], ini=a, fim=b)
            self.sel = s
            self.update()
            self.selecionou.emit(loc, self.ret_global(loc))
            return
        self.update()
        d = self.nota_em(e.pos())
        if d:
            self.clicou_nota.emit(d, self.ret_global(d['loc']))
            return
        d = self.destaque_em(e.pos())
        if d:
            self.clicou_destaque.emit(d, self.ret_global(d['loc']))
            return
        if self.m.tipo == 'epub':
            a = self.alvo(e.pos())
            if a:
                rs = self.retangulos()
                cap, pag = self.m.folhas(len(rs))[a[2]]
                href = self.m.pg.link_em(cap, pag, QPointF(e.pos()) - rs[a[2]].topLeft())
                if href:
                    self.j.seguir_link(cap, href)

    def limpar_selecao(self):
        self.sel = None
        self.update()

    # ---------- teclado e trackpad
    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Space) and not e.modifiers() & Qt.ShiftModifier:
            self.j.proxima()
        elif k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp) or (k == Qt.Key_Space and e.modifiers() & Qt.ShiftModifier):
            self.j.anterior()
        elif k == Qt.Key_Home:
            self.j.ir_global(0)
        elif k == Qt.Key_End:
            t = self.m.total()
            if t:
                self.j.ir_global(t - 1)
        elif k == Qt.Key_Escape:
            if self.busca:
                self.busca = None
                self.update()
            elif self.j.isFullScreen():
                self.j.alternar_tela_cheia()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        d = e.angleDelta()
        v = -d.x() if abs(d.x()) > abs(d.y()) else -d.y()
        agora = time.monotonic()
        if agora - self.roda_t > 0.6:
            self.roda = 0
        self.roda += v
        if abs(self.roda) >= 120 and agora - getattr(self, '_virou', 0) > 0.35:
            (self.j.proxima if self.roda > 0 else self.j.anterior)()
            self._virou = agora
            self.roda = 0
        self.roda_t = agora
        e.accept()


def linhas_pdf(ws, ini, fim):
    """Uma caixa por linha para as palavras ini..fim (em pontos)."""
    out = []
    for t, r, _ in ws[max(0, ini):fim + 1]:
        if out and abs(out[-1].center().y() - r.center().y()) < max(3.0, r.height() * 0.5):
            out[-1] = out[-1].united(r)
        else:
            out.append(QRectF(r))
    return out


def palavra_em(ws, pt):
    """Índice da palavra sob o ponto (ou a mais próxima na mesma linha)."""
    melhor, dist = 0, None
    for i, (t, r, _) in enumerate(ws):
        if r.contains(pt):
            return i
        dy = 0 if r.top() <= pt.y() <= r.bottom() else min(abs(pt.y() - r.top()), abs(pt.y() - r.bottom()))
        dx = 0 if r.left() <= pt.x() <= r.right() else min(abs(pt.x() - r.left()), abs(pt.x() - r.right()))
        d = dy * 4 + dx
        if dist is None or d < dist:
            melhor, dist = i, d
    return melhor


# ---------------------------------------------------------------- bolhas do leitor

class CirculoCor(QToolButton):
    def __init__(self, chave, nome, escuro, f, marcado=False):
        super().__init__()
        self.chave, self.escuro, self.marcado = chave, escuro, marcado
        self.setToolTip(nome)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(lambda: f(chave))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(5, 5, 20, 20)
        if self.chave == 'sublinhado':
            p.setPen(QColor('#ff3b30'))
            p.setFont(fonte(17, QFont.DemiBold))
            p.drawText(r, Qt.AlignCenter, 'a')
            p.fillRect(QRectF(9, 22, 12, 2), QColor('#ff3b30'))
        else:
            p.setPen(QPen(QColor(0, 0, 0, 40), 1))
            p.setBrush(cor_destaque(self.chave, False))
            p.drawEllipse(r)
        if self.marcado or self.underMouse():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor('#8e8e93') if not self.marcado else QColor('#0a84ff'), 2))
            p.drawEllipse(QRectF(2, 2, 26, 26))


class BolhaSelecao(Popover):
    """Depois de selecionar (ou ao clicar num destaque): cores, Nota, Copiar, Buscar e Remover."""

    def __init__(self, janela, loc, destaque=None):
        t = TEMAS[janela.tema]
        super().__init__(janela, fundo='#2c2c2e' if t['escuro'] else '#ffffff')
        self.j, self.loc, self.d = janela, loc, destaque
        self.lay.setContentsMargins(10, 8, 10, 8)
        h = QHBoxLayout()
        h.setSpacing(2)
        for k, nome, _, _ in DESTAQUES:
            h.addWidget(CirculoCor(k, nome, t['escuro'], self.cor, bool(destaque) and destaque['cor'] == k))
        sep = QFrame()
        sep.setFixedSize(1, 22)
        sep.setStyleSheet(f'background: {css(QColor(128, 128, 128, 90))};')
        h.addSpacing(4)
        h.addWidget(sep)
        h.addSpacing(4)
        cor_txt = '#f2f2f4' if t['escuro'] else '#1c1c1e'
        for rot, f in (('Nota', self.nota), ('Copiar', self.copiar), ('Buscar', self.buscar)) + \
                ((('Remover', self.remover),) if destaque else ()):
            b = QPushButton(rot)
            b.setFlat(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f'QPushButton {{ color: {cor_txt}; border: none; padding: 4px 8px; font-size: 13px; '
                            f'border-radius: 6px; }} QPushButton:hover {{ background: rgba(128,128,128,0.18); }}')
            b.clicked.connect(f)
            h.addWidget(b)
        self.lay.addLayout(h)
        self.fechou.connect(self.j.area.limpar_selecao)

    def cor(self, chave):
        if self.d:
            self.j.bib.mudar_destaque(self.j.ident, self.d['id'], cor=chave)
        else:
            self.d = self.j.destacar(self.loc, chave)
        self.j.atualizar_notas()
        self.close()

    def nota(self):
        d = self.d or self.j.destacar(self.loc, cfg().get('ultima_cor', 'amarelo'))
        r = self.j.area.ret_global(d['loc'])
        self.close()
        self.j.editar_nota(d, r)

    def copiar(self):
        QApplication.clipboard().setText(self.j.m.texto(self.loc))
        self.close()

    def buscar(self):
        t = self.j.m.texto(self.loc)
        self.close()
        self.j.abrir_busca(t[:80])

    def remover(self):
        self.j.bib.tirar_destaque(self.j.ident, self.d['id'])
        self.j.atualizar_notas()
        self.close()


class BolhaNota(Popover):
    def __init__(self, janela, destaque):
        escuro = TEMAS[janela.tema]['escuro']
        super().__init__(janela, fundo='#4d4520' if escuro else '#fff8c4', borda='#d9c35c' if not escuro else '#6b5f2a')
        self.j, self.d = janela, destaque
        topo = QLabel(data_curta(destaque.get('ts')))
        topo.setStyleSheet(f'color: {"#c9bb7a" if escuro else "#8a7a2c"}; font-size: 11px;')
        self.lay.addWidget(topo)
        self.ed = QPlainTextEdit(destaque.get('nota', ''))
        self.ed.setPlaceholderText('Adicionar nota')
        self.ed.setFixedSize(280, 150)
        self.ed.setFrameShape(QFrame.NoFrame)
        self.ed.setStyleSheet(f'QPlainTextEdit {{ background: transparent; color: {"#f6eec8" if escuro else "#3a3310"}; '
                              f'font-size: 14px; }}')
        self.lay.addWidget(self.ed)
        self.fechou.connect(self.gravar)

    def abrir(self, ancora):
        super().abrir(ancora)
        self.ed.setFocus()

    def gravar(self):
        t = self.ed.toPlainText().strip()
        if t != (self.d.get('nota') or ''):
            self.j.bib.mudar_destaque(self.j.ident, self.d['id'], nota=t)
            self.j.atualizar_notas()


class BolhaAa(Popover):
    """O "Aa": tamanho da letra, temas, fontes e opções."""

    def __init__(self, janela):
        t = TEMAS[janela.tema]
        super().__init__(janela, fundo='#2c2c2e' if t['escuro'] else '#fbfbfd')
        self.j = janela
        esc = t['escuro']
        tx = '#f2f2f4' if esc else '#1c1c1e'
        linha = 'rgba(255,255,255,0.10)' if esc else 'rgba(0,0,0,0.09)'
        self.lay.setContentsMargins(14, 14, 14, 12)
        self.lay.setSpacing(12)
        self.setFixedWidth(300)
        epub = janela.m.tipo == 'epub'
        h = QHBoxLayout()
        h.setSpacing(0)
        self.menor = QPushButton('A')
        self.maior = QPushButton('A')
        for b, px, f in ((self.menor, 13, janela.diminuir), (self.maior, 22, janela.aumentar)):
            b.setFixedHeight(40)
            b.setCursor(Qt.PointingHandCursor)
            b.setEnabled(epub)
            b.setStyleSheet(f'QPushButton {{ color: {tx}; background: {linha}; border: none; font-size: {px}px; }}'
                            f'QPushButton:hover {{ background: rgba(128,128,128,0.25); }}'
                            f'QPushButton:disabled {{ color: rgba(128,128,128,0.5); }}')
            b.clicked.connect(lambda _, f=f: (f(), self._marcar()))
        self.menor.setStyleSheet(self.menor.styleSheet() + 'QPushButton { border-top-left-radius: 9px; '
                                 'border-bottom-left-radius: 9px; margin-right: 1px; }')
        self.maior.setStyleSheet(self.maior.styleSheet() + 'QPushButton { border-top-right-radius: 9px; '
                                 'border-bottom-right-radius: 9px; }')
        h.addWidget(self.menor, 1)
        h.addWidget(self.maior, 1)
        self.lay.addLayout(h)
        h = QHBoxLayout()
        h.setSpacing(10)
        self.temas = {}
        for k in ORDEM_TEMAS:
            b = BotaoTema(k, lambda k=k: (janela.mudar_tema(k), self._marcar()))
            self.temas[k] = b
            h.addWidget(b)
        self.lay.addLayout(h)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f'background: {linha};')
        self.lay.addWidget(sep)
        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setStyleSheet(f'QListWidget {{ background: transparent; color: {tx}; outline: none; }}'
                                 f'QListWidget::item {{ padding: 3px 4px; border-radius: 6px; }}'
                                 f'QListWidget::item:hover {{ background: rgba(128,128,128,0.15); }}'
                                 f'QListWidget::item:selected {{ background: transparent; color: {tx}; }}')
        for rot, fam in fontes_disponiveis():
            it = QListWidgetItem(rot)
            f = fonte(16, QFont.Normal, fam or None)
            if not fam:
                f = fonte_serifa(16)
            it.setFont(f)
            it.setData(Qt.UserRole, fam)
            it.setSizeHint(QSize(260, 30))
            self.lista.addItem(it)
        self.lista.setFixedHeight(min(9, self.lista.count()) * 30 + 4)
        self.lista.itemClicked.connect(lambda it: (janela.mudar_fonte(it.data(Qt.UserRole)), self._marcar()))
        self.lista.setEnabled(epub)
        self.lay.addWidget(self.lista)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f'background: {linha};')
        self.lay.addWidget(sep)
        self.opcoes = {}
        for chave, rot, ok in (('justificar', 'Justificar Texto', epub), ('duas', 'Duas Páginas Lado a Lado', True)):
            b = QPushButton(rot)
            b.setCheckable(True)
            b.setEnabled(ok)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f'QPushButton {{ color: {tx}; border: none; text-align: left; padding: 4px 4px; '
                            f'font-size: 13px; border-radius: 6px; }} QPushButton:hover {{ background: '
                            f'rgba(128,128,128,0.15); }} QPushButton:disabled {{ color: rgba(128,128,128,0.5); }}')
            b.clicked.connect(lambda _, c=chave: (janela.alternar_opcao(c), self._marcar()))
            self.opcoes[chave] = b
            self.lay.addWidget(b)
        self._marcar()

    def _marcar(self):
        for k, b in self.temas.items():
            b.marcado = k == cfg().get('tema', 'original')
            b.update()
        atual = cfg().get('fonte', '')
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            it.setText(('✓  ' if it.data(Qt.UserRole) == atual else '     ') + it.text().lstrip('✓ '))
        for k, b in self.opcoes.items():
            v = cfg().get(k, True)
            b.setChecked(v)
            b.setText(('✓  ' if v else '     ') + b.text().lstrip('✓ '))
        n = self.j.tam_indice()
        self.menor.setEnabled(self.j.m.tipo == 'epub' and n > 0)
        self.maior.setEnabled(self.j.m.tipo == 'epub' and n < len(TAMANHOS) - 1)


class BotaoTema(QToolButton):
    def __init__(self, chave, f):
        super().__init__()
        self.chave, self.marcado = chave, False
        self.setFixedSize(60, 66)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(TEMAS[chave]['nome'])
        self.clicked.connect(lambda _=False: f())

    def paintEvent(self, e):
        t = TEMAS[self.chave]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF((self.width() - 44) / 2, 2, 44, 44)
        if self.chave == 'original' and tema_escuro():
            # Original no modo escuro: metade clara, metade escura (acompanha o sistema)
            cam = QPainterPath()
            cam.addEllipse(r)
            p.setClipPath(cam)
            p.fillRect(QRectF(r.x(), r.y(), r.width() / 2, r.height()), QColor('#ffffff'))
            p.fillRect(QRectF(r.center().x(), r.y(), r.width() / 2, r.height()), QColor(TEMAS['noite']['fundo']))
            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
        else:
            p.setBrush(QColor(t['fundo']))
        p.setPen(QPen(QColor(0, 0, 0, 45) if not t['escuro'] else QColor(255, 255, 255, 40), 1))
        p.drawEllipse(r)
        p.setPen(QColor(t['texto']) if not (self.chave == 'original' and tema_escuro()) else QColor('#8e8e93'))
        p.setFont(fonte_serifa(17))
        p.drawText(r, Qt.AlignCenter, 'Aa')
        if self.marcado:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor('#0a84ff'), 2.5))
            p.drawEllipse(r.adjusted(-3, -3, 3, 3).adjusted(1.5, 1.5, -1.5, -1.5))
        p.setPen(QColor('#8e8e93'))
        p.setFont(fonte(11))
        p.drawText(QRectF(0, 48, self.width(), 18), Qt.AlignCenter, t['nome'])


class DelegadoIndice(QStyledItemDelegate):
    def __init__(self, pai, tx, sub):
        super().__init__(pai)
        self.tx, self.sub = QColor(tx), QColor(sub)

    def sizeHint(self, op, ix):
        return QSize(320, 30)

    def paint(self, p, op, ix):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(op.rect)
        nivel = ix.data(Qt.UserRole + 1) or 0
        atual = ix.data(Qt.UserRole + 3)
        if op.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(128, 128, 128, 40))
            p.drawRoundedRect(r.adjusted(2, 1, -2, -1), 6, 6)
        p.setPen(self.tx if nivel == 0 else self.sub)
        p.setFont(fonte(13, QFont.DemiBold if atual else QFont.Normal))
        pg = ix.data(Qt.UserRole + 2)
        fm = QFontMetrics(p.font())
        x = 12 + 16 * nivel
        p.drawText(r.adjusted(x, 0, -52, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(ix.data(Qt.DisplayRole), Qt.ElideRight, int(r.width() - x - 56)))
        if pg is not None:
            p.setPen(self.sub)
            p.setFont(fonte(12))
            p.drawText(r.adjusted(0, 0, -12, 0), Qt.AlignRight | Qt.AlignVCenter, str(pg + 1))
        p.restore()


class BolhaIndice(Popover):
    def __init__(self, janela):
        t = TEMAS[janela.tema]
        super().__init__(janela, fundo='#2c2c2e' if t['escuro'] else '#fbfbfd')
        self.j = janela
        esc = t['escuro']
        tx, sub = ('#f2f2f4', '#98989d') if esc else ('#1c1c1e', '#86868b')
        cab = QLabel(janela.livro().get('titulo', ''))
        cab.setFont(fonte(14, QFont.Bold))
        cab.setStyleSheet(f'color: {tx};')
        cab.setWordWrap(True)
        aut = QLabel(janela.livro().get('autor', ''))
        aut.setStyleSheet(f'color: {sub}; font-size: 12px;')
        self.lay.addWidget(cab)
        if janela.livro().get('autor'):
            self.lay.addWidget(aut)
        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setMouseTracking(True)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setStyleSheet('QListWidget { background: transparent; outline: none; }')
        self.lista.setItemDelegate(DelegadoIndice(self.lista, tx, sub))
        itens = janela.m.indice()
        atual = janela.m.capitulo_atual_no_indice(itens)
        for k, (tit, pos, nivel, g) in enumerate(itens):
            it = QListWidgetItem(tit)
            it.setData(Qt.UserRole, pos)
            it.setData(Qt.UserRole + 1, nivel)
            it.setData(Qt.UserRole + 2, g)
            it.setData(Qt.UserRole + 3, k == atual)
            self.lista.addItem(it)
        if not itens:
            it = QListWidgetItem('Este livro não tem índice')
            it.setFlags(Qt.NoItemFlags)
            self.lista.addItem(it)
        self.lista.setFixedSize(340, min(440, max(1, len(itens)) * 30 + 6))
        if atual >= 0:
            self.lista.scrollToItem(self.lista.item(atual), QAbstractItemView.PositionAtCenter)
        self.lista.itemClicked.connect(self._ir)
        self.lay.addWidget(self.lista)

    def _ir(self, it):
        pos = it.data(Qt.UserRole)
        if pos is not None:
            self.close()
            self.j.ir(pos, marcar_historico=True)


class BolhaBusca(Popover):
    def __init__(self, janela, termo=''):
        t = TEMAS[janela.tema]
        super().__init__(janela, fundo='#2c2c2e' if t['escuro'] else '#fbfbfd')
        self.j = janela
        esc = t['escuro']
        self.tx, self.sub = ('#f2f2f4', '#98989d') if esc else ('#1c1c1e', '#86868b')
        self.campo = QLineEdit(termo)
        self.campo.setPlaceholderText('Buscar no livro')
        self.campo.setClearButtonEnabled(True)
        self.campo.setFixedWidth(360)
        self.campo.setStyleSheet(f'QLineEdit {{ background: {"#3a3a3c" if esc else "#e9e9ec"}; color: {self.tx}; '
                                 f'border: none; border-radius: 7px; padding: 6px 8px; font-size: 13px; }}')
        self.campo.returnPressed.connect(self.buscar)
        self.lay.addWidget(self.campo)
        self.info = QLabel('')
        self.info.setStyleSheet(f'color: {self.sub}; font-size: 11px;')
        self.lay.addWidget(self.info)
        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setWordWrap(True)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setStyleSheet(f'QListWidget {{ background: transparent; outline: none; color: {self.tx}; }}'
                                 f'QListWidget::item {{ border-radius: 6px; padding: 4px; }}'
                                 f'QListWidget::item:hover {{ background: rgba(128,128,128,0.15); }}'
                                 f'QListWidget::item:selected {{ background: rgba(10,132,255,0.25); color: {self.tx}; }}')
        self.lista.setFixedSize(360, 0)
        self.lista.itemClicked.connect(self._ir)
        self.lista.itemActivated.connect(self._ir)
        self.lay.addWidget(self.lista)
        self.timer = QTimer(self, singleShot=True, interval=350)
        self.timer.timeout.connect(self.buscar)
        self.campo.textChanged.connect(lambda *_: self.timer.start())
        self.resultados = []

    def abrir(self, ancora):
        super().abrir(ancora)
        self.campo.setFocus()
        self.campo.selectAll()
        if self.campo.text():
            self.buscar()

    def buscar(self):
        t = self.campo.text().strip()
        self.lista.clear()
        self.resultados = self.j.m.buscar(t) if len(t) >= 2 else []
        for pos, loc, trecho, rot in self.resultados:
            it = QListWidgetItem()
            lb = QLabel()
            lb.setWordWrap(True)
            lb.setTextFormat(Qt.RichText)
            lb.setText(f'<div style="color:{self.sub}; font-size:11px">{escapar(rot)}</div>'
                       f'<div style="color:{self.tx}; font-size:13px">{negritar(trecho, t)}</div>')
            lb.setContentsMargins(6, 4, 6, 4)
            lb.setFixedWidth(340)
            lb.adjustSize()
            it.setSizeHint(QSize(340, lb.sizeHint().height() + 6))
            it.setData(Qt.UserRole, (pos, loc))
            self.lista.addItem(it)
            self.lista.setItemWidget(it, lb)
        n = len(self.resultados)
        self.info.setText('' if not t else ('Nenhum resultado' if not n else
                                            f'{n}{"+" if n >= 500 else ""} resultado{"s" if n != 1 else ""}'))
        self.lista.setFixedSize(360, min(420, sum(self.lista.item(i).sizeHint().height() for i in range(n)) + 4)
                                if n else 0)
        self.adjustSize()

    def _ir(self, it):
        pos, loc = it.data(Qt.UserRole)
        self.j.mostrar_resultado(pos, loc)


def escapar(s):
    return (s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def negritar(trecho, termo):
    dob, t = D.dobrar(trecho), D.dobrar(termo)
    out, i = [], 0
    k = dob.find(t) if t else -1
    while k >= 0:
        out.append(escapar(trecho[i:k]))
        out.append(f'<b>{escapar(trecho[k:k + len(t)])}</b>')
        i = k + len(t)
        k = dob.find(t, i)
    out.append(escapar(trecho[i:]))
    return ''.join(out)


# ---------------------------------------------------------------- Notas e Destaques

class DelegadoNotas(QStyledItemDelegate):
    def __init__(self, painel):
        super().__init__(painel)
        self.pn = painel

    def _altura_texto(self, txt, f, w, linhas):
        fm = QFontMetrics(f)
        r = fm.boundingRect(QRect(0, 0, int(w), 2000), Qt.TextWordWrap, txt)
        return min(r.height(), fm.lineSpacing() * linhas)

    def sizeHint(self, op, ix):
        d = ix.data(Qt.UserRole + 1)
        if not d:
            return QSize(280, 40)
        w = self.pn.lista.viewport().width() - 44
        h = 12 + 16 + 6 + self._altura_texto(d.get('texto') or d.get('rotulo', ''), fonte_serifa(14), w, 4)
        if d.get('nota'):
            h += 8 + self._altura_texto(d['nota'], fonte(13), w, 6)
        return QSize(280, int(h + 14))

    def paint(self, p, op, ix):
        t = TEMAS[self.pn.j.tema]
        d = ix.data(Qt.UserRole + 1)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(op.rect).adjusted(10, 4, -10, -4)
        if op.state & QStyle.State_Selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(128, 128, 128, 45))
            p.drawRoundedRect(r, 8, 8)
        elif op.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(128, 128, 128, 22))
            p.drawRoundedRect(r, 8, 8)
        marcador = ix.data(Qt.UserRole + 2) == 'marcador'
        p.setPen(QColor(t['sub']))
        p.setFont(fonte(11))
        topo = d.get('rotulo', '')
        p.drawText(QRectF(r.x() + 18, r.y() + 8, r.width() - 26, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(topo, Qt.ElideRight, int(r.width() * 0.6)))
        p.drawText(QRectF(r.x() + 18, r.y() + 8, r.width() - 26, 16), Qt.AlignRight | Qt.AlignVCenter,
                   data_curta(d.get('ts')))
        y = r.y() + 30
        if marcador:
            glifo(p, 'marcador-cheio', QRectF(r.x() + 2, r.y() + 8, 14, 14), QColor('#ff3b30'))
            p.setPen(QColor(t['texto']))
            p.setFont(fonte_serifa(14))
            p.drawText(QRectF(r.x() + 18, y, r.width() - 26, 200), Qt.TextWordWrap, d.get('texto') or topo)
            p.restore()
            return
        cor = cor_destaque(d.get('cor'), t['escuro'])
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        h_txt = self._altura_texto(d.get('texto', ''), fonte_serifa(14), r.width() - 26, 4)
        p.drawRoundedRect(QRectF(r.x() + 6, y, 4, h_txt), 2, 2)
        p.setPen(QColor(t['texto']))
        p.setFont(fonte_serifa(14))
        fm = QFontMetrics(p.font())
        txt = d.get('texto', '')
        p.save()
        p.setClipRect(QRectF(r.x() + 18, y, r.width() - 26, h_txt))
        p.drawText(QRectF(r.x() + 18, y, r.width() - 26, h_txt + fm.lineSpacing()), Qt.TextWordWrap, txt)
        p.restore()
        if d.get('nota'):
            y += h_txt + 8
            p.setPen(QColor(t['texto']))
            p.setFont(fonte(13))
            h_n = self._altura_texto(d['nota'], fonte(13), r.width() - 26, 6)
            p.drawText(QRectF(r.x() + 18, y, r.width() - 26, h_n), Qt.TextWordWrap, d['nota'])
        p.restore()


class PainelNotas(QFrame):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.setObjectName('painel-notas')
        self.setFixedWidth(320)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(8)
        self.cab = QLabel('Notas e Destaques')
        self.cab.setObjectName('cab-notas')
        self.cab.setFont(fonte(15, QFont.Bold))
        self.cab.setContentsMargins(20, 0, 20, 0)
        v.addWidget(self.cab)
        h = QHBoxLayout()
        h.setContentsMargins(18, 0, 18, 0)
        h.setSpacing(0)
        self.abas = {}
        for k, rot in (('destaques', 'Destaques'), ('marcadores', 'Marcadores')):
            b = QPushButton(rot)
            b.setCheckable(True)
            b.setObjectName('aba')
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, k=k: self.mostrar(k))
            self.abas[k] = b
            h.addWidget(b, 1)
        v.addLayout(h)
        self.lista = QListWidget()
        self.lista.setObjectName('lista-notas')
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setMouseTracking(True)
        self.lista.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setItemDelegate(DelegadoNotas(self))
        self.lista.itemClicked.connect(self._ir)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu)
        v.addWidget(self.lista, 1)
        self.vazio = QLabel('')
        self.vazio.setObjectName('vazio-notas')
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setWordWrap(True)
        self.vazio.setContentsMargins(24, 0, 24, 0)
        v.addWidget(self.vazio, 1)
        self.aba = 'destaques'
        self.mostrar('destaques')

    def mostrar(self, aba):
        self.aba = aba
        for k, b in self.abas.items():
            b.setChecked(k == aba)
        self.encher()

    def encher(self):
        self.lista.clear()
        l = self.j.livro()
        if self.aba == 'destaques':
            itens = sorted(l.get('destaques', []), key=lambda d: ordem_loc(d['loc']))
        else:
            itens = sorted(l.get('marcadores', []), key=lambda m: ordem_loc(m['posicao']))
        for d in itens:
            it = QListWidgetItem()
            it.setData(Qt.UserRole + 1, d)
            it.setData(Qt.UserRole + 2, 'destaque' if self.aba == 'destaques' else 'marcador')
            self.lista.addItem(it)
        self.lista.setVisible(bool(itens))
        self.vazio.setVisible(not itens)
        self.vazio.setText('<span style="font-size:15px; font-weight:600">Nenhum destaque</span><br><br>'
                           'Selecione um trecho e escolha uma cor para destacar.' if self.aba == 'destaques' else
                           '<span style="font-size:15px; font-weight:600">Nenhum marcador</span><br><br>'
                           'Use ⌘D para marcar a página atual.')
        self.lista.doItemsLayout()

    def _ir(self, it):
        d = it.data(Qt.UserRole + 1)
        if it.data(Qt.UserRole + 2) == 'marcador':
            self.j.ir(d['posicao'], marcar_historico=True)
        else:
            self.j.ir(self.j.m.loc_posicao(d['loc']), marcar_historico=True)

    def _menu(self, pos):
        it = self.lista.itemAt(pos)
        if it is None:
            return
        d = it.data(Qt.UserRole + 1)
        m = macmenu.Menu(self) if macmenu and hasattr(macmenu, 'Menu') else QMenu(self)
        if it.data(Qt.UserRole + 2) == 'marcador':
            m.addAction('Remover Marcador', lambda: (self.j.bib.tirar_marcador(self.j.ident, d['id']),
                                                     self.j.atualizar_notas()))
        else:
            m.addAction('Editar Nota…', lambda: self.j.editar_nota(d, QRect(self.lista.viewport().mapToGlobal(pos),
                                                                            QSize(1, 1))))
            cores_m = m.addMenu('Cor')
            for k, nome, _, _ in DESTAQUES:
                cores_m.addAction(nome, lambda k=k: (self.j.bib.mudar_destaque(self.j.ident, d['id'], cor=k),
                                                     self.j.atualizar_notas()))
            m.addAction('Copiar', lambda: QApplication.clipboard().setText(d.get('texto', '')))
            m.addSeparator()
            m.addAction('Remover Destaque', lambda: (self.j.bib.tirar_destaque(self.j.ident, d['id']),
                                                     self.j.atualizar_notas()))
        m.exec_(self.lista.viewport().mapToGlobal(pos))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.lista.doItemsLayout()


def ordem_loc(loc):
    return (loc.get('cap', 0), loc.get('pag', 0), loc.get('ini', loc.get('pos', 0)))


# ---------------------------------------------------------------- régua de páginas

class Regua(QWidget):
    """Embaixo da página: número da página; com o ponteiro perto, a régua para pular."""

    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.setFixedHeight(46)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 6)
        h.setSpacing(0)
        v = QVBoxLayout()
        v.setSpacing(2)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setObjectName('regua')
        self.slider.setFocusPolicy(Qt.NoFocus)
        self.slider.sliderMoved.connect(self._previa)
        self.slider.sliderReleased.connect(lambda: self.j.ir_global(self.slider.value(), marcar_historico=True))
        self.slider.actionTriggered.connect(self._acao)
        self.rotulo = QLabel('')
        self.rotulo.setObjectName('rotulo-regua')
        self.rotulo.setAlignment(Qt.AlignCenter)
        v.addWidget(self.slider)
        v.addWidget(self.rotulo)
        h.addStretch(1)
        h.addLayout(v, 3)
        h.addStretch(1)

    def _acao(self, a):
        if a in (QSlider.SliderPageStepAdd, QSlider.SliderPageStepSub):
            QTimer.singleShot(0, lambda: self.j.ir_global(self.slider.value(), marcar_historico=True))

    def _previa(self, v):
        t = self.j.m.total()
        if t:
            a = self.j.m.de_global(v) if self.j.m.tipo == 'epub' else (0, v)
            rot = self.j.m.rotulo(a[0]) if self.j.m.tipo == 'epub' and a else self.j.m.rotulo(pag=v) \
                if self.j.m.tipo == 'pdf' else ''
            self.rotulo.setText(f'{rot}  ·  Página {v + 1} de {t}')

    def atualizar(self):
        m = self.j.m
        t = m.total()
        n = self.j.area.colunas()
        folhas = m.folhas(n)
        if t:
            g = m.global_(*folhas[0])
            self.slider.setEnabled(True)
            self.slider.blockSignals(True)
            self.slider.setRange(0, max(0, t - 1))
            self.slider.setPageStep(max(1, t // 20))
            if not self.slider.isSliderDown():
                self.slider.setValue(g)
            self.slider.blockSignals(False)
            pags = ' – '.join(str(m.global_(*f) + 1) for f in folhas) if len(folhas) > 1 else str(g + 1)
            resto = m.restantes_no_capitulo(n)
            extra = f'  ·  {resto} página{"s" if resto != 1 else ""} restante{"s" if resto != 1 else ""} no capítulo' \
                if m.tipo == 'epub' and resto else ''
            self.rotulo.setText(f'Página {pags} de {t}{extra}')
        else:
            self.slider.setEnabled(False)
            self.rotulo.setText(f'{int(m.progresso(n) * 100)}%  ·  paginando…')


# ---------------------------------------------------------------- janela do leitor

class JanelaLeitor(QMainWindow):
    def __init__(self, bib, ident, biblioteca=None):
        super().__init__()
        self.bib, self.ident, self.biblioteca = bib, ident, biblioteca
        l = bib.livros[ident]
        caminho = bib.caminho(ident)
        if not caminho or not os.path.exists(caminho):
            raise D.ErroLivro(f'O arquivo de “{l["titulo"]}” sumiu da biblioteca.')
        self.m = abrir_modelo(l['tipo'], caminho)
        self.tema = tema_efetivo()
        self.historico = []
        self.bolha = None
        self.setWindowTitle(l.get('titulo', nome_app()))
        self.resize(*cfg().get('tam_leitor', [1180, 780]))
        self._montar()
        self._menus()
        self.area.configurar()
        self.m.ir(l.get('posicao'))
        if not l.get('aberto'):
            bib.atualizar(ident, aberto=time.time())
        self.salvar_timer = QTimer(self, singleShot=True, interval=700)
        self.salvar_timer.timeout.connect(self.salvar_posicao)
        self.paginador = QTimer(self, interval=0)
        self.paginador.timeout.connect(self._paginar)
        self.paginador.start()
        self.aplicar_tema()
        self.atualizar()

    # ---------- montagem
    def _montar(self):
        raiz = QWidget()
        raiz.setObjectName('raiz')
        v = QVBoxLayout(raiz)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        barra = QWidget()
        barra.setObjectName('barra')
        barra.setAttribute(Qt.WA_StyledBackground, True)
        barra.setFixedHeight(44)
        hb = QHBoxLayout(barra)
        hb.setContentsMargins(10, 4, 12, 4)
        hb.setSpacing(2)
        self.b_biblioteca = Botao('grade', 'Biblioteca (⇧⌘L)', self.mostrar_biblioteca)
        self.b_indice = Botao('indice', 'Índice (⇧⌘T)', self.abrir_indice)
        self.b_notas = Botao('notas', 'Notas e Destaques (⇧⌘N)', self.alternar_notas)
        for b in (self.b_biblioteca, self.b_indice, self.b_notas):
            hb.addWidget(b)
        self.b_voltar = QPushButton('‹ Voltar')
        self.b_voltar.setObjectName('voltar')
        self.b_voltar.setFlat(True)
        self.b_voltar.setCursor(Qt.PointingHandCursor)
        self.b_voltar.clicked.connect(self.voltar_historico)
        self.b_voltar.hide()
        hb.addWidget(self.b_voltar)
        hb.addStretch(1)
        self.titulo = QLabel('')
        self.titulo.setObjectName('titulo')
        self.titulo.setAlignment(Qt.AlignCenter)
        self.titulo.setFont(fonte(13, QFont.DemiBold))
        hb.addWidget(self.titulo, 3)
        hb.addStretch(1)
        self.b_aa = Botao('Aa', 'Aparência (fonte, tamanho e tema)', self.abrir_aa)
        self.b_busca = Botao('busca', 'Buscar no Livro (⌘F)', lambda: self.abrir_busca())
        self.b_marcador = Botao('marcador', 'Adicionar Marcador (⌘D)', self.alternar_marcador)
        for b in (self.b_aa, self.b_busca, self.b_marcador):
            hb.addWidget(b)
        v.addWidget(barra)
        self.barra = barra
        meio = QWidget()
        hm = QHBoxLayout(meio)
        hm.setContentsMargins(0, 0, 0, 0)
        hm.setSpacing(0)
        self.notas = PainelNotas(self)
        self.notas.hide()
        hm.addWidget(self.notas)
        col = QWidget()
        vc = QVBoxLayout(col)
        vc.setContentsMargins(0, 0, 0, 0)
        vc.setSpacing(0)
        self.area = AreaLeitura(self, self.m)
        self.area.mudou.connect(self.atualizar)
        self.area.selecionou.connect(lambda loc, r: self._abrir_bolha(BolhaSelecao(self, loc), r))
        self.area.clicou_destaque.connect(lambda d, r: self._abrir_bolha(BolhaSelecao(self, d['loc'], d), r))
        self.area.clicou_nota.connect(self.editar_nota)
        vc.addWidget(self.area, 1)
        self.regua = Regua(self)
        vc.addWidget(self.regua)
        hm.addWidget(col, 1)
        v.addWidget(meio, 1)
        self.setCentralWidget(raiz)
        self.regua.installEventFilter(self)
        self.area.installEventFilter(self)
        self._regua_visivel = False
        self.regua.slider.setVisible(False)

    def _menus(self):
        b = self.menuBar()
        self.acoes = {}

        def acao(m, nome, tecla, f, chave=None, marcavel=False, teclas=()):
            a = QAction(nome, self)
            if tecla:
                a.setShortcuts([QKeySequence(tecla)] + [QKeySequence(x) for x in teclas])
            a.setCheckable(marcavel)
            a.triggered.connect(f)
            m.addAction(a)
            if chave:
                self.acoes[chave] = a
            return a
        m = b.addMenu('Arquivo')
        acao(m, 'Adicionar à Biblioteca…', 'Ctrl+Shift+A', lambda: self.biblioteca and self.biblioteca.adicionar())
        m.addSeparator()
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        m = b.addMenu('Editar')
        acao(m, 'Copiar', 'Ctrl+C', self.copiar, teclas=('Ctrl+Insert',))
        m.addSeparator()
        acao(m, 'Buscar no Livro…', 'Ctrl+F', lambda: self.abrir_busca(), 'buscar')
        m = b.addMenu('Visualizar')
        acao(m, 'Índice', 'Ctrl+Shift+T', self.abrir_indice, 'indice')
        acao(m, 'Notas e Destaques', 'Ctrl+Shift+N', self.alternar_notas, 'notas', marcavel=True)
        m.addSeparator()
        acao(m, 'Aumentar Tamanho da Fonte', 'Ctrl++', self.aumentar, 'aumentar', teclas=('Ctrl+=',))
        acao(m, 'Diminuir Tamanho da Fonte', 'Ctrl+-', self.diminuir, 'diminuir')
        acao(m, 'Tamanho Padrão', 'Ctrl+0', lambda: self._tam(TAM_PADRAO))
        m.addSeparator()
        tm = m.addMenu('Tema')
        grupo = QActionGroup(self)
        self.a_temas = {}
        for k in ORDEM_TEMAS:
            a = acao(tm, TEMAS[k]['nome'], None, lambda _, k=k: self.mudar_tema(k), marcavel=True)
            grupo.addAction(a)
            self.a_temas[k] = a
        acao(m, 'Duas Páginas Lado a Lado', None, lambda: self.alternar_opcao('duas'), 'duas', marcavel=True)
        m.addSeparator()
        acao(m, 'Entrar em Tela Cheia', 'Ctrl+Meta+F', self.alternar_tela_cheia)
        m = b.addMenu('Ir')
        acao(m, 'Página Seguinte', None, self.proxima)
        acao(m, 'Página Anterior', None, self.anterior)
        acao(m, 'Início', None, lambda: self.ir_global(0, marcar_historico=True))
        acao(m, 'Voltar', 'Ctrl+[', self.voltar_historico)
        m = b.addMenu('Marcadores')
        acao(m, 'Adicionar Marcador', 'Ctrl+D', self.alternar_marcador, 'marcador')
        acao(m, 'Mostrar Todos os Marcadores', None, lambda: (self.alternar_notas(True), self.notas.mostrar('marcadores')))
        m = b.addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)
        acao(m, 'Biblioteca', 'Ctrl+Shift+L', self.mostrar_biblioteca)

    # ---------- dados do livro
    def livro(self):
        return self.bib.livros.get(self.ident, {})

    def destaques(self):
        return self.livro().get('destaques', [])

    def estilo(self):
        return D.Estilo(cfg().get('fonte', ''), TAMANHOS[self.tam_indice()], 150, cfg().get('justificar', True))

    def tam_indice(self):
        return max(0, min(len(TAMANHOS) - 1, int(cfg().get('tam', TAM_PADRAO))))

    # ---------- aparência
    def aplicar_tema(self):
        self.tema = tema_efetivo()
        t = TEMAS[self.tema]
        self.setStyleSheet(f"""
            QWidget#raiz {{ background: {t['fundo']}; }}
            QWidget#barra {{ background: {t['fundo']}; border-bottom: 1px solid {t['linha']}; }}
            QLabel#titulo {{ color: {t['sub']}; }}
            QLabel#rotulo-regua {{ color: {t['sub']}; font-size: 11px; }}
            QToolButton {{ border: none; border-radius: 6px; }}
            QToolButton:hover {{ background: {css(QColor(128, 128, 128, 40))}; }}
            QToolButton:checked {{ background: {css(QColor(128, 128, 128, 55))}; }}
            QPushButton#voltar {{ color: {t['link']}; border: none; font-size: 13px; padding: 2px 8px; }}
            Regua {{ background: {t['fundo']}; }}
            QFrame#painel-notas {{ background: {t['barra']}; border-right: 1px solid {t['linha']}; }}
            QLabel#cab-notas {{ color: {t['texto']}; }}
            QLabel#vazio-notas {{ color: {t['sub']}; font-size: 13px; }}
            QListWidget#lista-notas {{ background: transparent; border: none; outline: none; }}
            QPushButton#aba {{ color: {t['texto']}; border: 1px solid {t['linha']}; padding: 4px; font-size: 12px;
                background: transparent; }}
            QPushButton#aba:checked {{ background: {css(QColor(128, 128, 128, 60))}; }}
            QSlider#regua::groove:horizontal {{ height: 3px; background: {t['linha']}; border-radius: 1px; }}
            QSlider#regua::sub-page:horizontal {{ background: {t['sub']}; border-radius: 1px; }}
            QSlider#regua::handle:horizontal {{ background: {'#ffffff' if not t['escuro'] else '#d0d0d2'};
                border: 1px solid {css(QColor(0, 0, 0, 60))}; width: 14px; height: 14px; margin: -6px 0;
                border-radius: 7px; }}
        """)
        for b in self.barra.findChildren(Botao):
            b.pintar(QColor(t['sub']))
        self.b_marcador.pintar(QColor('#ff3b30') if self.marcador_visivel() else QColor(t['sub']),
                               'marcador-cheio' if self.marcador_visivel() else 'marcador')
        for k, a in getattr(self, 'a_temas', {}).items():
            a.setChecked(k == cfg().get('tema', 'original'))
        self.notas.lista.viewport().update()
        self.area.update()

    def mudar_tema(self, k):
        mudar_cfg(tema=k)
        for j in list(JANELAS.values()) or [self]:
            j.aplicar_tema()
        if self not in JANELAS.values():
            self.aplicar_tema()

    def mudar_fonte(self, fam):
        mudar_cfg(fonte=fam)
        self._relayout_todas()

    def _tam(self, n):
        mudar_cfg(tam=max(0, min(len(TAMANHOS) - 1, n)))
        self._relayout_todas()

    def aumentar(self):
        if self.m.tipo == 'epub':
            self._tam(self.tam_indice() + 1)

    def diminuir(self):
        if self.m.tipo == 'epub':
            self._tam(self.tam_indice() - 1)

    def alternar_opcao(self, chave):
        mudar_cfg(**{chave: not cfg().get(chave, True)})
        self._relayout_todas()

    def _relayout_todas(self):
        for j in set(list(JANELAS.values()) + [self]):
            if j.area.configurar():
                j.recomecar_paginacao()
            j.atualizar()

    def recomecar_paginacao(self):
        self.paginador.start()

    def _paginar(self):
        if self.m.paginar_passo():
            self.paginador.stop()
        self.regua.atualizar()
        if self.m.total() is not None:
            self.area.update()

    # ---------- navegação
    def proxima(self):
        n = self.area.colunas()
        fim = self.m.no_fim(n)
        if not fim and self.m.avancar(n):
            self.area.busca = None
            self.atualizar()
            if self.m.no_fim(n) and self.livro().get('estado') != 'concluido':
                self.bib.marcar(self.ident, 'concluido')     # chegou ao fim lendo: vai para Concluídos
                self.salvar_posicao()

    def anterior(self):
        if self.m.voltar(self.area.colunas()):
            self.area.busca = None
            self.atualizar()

    def _guardar_historico(self):
        self.historico.append(self.m.posicao())
        del self.historico[:-30]
        self.b_voltar.show()

    def voltar_historico(self):
        if self.historico:
            self.m.ir(self.historico.pop())
            self.b_voltar.setVisible(bool(self.historico))
            self.atualizar()

    def ir(self, pos, marcar_historico=False):
        if marcar_historico:
            self._guardar_historico()
        self.m.ir(pos)
        self.atualizar()

    def ir_global(self, n, marcar_historico=False):
        if self.m.total() is None:
            return
        if marcar_historico:
            self._guardar_historico()
        self.m.ir_global(max(0, min(n, self.m.total() - 1)))
        self.atualizar()

    def seguir_link(self, cap, href):
        alvo = self.m.ep.capitulo_de_href(cap, href)
        if alvo is None:
            if href.startswith(('http://', 'https://', 'mailto:')):
                QDesktopServices.openUrl(QUrl(href))
            return
        self._guardar_historico()
        self.m.ir_capitulo(*alvo)
        self.atualizar()

    def mostrar_resultado(self, pos, loc):
        if not self.area.busca:
            self._guardar_historico()
        self.m.ir(pos)
        self.area.busca = loc
        self.atualizar()

    def atualizar(self):
        l = self.livro()
        n = self.area.colunas()
        if self.m.tipo == 'epub':
            self.titulo.setText(f'{l.get("titulo", "")}  —  {self.m.rotulo()}' if self.m.rotulo() else l.get('titulo', ''))
        else:
            self.titulo.setText(l.get('titulo', ''))
        self.regua.atualizar()
        t = TEMAS[self.tema]
        marc = self.marcador_visivel()
        self.b_marcador.pintar(QColor('#ff3b30') if marc else QColor(t['sub']), 'marcador-cheio' if marc else 'marcador')
        if 'marcador' in self.acoes:
            self.acoes['marcador'].setText('Remover Marcador' if marc else 'Adicionar Marcador')
        self.acoes['aumentar'].setEnabled(self.m.tipo == 'epub' and self.tam_indice() < len(TAMANHOS) - 1)
        self.acoes['diminuir'].setEnabled(self.m.tipo == 'epub' and self.tam_indice() > 0)
        self.acoes['duas'].setChecked(cfg().get('duas', True))
        self.area.update()
        self._progresso = self.m.progresso(n)
        self.salvar_timer.start()

    def salvar_posicao(self):
        if self.ident in self.bib.livros:
            self.bib.guardar_posicao(self.ident, self.m.posicao(), self.m.progresso(self.area.colunas()))
            if self.biblioteca:
                self.biblioteca.recarregar()

    # ---------- marcadores e destaques
    def marcador_visivel(self):
        n = self.area.colunas() if hasattr(self, 'area') else 1
        return any(self.m.visivel(mk['posicao'], n) for mk in self.livro().get('marcadores', []))

    def alternar_marcador(self):
        n = self.area.colunas()
        for mk in self.livro().get('marcadores', []):
            if self.m.visivel(mk['posicao'], n):
                self.bib.tirar_marcador(self.ident, mk['id'])
                break
        else:
            pos = self.m.posicao()
            trecho = ''
            if self.m.tipo == 'epub':
                f = self.m.folhas(1)[0]
                trecho = self.m.pg.texto(f[0], self.m.ancora, min(self.m.ancora + 140, self.m.pg.fim_da_pagina(*f)))
                trecho = ' '.join(trecho.split())[:120] + '…'
            g = self.m.global_(*self.m.folhas(1)[0])
            rot = f'{self.m.rotulo()}' + (f' · Página {g + 1}' if g is not None else '')
            self.bib.alternar_marcador(self.ident, pos, rot)
            mk = self.livro()['marcadores'][-1]
            mk['texto'] = trecho
            self.bib.gravar()
        self.atualizar_notas()

    def destacar(self, loc, cor):
        mudar_cfg(ultima_cor=cor)
        rot = self.m.rotulo(loc['cap']) if self.m.tipo == 'epub' else f'Página {loc["pag"] + 1}'
        d = self.bib.adicionar_destaque(self.ident, loc, self.m.texto(loc), cor, '', rot)
        self.area.limpar_selecao()
        self.atualizar_notas()
        return d

    def editar_nota(self, d, r):
        self._abrir_bolha(BolhaNota(self, d), r)

    def atualizar_notas(self):
        self.notas.encher()
        self.atualizar()

    def copiar(self):
        s = self.area.sel
        if s and s[1] != s[2]:
            a, b = sorted(s[1:])
            loc = dict(cap=s[0], ini=a, fim=b) if self.m.tipo == 'epub' else dict(pag=s[0], ini=a, fim=b)
            QApplication.clipboard().setText(self.m.texto(loc))

    # ---------- bolhas e painéis
    def _abrir_bolha(self, b, ancora):
        if self.bolha is not None and self.bolha is not b:
            try:
                self.bolha.close()
            except RuntimeError:
                pass
        self.bolha = b
        b.abrir(ancora)
        return b

    def abrir_aa(self):
        return self._abrir_bolha(BolhaAa(self), self.b_aa)

    def abrir_indice(self):
        return self._abrir_bolha(BolhaIndice(self), self.b_indice)

    def abrir_busca(self, termo=''):
        return self._abrir_bolha(BolhaBusca(self, termo), self.b_busca)

    def alternar_notas(self, mostrar=None):
        v = (not self.notas.isVisible()) if mostrar is None else bool(mostrar)
        self.notas.setVisible(v)
        self.acoes['notas'].setChecked(v)
        if v:
            self.notas.encher()

    def mostrar_biblioteca(self):
        if self.biblioteca:
            self.biblioteca.show()
            self.biblioteca.raise_()
            self.biblioteca.activateWindow()

    def alternar_tela_cheia(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def regua_visivel(self):
        return self._regua_visivel

    def eventFilter(self, obj, e):
        if e.type() == QEvent.MouseMove or e.type() == QEvent.Enter or e.type() == QEvent.Leave:
            if obj is self.regua:
                perto = e.type() != QEvent.Leave
            else:
                perto = e.type() != QEvent.Leave and hasattr(e, 'pos') and e.pos().y() > self.area.height() - 70
            if perto != self._regua_visivel and self.m.total():
                self._regua_visivel = perto
                self.regua.slider.setVisible(perto)
                self.area.update()
        return False

    def closeEvent(self, e):
        self.salvar_posicao()
        mudar_cfg(tam_leitor=[self.width(), self.height()])
        if JANELAS.get(self.ident) is self:
            JANELAS.pop(self.ident, None)
        super().closeEvent(e)


# ---------------------------------------------------------------- início

BIBLIOTECA = []


def janela_biblioteca(bib=None):
    if not BIBLIOTECA:
        BIBLIOTECA.append(JanelaBiblioteca(bib))
    return BIBLIOTECA[0]


def abrir_arquivos(caminhos, bib=None):
    """"Abrir com": o livro entra na biblioteca (se ainda não estiver) e abre no leitor."""
    j = janela_biblioteca(bib)
    ultimo = None
    for c in caminhos:
        try:
            ident = j.bib.importar(c)
        except (D.ErroLivro, OSError) as e:
            QMessageBox.warning(j, nome_app(), str(e))
            continue
        j.encher_grade()
        ultimo = j.abrir_livro(ident)
    return ultimo


def main():
    if '--version' in sys.argv:
        print(f'{APP_ID} {__version__}')
        return
    arqs = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith('-') and os.path.isfile(a)]
    pedido = {'abrir': arqs}
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    s = QLocalSocket()
    s.connectToServer(servidor())
    if s.waitForConnected(300):
        s.write(json.dumps(pedido).encode() + b'\n')
        s.waitForBytesWritten(1000)
        s.disconnectFromServer()
        return
    QLocalServer.removeServer(servidor())
    srv = QLocalServer()
    srv.listen(servidor())
    app.setApplicationName(nome_app())
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme(APP_ID))
    app.setPalette(paleta())
    app.setQuitOnLastWindowClosed(True)
    if macmenu:
        macmenu.instalar(app)
    bib = D.Biblioteca()

    def atender(p):
        j = janela_biblioteca(bib)
        if p.get('abrir'):
            if not j.isVisible() and not JANELAS:
                j.show()
            abrir_arquivos(p['abrir'], bib)
        else:
            j.show()
            j.raise_()
            j.activateWindow()

    def chegou():
        c = srv.nextPendingConnection()

        def ler():
            if c.canReadLine():
                try:
                    atender(json.loads(bytes(c.readLine()).decode()))
                except ValueError:
                    atender({})
        c.readyRead.connect(ler)
        if c.bytesAvailable():
            ler()
    srv.newConnection.connect(chegou)
    app._srv = srv
    atender(pedido)
    # --mostrar aa|indice|notas|busca=termo: abre a bolha ou o painel no leitor (capturas de tela e testes manuais)
    mostrar = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--mostrar=')), '')
    if mostrar and JANELAS:
        r = list(JANELAS.values())[-1]
        acoes = {'aa': r.abrir_aa, 'indice': r.abrir_indice, 'notas': lambda: r.alternar_notas(True)}
        f = acoes.get(mostrar) or (lambda: r.abrir_busca(mostrar.partition(':')[2])
                                   if mostrar.startswith('busca:') else None)
        QTimer.singleShot(1500, f)
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
