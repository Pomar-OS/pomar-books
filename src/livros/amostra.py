#!/usr/bin/env python3
"""Livro e PDF de exemplo (texto escrito para o Pomar OS, sem direitos de terceiros), para os testes e as capturas.

Uso: python3 amostra.py PASTA [capitulos]   → PASTA/o-pomar-de-inverno.epub e PASTA/caderno-de-campo.pdf
"""
import os
import sys
import zipfile

TITULO = 'O Pomar de Inverno'
AUTOR = 'Helena Vasconcelos'

FRASES = [
    'O vento descia do morro trazendo o cheiro das laranjeiras, e a casa inteira parecia respirar com ele.',
    'Marta abriu a janela da cozinha, deixou entrar a luz fria da manhã e ficou olhando as fileiras de árvores.',
    'Havia anos que ninguém contava as árvores, mas ela sabia de cor quais davam frutos doces e quais davam azedos.',
    'O avô dizia que um pomar se lê como um livro: cada galho guarda o que aconteceu no inverno anterior.',
    'Na mesa, o caderno de capa verde esperava, aberto na página em que ela tinha parado de escrever.',
    'Lá fora, um bem-te-vi insistia na mesma nota, como quem lembra uma tarefa que ninguém quer fazer.',
    'Ela pegou o lápis, apontou com a faca de cozinha e escreveu a data no alto da folha, devagar.',
    'A geada tinha queimado as folhas mais novas, mas os troncos estavam firmes, e isso bastava por ora.',
    'À tarde, o caminhão da cooperativa passou levantando poeira, e o motorista acenou sem parar.',
    'Ninguém sabia ainda que aquele seria o último inverno em que a família inteira estaria reunida ali.',
]


def paragrafos(cap, n=14):
    out = []
    for k in range(n):
        fr = [FRASES[(cap * 3 + k + j) % len(FRASES)] for j in range(4)]
        out.append(' '.join(fr))
    return out


def capa_png():
    """A capa em PNG (pelo QtSvg se houver; senão um PNG desenhado pelo QPainter)."""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PyQt5.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter
    img = QImage(600, 900, QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 0, 900)
    g.setColorAt(0, QColor('#2d4f6c'))
    g.setColorAt(1, QColor('#14263a'))
    p.fillRect(0, 0, 600, 900, g)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#e9a23b'))
    p.drawEllipse(QRectF(150, 230, 300, 300))
    p.setBrush(QColor('#1d3b29'))
    p.drawRoundedRect(QRectF(150, 560, 300, 12), 6, 6)
    f = QFont('Serif')
    f.setPixelSize(58)
    p.setFont(f)
    p.setPen(QColor('#f4efe6'))
    p.drawText(QRectF(0, 90, 600, 160), Qt.AlignCenter | Qt.TextWordWrap, 'O Pomar\nde Inverno')
    f.setPixelSize(30)
    f.setItalic(True)
    p.setFont(f)
    p.setPen(QColor('#d8cfc0'))
    p.drawText(QRectF(0, 760, 600, 60), Qt.AlignCenter, AUTOR)
    p.end()
    ba = QByteArray()
    b = QBuffer(ba)
    b.open(QIODevice.WriteOnly)
    img.save(b, 'PNG')
    return bytes(ba)


def gerar_epub(caminho, capitulos=2, ncx=True, nav=True, capa=True, titulo=TITULO, autor=AUTOR):
    caps = [(f'Capítulo {i + 1}', ['A geada', 'O caderno verde', 'A cooperativa', 'Cartas', 'O último inverno',
                                   'Primavera'][i % 6]) for i in range(capitulos)]
    with zipfile.ZipFile(caminho, 'w') as z:
        z.writestr(zipfile.ZipInfo('mimetype'), 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
        z.writestr('META-INF/container.xml', '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
                   'full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        man = ['<item id="css" href="estilo.css" media-type="text/css"/>']
        if capa:
            man.append('<item id="capa-img" href="imagens/capa.png" media-type="image/png" properties="cover-image"/>')
            man.append('<item id="capa" href="texto/capa.xhtml" media-type="application/xhtml+xml"/>')
        if nav:
            man.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
        if ncx:
            man.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
        spine = ['<itemref idref="capa"/>'] if capa else []
        for i in range(capitulos):
            man.append(f'<item id="c{i + 1}" href="texto/cap{i + 1}.xhtml" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{i + 1}"/>')
        z.writestr('OEBPS/content.opf', f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">pomar-amostra-1</dc:identifier>
<dc:title>{titulo}</dc:title><dc:creator>{autor}</dc:creator><dc:language>pt-BR</dc:language>
{'<meta name="cover" content="capa-img"/>' if capa else ''}</metadata>
<manifest>{''.join(man)}</manifest><spine{' toc="ncx"' if ncx else ''}>{''.join(spine)}</spine>
<guide>{'<reference type="cover" href="texto/capa.xhtml" title="Capa"/>' if capa else ''}</guide></package>''')
        z.writestr('OEBPS/estilo.css', 'p { text-indent: 1.5em; font-family: "Comic Sans MS"; color: red }')
        if capa:
            z.writestr('OEBPS/imagens/capa.png', capa_png())
            z.writestr('OEBPS/texto/capa.xhtml', '<?xml version="1.0" encoding="utf-8"?><html '
                       'xmlns="http://www.w3.org/1999/xhtml" xmlns:xlink="http://www.w3.org/1999/xlink"><head>'
                       '<title>Capa</title></head><body><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 900">'
                       '<image width="600" height="900" xlink:href="../imagens/capa.png"/></svg></body></html>')
        for i, (rot, nome) in enumerate(caps):
            ps = paragrafos(i)
            corpo = ''.join(f'<p>{t}</p>' for t in ps[:7])
            corpo += f'<h2 id="secao{i + 1}">Parte {i + 1}.2</h2>'
            corpo += ''.join(f'<p class="x" style="color: blue; font-style: italic">{t}</p>' if k == 0 else f'<p>{t}</p>'
                             for k, t in enumerate(ps[7:]))
            prox = f'<p><a href="cap{i + 2}.xhtml">Próximo capítulo</a></p>' if i + 1 < capitulos else ''
            z.writestr(f'OEBPS/texto/cap{i + 1}.xhtml', f'''<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>{rot}</title><link rel="stylesheet" href="../estilo.css"/></head>
<body><section epub:type="chapter"><h1 id="c{i + 1}">{rot}<br/>{nome}</h1>{corpo}{prox}&nbsp;</section></body></html>''')
        if nav:
            itens = ''.join(f'<li><a href="texto/cap{i + 1}.xhtml">{rot}: {nome}</a><ol><li><a '
                            f'href="texto/cap{i + 1}.xhtml#secao{i + 1}">Parte {i + 1}.2</a></li></ol></li>'
                            for i, (rot, nome) in enumerate(caps))
            z.writestr('OEBPS/nav.xhtml', f'''<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Índice</title></head>
<body><nav epub:type="toc"><h1>Índice</h1><ol>{itens}</ol></nav>
<nav epub:type="landmarks"><ol><li><a epub:type="cover" href="texto/capa.xhtml">Capa</a></li></ol></nav></body></html>''')
        if ncx:
            pts = ''.join(f'<navPoint id="n{i}" playOrder="{i + 1}"><navLabel><text>{rot} (NCX)</text></navLabel>'
                          f'<content src="texto/cap{i + 1}.xhtml"/></navPoint>' for i, (rot, nome) in enumerate(caps))
            z.writestr('OEBPS/toc.ncx', f'''<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head/><docTitle><text>{titulo}</text></docTitle>
<navMap>{pts}</navMap></ncx>''')
    return caminho


def gerar_pdf(caminho, paginas=4, titulo='Caderno de Campo', autor='Equipe do Pomar'):
    """PDF pelo QPdfWriter (sem dependências), com título e autor nos metadados."""
    from PyQt5.QtCore import QMarginsF, QRectF, Qt
    from PyQt5.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter
    w = QPdfWriter(caminho)
    w.setTitle(titulo)
    w.setCreator(autor)
    w.setPageSize(QPageSize(QPageSize.A5))
    w.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    w.setResolution(144)
    p = QPainter(w)
    r = w.pageLayout().paintRectPixels(144)
    for k in range(paginas):
        if k:
            w.newPage()
        f = QFont('Serif')
        f.setPixelSize(40 if k == 0 else 22)
        p.setFont(f)
        p.setPen(QColor('#222'))
        if k == 0:
            p.fillRect(QRectF(0, 0, r.width(), r.height() * 0.45), QColor('#3d6b4f'))
            p.setPen(QColor('#ffffff'))
            p.drawText(QRectF(0, 0, r.width(), r.height() * 0.45), Qt.AlignCenter, titulo)
        else:
            p.drawText(QRectF(0, 0, r.width(), 60), Qt.AlignLeft, f'Página {k + 1}: anotações de colheita')
            f.setPixelSize(17)
            p.setFont(f)
            texto = ' '.join(FRASES[(k + j) % len(FRASES)] for j in range(6))
            p.drawText(QRectF(0, 80, r.width(), r.height() - 80), Qt.TextWordWrap, texto)
    p.end()
    return caminho


if __name__ == '__main__':
    from PyQt5.QtWidgets import QApplication
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    app = QApplication(sys.argv)
    d = sys.argv[1] if len(sys.argv) > 1 else '.'
    os.makedirs(d, exist_ok=True)
    print(gerar_epub(os.path.join(d, 'o-pomar-de-inverno.epub'), int(sys.argv[2]) if len(sys.argv) > 2 else 6))
    print(gerar_pdf(os.path.join(d, 'caderno-de-campo.pdf'), 6))
