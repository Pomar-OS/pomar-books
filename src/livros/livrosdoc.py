"""Livros: o motor (sem janelas), para ser testado sozinho.

- Biblioteca: cópias dos livros em ~/.local/share/pomar/livros/arquivos, índice em biblioteca.json (gravação
  atômica), capas em capas/ (cache). Remover manda a cópia para a Lixeira (kioclient5 ou gio), nunca apaga.
- EPUB: o zip é lido aqui mesmo (container.xml → OPF → manifesto, spine, índice nav/NCX, capa). Cada capítulo vira
  um QTextDocument paginado (setPageSize): o Qt quebra as linhas entre as páginas como na impressão.
- PDF: o mesmo motor da Pré-Visualização (python3-poppler-qt5).
Posições: EPUB {'cap': i, 'pos': caractere no capítulo}; PDF {'pag': n}. Destaques: EPUB {cap, ini, fim} em
caracteres; PDF {pag, ini, fim} em palavras da página.
"""
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import time
import unicodedata
import uuid
import zipfile
import xml.etree.ElementTree as ET
from html import unescape
from html.parser import HTMLParser
from urllib.parse import unquote

from PyQt5.QtCore import QPointF, QRectF, QSizeF, Qt, QUrl
from PyQt5.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QImage, QLinearGradient, QPainter, QPalette,
                         QPen, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat,
                         QTextOption)

try:
    from popplerqt5 import Poppler
except ImportError:             # sem python3-poppler-qt5 os PDFs não entram na biblioteca
    Poppler = None

__version__ = '1.0'
TIPOS = {'.epub': 'epub', '.pdf': 'pdf'}
ESTADOS = ('quero', 'concluido')
CAPA_ALT = 600                  # altura da capa no cache (px)


class ErroLivro(Exception):
    pass


def pdf_disponivel():
    return Poppler is not None


def sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(c) != 'Mn')


def dobrar(s):
    """Minúsculas sem acento, caractere por caractere (o comprimento não muda: as posições continuam valendo)."""
    out = []
    for c in s:
        d = unicodedata.normalize('NFD', c.lower())
        out.append(d[0] if d else c)
    return ''.join(out)


def tipo_de(caminho):
    t = TIPOS.get(os.path.splitext(caminho)[1].lower())
    if t:
        return t
    try:
        with open(caminho, 'rb') as f:
            ini = f.read(64)
    except OSError:
        return None
    if ini.startswith(b'%PDF-'):
        return 'pdf'
    if ini.startswith(b'PK') and b'mimetypeapplication/epub+zip' in ini:
        return 'epub'
    return None


def dir_dados():
    d = os.environ.get('POMAR_LIVROS_DADOS')
    if not d:
        base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
        d = os.path.join(base, 'pomar', 'livros')
    for s in ('', 'arquivos', 'capas'):
        os.makedirs(os.path.join(d, s), exist_ok=True)
    return d


def mandar_para_lixeira(caminho):
    """Lixeira do sistema (a mesma do app Arquivos): kioclient5, ou gio. Devolve True se o arquivo saiu do lugar."""
    for cmd in (['kioclient5', '--noninteractive', 'move', caminho, 'trash:/'], ['gio', 'trash', caminho]):
        if not shutil.which(cmd[0]):
            continue
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.SubprocessError):
            continue
        if not os.path.exists(caminho):
            return True
    return False


_real_lixeira = mandar_para_lixeira     # os testes trocam mandar_para_lixeira; esta fica para testar a de verdade


def hash_arquivo(caminho):
    h = hashlib.sha1()
    with open(caminho, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- biblioteca

class Biblioteca:
    VISTAS = ('lendo', 'biblioteca', 'quero', 'concluidos', 'livros', 'pdfs')

    def __init__(self, pasta=None):
        self.dir = pasta or dir_dados()
        for s in ('arquivos', 'capas'):
            os.makedirs(os.path.join(self.dir, s), exist_ok=True)
        self.arq = os.path.join(self.dir, 'biblioteca.json')
        self.livros, self.colecoes = {}, []
        self.carregar()

    # ---------- disco
    def carregar(self):
        try:
            with open(self.arq, encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        self.livros = d.get('livros') if isinstance(d.get('livros'), dict) else {}
        self.colecoes = d.get('colecoes') if isinstance(d.get('colecoes'), list) else []
        try:
            self.mtime = os.path.getmtime(self.arq)
        except OSError:
            self.mtime = 0

    def gravar(self):
        tmp = self.arq + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'versao': 1, 'livros': self.livros, 'colecoes': self.colecoes}, f, ensure_ascii=False,
                      indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.arq)
        self.mtime = os.path.getmtime(self.arq)

    def mudou_no_disco(self):
        try:
            return os.path.getmtime(self.arq) != self.mtime
        except OSError:
            return False

    # ---------- livros
    def caminho(self, ident):
        l = self.livros.get(ident)
        return os.path.join(self.dir, 'arquivos', l['arquivo']) if l else None

    def importar(self, caminho):
        """Copia o livro para a biblioteca e devolve o id (o mesmo arquivo de novo devolve o id que já existe)."""
        caminho = os.path.abspath(caminho)
        tipo = tipo_de(caminho)
        if tipo is None:
            raise ErroLivro('Só livros EPUB e documentos PDF podem entrar na biblioteca.')
        if tipo == 'pdf' and Poppler is None:
            raise ErroLivro('Falta o pacote python3-poppler-qt5 para abrir PDFs.')
        ident = hash_arquivo(caminho)
        if ident in self.livros and os.path.exists(self.caminho(ident)):
            return ident
        try:
            meta = Epub(caminho).metadados() if tipo == 'epub' else Pdf(caminho).metadados()
        except ErroLivro:
            raise
        except Exception as e:
            raise ErroLivro(f'Não foi possível ler “{os.path.basename(caminho)}”: {e}')
        nome = f'{ident}.{tipo}'
        destino = os.path.join(self.dir, 'arquivos', nome)
        shutil.copyfile(caminho, destino + '.tmp')
        os.replace(destino + '.tmp', destino)
        titulo = meta.get('titulo') or os.path.splitext(os.path.basename(caminho))[0].replace('_', ' ')
        self.livros[ident] = dict(id=ident, tipo=tipo, arquivo=nome, titulo=titulo, autor=meta.get('autor', ''),
                                  origem=os.path.basename(caminho), adicionado=time.time(), aberto=0,
                                  progresso=0.0, posicao=None, estado=None, marcadores=[], destaques=[])
        self.gravar()
        return ident

    def remover(self, ident):
        """Manda a cópia para a Lixeira e tira o livro do índice. False se a Lixeira falhou (nada muda)."""
        c = self.caminho(ident)
        if c and os.path.exists(c) and not mandar_para_lixeira(c):
            return False
        self.livros.pop(ident, None)
        for col in self.colecoes:
            col['livros'] = [x for x in col.get('livros', []) if x != ident]
        cp = os.path.join(self.dir, 'capas', ident + '.png')
        if os.path.exists(cp):
            os.remove(cp)             # é só cache, refeito a partir do livro
        self.gravar()
        return True

    def lista(self, vista='biblioteca', busca='', ordem='recentes'):
        ls = list(self.livros.values())
        if vista == 'lendo':
            ls = [l for l in ls if l.get('aberto') and l.get('estado') != 'concluido']
        elif vista == 'quero':
            ls = [l for l in ls if l.get('estado') == 'quero']
        elif vista == 'concluidos':
            ls = [l for l in ls if l.get('estado') == 'concluido']
        elif vista == 'livros':
            ls = [l for l in ls if l['tipo'] == 'epub']
        elif vista == 'pdfs':
            ls = [l for l in ls if l['tipo'] == 'pdf']
        elif vista.startswith('col:'):
            col = self.colecao(vista[4:])
            ids = col.get('livros', []) if col else []
            ls = [self.livros[i] for i in ids if i in self.livros]
        if busca:
            b = sem_acento(busca)
            ls = [l for l in ls if b in sem_acento(l.get('titulo', '') + ' ' + l.get('autor', ''))]
        if ordem == 'titulo':
            ls.sort(key=lambda l: sem_acento(re.sub(r'^(o|a|os|as|the|um|uma)\s+', '', l.get('titulo', ''), flags=re.I)))
        elif ordem == 'autor':
            ls.sort(key=lambda l: (sem_acento(sobrenome(l.get('autor', ''))) or '\uffff', sem_acento(l.get('titulo', ''))))
        elif ordem == 'manual' and vista.startswith('col:'):
            pass
        else:   # recentes: aberto por último, depois adicionado
            ls.sort(key=lambda l: max(l.get('aberto') or 0, l.get('adicionado') or 0), reverse=True)
        return ls

    def marcar(self, ident, estado):
        l = self.livros[ident]
        l['estado'] = estado if estado in ESTADOS else None
        if estado == 'concluido':
            l['concluido_em'] = time.time()
        self.gravar()

    def atualizar(self, ident, **k):
        self.livros[ident].update(k)
        self.gravar()

    def guardar_posicao(self, ident, posicao, progresso):
        l = self.livros[ident]
        l['posicao'] = posicao
        l['progresso'] = round(max(0.0, min(1.0, float(progresso))), 4)
        l['aberto'] = time.time()
        self.gravar()

    # ---------- marcadores e destaques
    def alternar_marcador(self, ident, posicao, rotulo=''):
        """Liga/desliga o marcador nessa posição. Devolve True se ficou marcado."""
        ms = self.livros[ident].setdefault('marcadores', [])
        for m in ms:
            if m['posicao'] == posicao:
                ms.remove(m)
                self.gravar()
                return False
        ms.append(dict(id=uuid.uuid4().hex[:10], posicao=posicao, rotulo=rotulo, ts=time.time()))
        self.gravar()
        return True

    def tirar_marcador(self, ident, mid):
        l = self.livros[ident]
        l['marcadores'] = [m for m in l.get('marcadores', []) if m['id'] != mid]
        self.gravar()

    def adicionar_destaque(self, ident, loc, texto, cor='amarelo', nota='', rotulo=''):
        d = dict(id=uuid.uuid4().hex[:10], loc=loc, texto=texto, cor=cor, nota=nota, rotulo=rotulo, ts=time.time())
        self.livros[ident].setdefault('destaques', []).append(d)
        self.gravar()
        return d

    def mudar_destaque(self, ident, did, **k):
        for d in self.livros[ident].get('destaques', []):
            if d['id'] == did:
                d.update(k)
                d['ts'] = time.time()
        self.gravar()

    def tirar_destaque(self, ident, did):
        l = self.livros[ident]
        l['destaques'] = [d for d in l.get('destaques', []) if d['id'] != did]
        self.gravar()

    # ---------- coleções
    def colecao(self, cid):
        for c in self.colecoes:
            if c['id'] == cid:
                return c
        return None

    def nova_colecao(self, nome='Nova Coleção'):
        nomes = {c['nome'] for c in self.colecoes}
        base, n = (nome.strip() or 'Nova Coleção'), 2
        nome = base
        while nome in nomes:
            nome = f'{base} {n}'
            n += 1
        c = dict(id=uuid.uuid4().hex[:8], nome=nome, livros=[])
        self.colecoes.append(c)
        self.gravar()
        return c['id']

    def renomear_colecao(self, cid, nome):
        c = self.colecao(cid)
        if c and nome.strip():
            c['nome'] = nome.strip()
            self.gravar()

    def apagar_colecao(self, cid):
        """Apaga só a coleção; os livros continuam na biblioteca."""
        self.colecoes = [c for c in self.colecoes if c['id'] != cid]
        self.gravar()

    def adicionar_a_colecao(self, cid, ids):
        c = self.colecao(cid)
        if not c:
            return
        for i in ids:
            if i in self.livros and i not in c['livros']:
                c['livros'].append(i)
        self.gravar()

    def tirar_da_colecao(self, cid, ids):
        c = self.colecao(cid)
        if c:
            c['livros'] = [x for x in c['livros'] if x not in set(ids)]
            self.gravar()

    def contagem(self, vista):
        return len(self.lista(vista))

    # ---------- capas
    def capa(self, ident):
        """QImage da capa (do EPUB, ou a primeira página do PDF, ou uma desenhada), com cache em PNG."""
        cp = os.path.join(self.dir, 'capas', ident + '.png')
        img = QImage(cp) if os.path.exists(cp) else QImage()
        if not img.isNull():
            return img
        l = self.livros.get(ident)
        if not l:
            return QImage()
        img = None
        try:
            if l['tipo'] == 'epub':
                img = Epub(self.caminho(ident)).capa()
            elif Poppler is not None:
                img = Pdf(self.caminho(ident)).capa()
        except Exception:
            img = None
        if img is None or img.isNull():
            img = capa_desenhada(l.get('titulo', ''), l.get('autor', ''))
        if img.height() > CAPA_ALT:
            img = img.scaledToHeight(CAPA_ALT, Qt.SmoothTransformation)
        img.save(cp + '.tmp.png', 'PNG')
        os.replace(cp + '.tmp.png', cp)
        return img


def sobrenome(autor):
    a = (autor or '').split(',')[0].strip() if ',' in (autor or '') else (autor or '').strip()
    if ',' in (autor or ''):
        return a
    partes = a.split()
    return partes[-1] if partes else ''


PALETA_CAPAS = [('#1f4e5f', '#0e2a35'), ('#7a2e2e', '#43161a'), ('#3d5a3a', '#1f331f'), ('#5b4a8a', '#2d2350'),
                ('#8a5a2b', '#4d2f12'), ('#2f3f6b', '#161f3b'), ('#6b2f55', '#3a1530'), ('#4a4a4a', '#222222')]


def capa_desenhada(titulo, autor, w=400, h=600):
    """Capa para livros sem imagem: fundo em degradê com título e autor em serifa, como uma capa de tecido."""
    n = int(hashlib.md5((titulo or '?').encode()).hexdigest()[:4], 16) % len(PALETA_CAPAS)
    a, b = PALETA_CAPAS[n]
    img = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor(a))
    g.setColorAt(1, QColor(b))
    p.fillRect(0, 0, w, h, g)
    p.setPen(QPen(QColor(255, 255, 255, 70), 2))
    p.drawRect(QRectF(22, 22, w - 44, h - 44))
    p.setPen(QColor(255, 255, 255, 235))
    f = QFont('Serif')
    f.setStyleHint(QFont.Serif)
    f.setPixelSize(40)
    f.setWeight(QFont.DemiBold)
    p.setFont(f)
    p.drawText(QRectF(44, 90, w - 88, h * 0.5), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, titulo or 'Sem Título')
    f.setPixelSize(24)
    f.setWeight(QFont.Normal)
    f.setItalic(True)
    p.setFont(f)
    p.setPen(QColor(255, 255, 255, 190))
    p.drawText(QRectF(44, h - 170, w - 88, 110), Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap, autor or '')
    p.end()
    return img


# ---------------------------------------------------------------- EPUB

def _local(tag):
    return tag.rpartition('}')[2] if isinstance(tag, str) else ''


def _texto_xml(e):
    return ' '.join(''.join(e.itertext()).split()) if e is not None else ''


def _xml(dados):
    """ElementTree tolerante: tira o DOCTYPE e troca entidades HTML (&nbsp;) que o XML não conhece."""
    if isinstance(dados, bytes):
        dados = dados.decode('utf-8', 'replace')
    dados = re.sub(r'<!DOCTYPE[^>]*>', '', dados, flags=re.I)
    dados = re.sub(r'&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)(\w+);',
                   lambda m: unescape(m.group(0)) if unescape(m.group(0)) != m.group(0) else '', dados)
    return ET.fromstring(dados.encode('utf-8'))


def juntar(base, href):
    href = unquote((href or '').split('#')[0])
    if not href:
        return base
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), href)).lstrip('/')


class _LeitorNav(HTMLParser):
    """Índice do EPUB 3 (<nav epub:type="toc">): [(título, href, nível)]."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dentro, self.nav_nivel, self.nivel = False, 0, 0
        self.itens, self.atual = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'nav':
            tipo = a.get('epub:type', '') or a.get('type', '') or a.get('role', '')
            if not self.dentro and ('toc' in tipo or not self.itens and 'landmarks' not in tipo and 'page-list' not in tipo):
                self.dentro, self.nav_nivel, self.nivel = True, 1, 0
            elif self.dentro:
                self.nav_nivel += 1
        elif self.dentro:
            if tag == 'ol':
                self.nivel += 1
            elif tag == 'a' and a.get('href'):
                self.atual = [a['href'], '']

    def handle_endtag(self, tag):
        if not self.dentro:
            return
        if tag == 'nav':
            self.nav_nivel -= 1
            if self.nav_nivel <= 0:
                self.dentro = False
        elif tag == 'ol':
            self.nivel -= 1
        elif tag == 'a' and self.atual:
            t = ' '.join(self.atual[1].split())
            if t:
                self.itens.append((t, self.atual[0], max(0, self.nivel - 1)))
            self.atual = None

    def handle_data(self, d):
        if self.atual is not None:
            self.atual[1] += d


class Epub:
    def __init__(self, caminho):
        self.caminho = caminho
        try:
            self.z = zipfile.ZipFile(caminho)
        except (zipfile.BadZipFile, OSError) as e:
            raise ErroLivro(f'EPUB danificado: {e}')
        self.nomes = set(self.z.namelist())
        try:
            cont = _xml(self.z.read('META-INF/container.xml'))
            rf = next(e for e in cont.iter() if _local(e.tag) == 'rootfile')
            self.opf = rf.get('full-path')
            opf = _xml(self.z.read(self.opf))
        except (KeyError, StopIteration, ET.ParseError) as e:
            raise ErroLivro(f'EPUB sem OPF válido: {e}')
        self._ler_opf(opf)
        self._indice = None
        self._textos = {}

    def _ler_opf(self, opf):
        meta = next((e for e in opf if _local(e.tag) == 'metadata'), None)
        self.titulo = self.autor = self.idioma = ''
        self.meta_capa = None
        autores = []
        if meta is not None:
            for e in meta.iter():
                t = _local(e.tag)
                if t == 'title' and not self.titulo:
                    self.titulo = _texto_xml(e)
                elif t == 'creator':
                    autores.append(_texto_xml(e))
                elif t == 'language' and not self.idioma:
                    self.idioma = _texto_xml(e)
                elif t == 'meta' and e.get('name') == 'cover':
                    self.meta_capa = e.get('content')
        self.autor = ', '.join(a for a in autores if a)
        self.manifesto, self.por_href = {}, {}
        for e in opf.iter():
            if _local(e.tag) == 'item' and e.get('href'):
                href = juntar(self.opf, e.get('href'))
                item = dict(id=e.get('id'), href=href, tipo=e.get('media-type', ''), props=e.get('properties', ''))
                self.manifesto[item['id']] = item
                self.por_href[href] = item
        spine = next((e for e in opf.iter() if _local(e.tag) == 'spine'), None)
        self.ncx = self.manifesto.get(spine.get('toc')) if spine is not None and spine.get('toc') else None
        self.spine = []
        if spine is not None:
            for e in spine:
                if _local(e.tag) == 'itemref' and e.get('idref') in self.manifesto and e.get('linear') != 'no':
                    it = self.manifesto[e.get('idref')]
                    if it['href'] in self.nomes:
                        self.spine.append(it['href'])
        if not self.spine:
            raise ErroLivro('EPUB sem capítulos.')
        self.guia_capa = None
        for e in opf.iter():
            if _local(e.tag) == 'reference' and (e.get('type') or '').lower() in ('cover', 'title-page') \
                    and e.get('href'):
                self.guia_capa = juntar(self.opf, e.get('href'))
                break

    def metadados(self):
        return dict(titulo=self.titulo, autor=self.autor, idioma=self.idioma)

    def ler(self, href):
        try:
            return self.z.read(href)
        except KeyError:
            return b''

    # ---------- capa
    def href_capa(self):
        for it in self.manifesto.values():
            if 'cover-image' in it['props'].split() and it['tipo'].startswith('image/'):
                return it['href']
        if self.meta_capa:
            it = self.manifesto.get(self.meta_capa)
            if it is None:
                it = next((x for x in self.manifesto.values() if x['href'].endswith(self.meta_capa)), None)
            if it and it['tipo'].startswith('image/'):
                return it['href']
        for pagina in [self.guia_capa, self.spine[0]]:
            if not pagina:
                continue
            if self.por_href.get(pagina, {}).get('tipo', '').startswith('image/'):
                return pagina
            m = re.search(r'<(?:img|image)\b[^>]*?(?:xlink:href|href|src)\s*=\s*["\']([^"\']+)', self.ler(pagina)
                          .decode('utf-8', 'replace'), re.I)
            if m:
                return juntar(pagina, m.group(1))
        for it in self.manifesto.values():
            if it['tipo'].startswith('image/') and 'cover' in (it['id'] + it['href']).lower():
                return it['href']
        return None

    def capa(self):
        h = self.href_capa()
        if not h:
            return None
        img = QImage.fromData(self.ler(h))
        return None if img.isNull() else img

    # ---------- índice
    def indice(self):
        """[(título, capítulo, âncora, nível)] pelo nav do EPUB 3, ou pelo NCX, ou um item por capítulo."""
        if self._indice is not None:
            return self._indice
        brutos = []
        nav = next((it for it in self.manifesto.values() if 'nav' in it['props'].split()), None)
        if nav:
            p = _LeitorNav()
            try:
                p.feed(self.ler(nav['href']).decode('utf-8', 'replace'))
            except Exception:
                p.itens = []
            brutos = [(t, juntar(nav['href'], h), h.partition('#')[2], n) for t, h, n in p.itens]
        if not brutos and self.ncx:
            try:
                x = _xml(self.ler(self.ncx['href']))

                def ler(no, nivel):
                    for e in no:
                        if _local(e.tag) != 'navPoint':
                            continue
                        rot = next((c for c in e.iter() if _local(c.tag) == 'text'), None)
                        cont = next((c for c in e if _local(c.tag) == 'content'), None)
                        if cont is not None and cont.get('src'):
                            s = cont.get('src')
                            brutos.append((_texto_xml(rot) or '—', juntar(self.ncx['href'], s), s.partition('#')[2],
                                           nivel))
                        ler(e, nivel + 1)
                nm = next((e for e in x.iter() if _local(e.tag) == 'navMap'), None)
                if nm is not None:
                    ler(nm, 0)
            except ET.ParseError:
                pass
        r = []
        for t, h, frag, n in brutos:
            if h in self.spine:
                r.append((t, self.spine.index(h), unquote(frag), n))
        if not r:
            r = [(self.titulo_capitulo(i) or f'Capítulo {i + 1}', i, '', 0) for i in range(len(self.spine))]
        self._indice = r
        return r

    def titulo_capitulo(self, i):
        for t, c, frag, n in (self._indice or []):
            if c == i:
                return t
        m = re.search(r'<h[1-3][^>]*>(.*?)</h[1-3]>', self.ler(self.spine[i]).decode('utf-8', 'replace'), re.S | re.I)
        return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', m.group(1))).split()) if m else ''

    def capitulo_de_href(self, base_cap, href):
        """Link de um capítulo para outro: (capítulo, âncora) ou None (link externo)."""
        if re.match(r'^[a-z]+:', href or '', re.I) and not href.startswith('livro:'):
            return None
        alvo, _, frag = (href or '').partition('#')
        h = juntar(self.spine[base_cap], alvo) if alvo else self.spine[base_cap]
        if h in self.spine:
            return self.spine.index(h), unquote(frag)
        return None

    # ---------- capítulos
    def html(self, i):
        """(html limpo para o QTextDocument, {url: bytes das imagens})."""
        return limpar_xhtml(self.ler(self.spine[i]), self.spine[i], self.ler)

    def tamanho_texto(self, i):
        """Número aproximado de caracteres (para o progresso antes de paginar)."""
        if i not in self._textos:
            t = re.sub(r'<[^>]+>', ' ', self.ler(self.spine[i]).decode('utf-8', 'replace'))
            self._textos[i] = max(1, len(' '.join(unescape(t).split())))
        return self._textos[i]


_PERMITIDOS = ('text-align', 'font-style', 'font-weight', 'text-decoration', 'vertical-align', 'font-variant')


def _estilo_filtrado(m):
    decl = []
    for parte in unescape(m.group(2)).split(';'):
        k, _, v = parte.partition(':')
        if k.strip().lower() in _PERMITIDOS and v.strip():
            decl.append(f'{k.strip().lower()}:{v.strip()}')
    return f' style="{";".join(decl)}"' if decl else ''


def limpar_xhtml(dados, href, ler):
    """XHTML do capítulo → HTML que o QTextDocument entende bem; o CSS da editora sai (o tema manda)."""
    if isinstance(dados, bytes):
        m = re.search(rb'encoding=["\']([\w-]+)', dados[:200])
        try:
            dados = dados.decode(m.group(1).decode() if m else 'utf-8')
        except (LookupError, UnicodeDecodeError):
            dados = dados.decode('utf-8', 'replace')
    m = re.search(r'<body\b[^>]*>(.*)</body\s*>', dados, re.S | re.I)
    corpo = m.group(1) if m else re.sub(r'(?is)<head\b.*?</head>', '', dados)
    corpo = re.sub(r'(?is)<(script|style|head)\b.*?</\1\s*>', '', corpo)
    corpo = re.sub(r'(?s)<!--.*?-->', '', corpo)
    corpo = re.sub(r'(?is)<\?xml.*?\?>|<!DOCTYPE[^>]*>', '', corpo)
    # capa em SVG (<svg><image xlink:href>) vira <img>
    corpo = re.sub(r'(?is)<svg\b[^>]*>.*?<image\b[^>]*?(?:xlink:)?href\s*=\s*["\']([^"\']+)["\'][^>]*>.*?</svg\s*>',
                   r'<img src="\1"/>', corpo)
    corpo = re.sub(r'(?is)<svg\b.*?</svg\s*>', '', corpo)
    corpo = re.sub(r'(?is)</?[a-z]+:[a-z-]+\b[^>]*>', '', corpo)                 # epub:switch etc.
    corpo = re.sub(r'(?i)\s(?:class|lang|xml:lang|dir|epub:type|role|aria-[a-z]+|xmlns(?::\w+)?)\s*=\s*("[^"]*"|\'[^\']*\')',
                   '', corpo)
    corpo = re.sub(r'(?i)\s(width|height)\s*=\s*("[^"]*"|\'[^\']*\')', '', corpo)
    corpo = re.sub(r'(?i)\sstyle\s*=\s*(["\'])(.*?)\1', _estilo_filtrado, corpo)
    recursos = {}

    def img(m):
        src = m.group(2)
        alvo = juntar(href, src)
        url = 'livro:/' + alvo
        if url not in recursos:
            recursos[url] = ler(alvo)
        return f'{m.group(1)}"{url}"'
    corpo = re.sub(r'(?i)(<img\b[^>]*?\ssrc\s*=\s*)["\']([^"\']+)["\']', img, corpo)
    # âncoras: id="x" em qualquer elemento vira <a name="x"></a> logo depois da abertura (o Qt só conhece <a name>)
    corpo = re.sub(r'(?i)<([a-z][a-z0-9]*)\b([^>]*?)\sid\s*=\s*["\']([^"\']+)["\']([^>]*?)(/?)>',
                   lambda m: (f'<{m.group(1)}{m.group(2)}{m.group(4)}{m.group(5)}>'
                              + ('' if m.group(5) else f'<a name="{m.group(3)}"></a>')), corpo)
    return f'<html><body>{corpo}</body></html>', recursos


# ---------------------------------------------------------------- paginação do EPUB

class Estilo:
    def __init__(self, familia='', px=19, altura=150, justificar=True):
        self.familia, self.px, self.altura, self.justificar = familia, px, altura, justificar

    def chave(self):
        return (self.familia, self.px, self.altura, self.justificar)


FOLHA_CSS = """
p { margin-top: 0; margin-bottom: 0.6em; }
h1 { font-size: 1.6em; font-weight: 600; margin-top: 1.2em; margin-bottom: 0.9em; text-align: center; }
h2 { font-size: 1.35em; font-weight: 600; margin-top: 1.1em; margin-bottom: 0.8em; text-align: center; }
h3 { font-size: 1.15em; font-weight: 600; margin-top: 1em; margin-bottom: 0.6em; }
h4, h5, h6 { font-size: 1em; font-weight: 600; }
blockquote { margin-left: 1.5em; margin-right: 1.5em; font-style: italic; }
pre, code { font-family: monospace; }
a { text-decoration: none; }
img { }
"""


class Paginador:
    """Um QTextDocument por capítulo, paginado no tamanho da coluna. Feito sob demanda e guardado."""

    def __init__(self, epub):
        self.epub = epub
        self.docs, self.ancoras = {}, {}
        self.tam = QSizeF(500, 700)
        self.estilo = Estilo()
        self._chave = {}

    def configurar(self, tam, estilo):
        tam = QSizeF(max(120.0, round(tam.width())), max(120.0, round(tam.height())))
        mudou = tam != self.tam or estilo.chave() != self.estilo.chave()
        self.tam, self.estilo = tam, estilo
        return mudou

    def capitulos(self):
        return len(self.epub.spine)

    def _montar(self, i):
        html, recursos = self.epub.html(i)
        d = QTextDocument()
        d.setUndoRedoEnabled(False)
        d.setDocumentMargin(0)
        d.setDefaultStyleSheet(FOLHA_CSS)
        for url, dados in recursos.items():
            im = QImage.fromData(dados)
            if not im.isNull():
                d.addResource(QTextDocument.ImageResource, QUrl(url), im)
        d.setHtml(html)
        anc = {}
        b = d.begin()
        while b.isValid():
            it = b.begin()
            while not it.atEnd():
                fr = it.fragment()
                for nome in fr.charFormat().anchorNames():
                    anc.setdefault(nome, fr.position())
                it += 1
            b = b.next()
        self.docs[i], self.ancoras[i] = d, anc
        self._chave[i] = None

    def doc(self, i):
        if i not in self.docs:
            self._montar(i)
        d = self.docs[i]
        chave = (self.tam.width(), self.tam.height()) + self.estilo.chave()
        if self._chave.get(i) != chave:
            self._aplicar(d)
            self._chave[i] = chave
        return d

    def _aplicar(self, d):
        e = self.estilo
        f = QFont(e.familia) if e.familia else QFont('Serif')
        if not e.familia:
            f.setStyleHint(QFont.Serif)
        f.setPixelSize(int(e.px))
        f.setStyleStrategy(QFont.PreferAntialias)
        d.setDefaultFont(f)
        o = QTextOption(Qt.AlignJustify if e.justificar else Qt.AlignLeft)
        o.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        d.setDefaultTextOption(o)
        c = QTextCursor(d)
        c.select(QTextCursor.Document)
        bf = QTextBlockFormat()
        bf.setLineHeight(e.altura, QTextBlockFormat.ProportionalHeight)
        c.mergeBlockFormat(bf)
        # parágrafos sem alinhamento próprio seguem a opção do tema (justificado ou à esquerda)
        b = d.begin()
        while b.isValid():
            fmt = b.blockFormat()
            al = int(fmt.alignment()) & int(Qt.AlignHorizontal_Mask)
            if fmt.headingLevel() == 0 and al not in (int(Qt.AlignHCenter), int(Qt.AlignRight)):
                cb = QTextCursor(b)
                nf = QTextBlockFormat()
                nf.setAlignment(Qt.AlignJustify if e.justificar else Qt.AlignLeft)
                cb.mergeBlockFormat(nf)
            b = b.next()
        # imagens: cabem na coluna (no máximo 92 % da altura)
        W, H = self.tam.width(), self.tam.height() * 0.9
        b = d.begin()
        while b.isValid():
            it = b.begin()
            while not it.atEnd():
                fr = it.fragment()
                cf = fr.charFormat()
                if cf.isImageFormat():
                    imf = cf.toImageFormat()
                    im = d.resource(QTextDocument.ImageResource, QUrl(imf.name()))
                    if isinstance(im, QImage) and not im.isNull():
                        k = min(1.0, W / im.width(), H / im.height())
                        # imagens pequenas (ícones, capitulares) ficam no tamanho natural relativo à fonte
                        nf = QTextCharFormat()
                        nf.setProperty(QTextFormat.ImageWidth, float(int(im.width() * k)))
                        nf.setProperty(QTextFormat.ImageHeight, float(int(im.height() * k)))
                        cc = QTextCursor(d)
                        cc.setPosition(fr.position())
                        cc.setPosition(fr.position() + fr.length(), QTextCursor.KeepAnchor)
                        cc.mergeCharFormat(nf)
                        if im.height() * k > e.px * 3:    # linha com imagem grande: sem o entrelinha do texto
                            sb = QTextBlockFormat()
                            sb.setLineHeight(100, QTextBlockFormat.SingleHeight)
                            QTextCursor(b).mergeBlockFormat(sb)
                it += 1
            b = b.next()
        d.setPageSize(self.tam)

    def paginas(self, i):
        return max(1, self.doc(i).pageCount())

    def pagina_de(self, i, pos):
        d = self.doc(i)
        pos = max(0, min(pos, d.characterCount() - 1))
        b = d.findBlock(pos)
        if not b.isValid():
            return 0
        lay = b.layout()
        r = d.documentLayout().blockBoundingRect(b)
        y = r.y()
        ln = lay.lineForTextPosition(pos - b.position()) if lay else None
        if ln is not None and ln.isValid():
            y += ln.y() + ln.height() / 2
        return max(0, min(self.paginas(i) - 1, int(y // self.tam.height())))

    def inicio_da_pagina(self, i, n):
        d = self.doc(i)
        H = self.tam.height()
        for dy in (2, H * 0.1, H * 0.3, H * 0.6):
            p = d.documentLayout().hitTest(QPointF(2, n * H + dy), Qt.FuzzyHit)
            if p >= 0 and self.pagina_de(i, p) == n:
                return p
        return d.documentLayout().hitTest(QPointF(2, n * H + 2), Qt.FuzzyHit)

    def fim_da_pagina(self, i, n):
        if n + 1 >= self.paginas(i):
            return self.doc(i).characterCount() - 1
        return max(0, self.inicio_da_pagina(i, n + 1) - 1)

    def posicao_em(self, i, n, ponto):
        """Caractere sob o ponto (coordenadas dentro da coluna)."""
        y = max(0.0, min(ponto.y(), self.tam.height() - 1))
        return self.doc(i).documentLayout().hitTest(QPointF(ponto.x(), n * self.tam.height() + y), Qt.FuzzyHit)

    def link_em(self, i, n, ponto):
        return self.doc(i).documentLayout().anchorAt(QPointF(ponto.x(), n * self.tam.height() + ponto.y()))

    def ancora(self, i, nome):
        self.doc(i)
        return self.ancoras.get(i, {}).get(nome, 0) if nome else 0

    def retangulos(self, i, ini, fim):
        """Caixas (em coordenadas do documento) de cada linha do trecho ini..fim."""
        d = self.doc(i)
        out = []
        b = d.findBlock(ini)
        while b.isValid() and b.position() <= fim:
            lay = b.layout()
            base = d.documentLayout().blockBoundingRect(b).topLeft()
            for k in range(lay.lineCount()):
                ln = lay.lineAt(k)
                a, z = b.position() + ln.textStart(), b.position() + ln.textStart() + ln.textLength()
                s, e = max(a, ini), min(z, fim)
                if s >= e:
                    continue
                x1, _ = ln.cursorToX(s - b.position())
                x2, _ = ln.cursorToX(e - b.position())
                out.append(QRectF(base.x() + min(x1, x2), base.y() + ln.y(), abs(x2 - x1), ln.height()))
            b = b.next()
        return out

    def desenhar(self, p, i, n, alvo, cor_texto, cor_link, selecoes=()):
        """Página n do capítulo i no retângulo alvo. selecoes: [(ini, fim, QTextCharFormat)]."""
        d = self.doc(i)
        H = self.tam.height()
        p.save()
        p.translate(alvo.x(), alvo.y() - n * H)
        ctx = QAbstractTextDocumentLayout.PaintContext()
        ctx.clip = QRectF(-40, n * H, self.tam.width() + 80, H)
        pal = QPalette()
        pal.setColor(QPalette.Text, cor_texto)
        pal.setColor(QPalette.Link, cor_link)
        ctx.palette = pal
        sels = []
        for ini, fim, fmt in selecoes:
            s = QAbstractTextDocumentLayout.Selection()
            c = QTextCursor(d)
            c.setPosition(max(0, min(ini, d.characterCount() - 1)))
            c.setPosition(max(0, min(fim, d.characterCount() - 1)), QTextCursor.KeepAnchor)
            s.cursor = c
            s.format = fmt
            sels.append(s)
        ctx.selections = sels
        p.setClipRect(ctx.clip)
        d.documentLayout().draw(p, ctx)
        p.restore()

    def texto(self, i, ini, fim):
        c = QTextCursor(self.doc(i))
        c.setPosition(ini)
        c.setPosition(fim, QTextCursor.KeepAnchor)
        return c.selectedText().replace('\u2029', '\n').replace('\ufffc', '').strip()

    def buscar(self, termo, maximo=500):
        """[(capítulo, ini, fim, trecho)] sem diferenciar maiúsculas e acentos."""
        t = dobrar(termo.strip())
        if not t:
            return []
        out = []
        for i in range(self.capitulos()):
            bruto = self.doc_sem_layout(i).toRawText()
            dob = dobrar(bruto)
            k = dob.find(t)
            while k >= 0 and len(out) < maximo:
                a, z = max(0, k - 50), min(len(bruto), k + len(t) + 70)
                trecho = (('…' if a else '') + bruto[a:z] + ('…' if z < len(bruto) else ''))
                out.append((i, k, k + len(t), ' '.join(trecho.replace('\u2029', ' ').replace('\ufffc', '').split())))
                k = dob.find(t, k + len(t))
        return out

    def doc_sem_layout(self, i):
        if i not in self.docs:
            self._montar(i)
        return self.docs[i]


# ---------------------------------------------------------------- PDF

class Pdf:
    def __init__(self, caminho):
        if Poppler is None:
            raise ErroLivro('Falta o pacote python3-poppler-qt5.')
        d = Poppler.Document.load(caminho)
        if d is None:
            raise ErroLivro('Não foi possível abrir o PDF.')
        if d.isLocked():
            raise ErroLivro('PDF protegido por senha.')
        for h in (Poppler.Document.Antialiasing, Poppler.Document.TextAntialiasing, Poppler.Document.TextHinting):
            d.setRenderHint(h, True)
        self.doc = d
        self._pags, self._palavras = {}, {}
        self.n = d.numPages()
        if self.n <= 0:
            raise ErroLivro('PDF sem páginas.')

    def metadados(self):
        return dict(titulo=(self.doc.info('Title') or '').strip(), autor=(self.doc.info('Author') or '').strip())

    def paginas(self):
        return self.n

    def pagina(self, i):
        if i not in self._pags:
            self._pags[i] = self.doc.page(i)
        return self._pags[i]

    def tamanho(self, i):
        return QSizeF(self.pagina(i).pageSizeF())

    def renderizar(self, i, escala):
        return self.pagina(i).renderToImage(72.0 * escala, 72.0 * escala)

    def capa(self):
        s = self.tamanho(0)
        return self.renderizar(0, CAPA_ALT / max(1.0, s.height()))

    def palavras(self, i):
        """[(texto, QRectF em pontos, espaço depois)]"""
        if i not in self._palavras:
            self._palavras[i] = [(b.text(), QRectF(b.boundingBox()), b.hasSpaceAfter())
                                 for b in (self.pagina(i).textList() or [])]
        return self._palavras[i]

    def texto(self, i, ini, fim):
        ps = self.palavras(i)[ini:fim + 1]
        return ''.join(t + (' ' if esp else '') for t, _, esp in ps).strip()

    def indice(self):
        """[(título, página, nível)]"""
        t = self.doc.toc()
        if t is None:
            return []
        out = []

        def ler(no, nivel):
            e = no.firstChildElement()
            while not e.isNull():
                pag = -1
                de, nome = e.attribute('Destination'), e.attribute('DestinationName')
                d = Poppler.LinkDestination(de) if de else (self.doc.linkDestination(nome) if nome else None)
                if d is not None and d.pageNumber() > 0:
                    pag = d.pageNumber() - 1
                out.append((e.tagName(), pag, nivel))
                ler(e, nivel + 1)
                e = e.nextSiblingElement()
        ler(t, 0)
        return out

    def buscar(self, termo, maximo=500):
        """[(página, ini, fim, trecho)] por palavras (sem diferenciar maiúsculas e acentos)."""
        t = dobrar(termo.strip())
        if not t:
            return []
        out = []
        for i in range(self.n):
            ws = self.palavras(i)
            texto, inicio = '', []
            for w, _, esp in ws:
                inicio.append(len(texto))
                texto += w + ' '
            dob = dobrar(texto)
            k = dob.find(t)
            while k >= 0 and len(out) < maximo:
                wi = max(j for j, s in enumerate(inicio) if s <= k)
                wf = max(j for j, s in enumerate(inicio) if s < k + len(t))
                a, z = max(0, k - 50), min(len(texto), k + len(t) + 70)
                out.append((i, wi, wf, ('…' if a else '') + ' '.join(texto[a:z].split()) + '…'))
                k = dob.find(t, k + len(t))
        return out
