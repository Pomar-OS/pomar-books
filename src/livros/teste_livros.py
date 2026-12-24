#!/usr/bin/env python3
"""Testes do Livros, sem tela, com HOME falso e um EPUB e um PDF gerados aqui (amostra.py): metadados, capa, índice
(nav e NCX), limpeza do XHTML, paginação, posição lembrada, destaques e marcadores (ida e volta no disco),
coleções, busca, importar/remover (Lixeira falsa), "Abrir com" e as janelas (biblioteca, leitor e as bolhas).
Uso: python3 teste_livros.py [caminho/do/livros.py]     SO=trecho filtra os casos; DEPURAR=1 mostra o erro."""
import os
import shutil
import stat
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

TMP = tempfile.mkdtemp(prefix='teste-livros-')
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['HOME'] = TMP
os.environ['XDG_DATA_HOME'] = os.path.join(TMP, 'dados')
os.environ['XDG_CONFIG_HOME'] = os.path.join(TMP, 'config')
os.environ['MACBOOK_APARENCIA'] = 'claro'
os.environ['MACBOOK_LIVROS_SERVIDOR'] = 'teste-livros-' + str(os.getpid())
os.environ.pop('POMAR_LIVROS_DADOS', None)
APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('livros.py')).resolve()
AQUI = Path(__file__).resolve().parent
casos = []


def caso(f):
    casos.append(f)
    return f


def carregar(nome, caminho):
    spec = spec_from_file_location(nome, str(caminho), loader=SourceFileLoader(nome, str(caminho)))
    m = module_from_spec(spec)
    sys.modules[nome] = m
    spec.loader.exec_module(m)
    return m


def main():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, QSizeF, Qt
    from PyQt5.QtGui import QKeyEvent, QWheelEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QMessageBox
    app = QApplication(sys.argv)
    # o motor instalado fica ao lado (/usr/local/share/pomar/livros) ou na pasta do teste
    motor = next((p for p in (APP.with_name('livrosdoc.py'), Path('/usr/local/share/pomar/livros/livrosdoc.py'),
                              AQUI / 'livrosdoc.py') if p.exists()))
    D = carregar('livrosdoc', motor)
    A = carregar('amostra', AQUI / 'amostra.py')
    L = carregar('livros_app', APP)
    L.D = D
    QMessageBox.warning = staticmethod(lambda *a, **k: AVISOS.append(a[2] if len(a) > 2 else '') or QMessageBox.Ok)
    AVISOS = []
    lixeira = os.path.join(TMP, 'Lixeira')
    os.makedirs(lixeira)

    def lixeira_falsa(c):
        shutil.move(c, os.path.join(lixeira, os.path.basename(c)))
        return True
    D.mandar_para_lixeira = lixeira_falsa
    n = [0]

    def epub(**k):
        n[0] += 1
        return A.gerar_epub(os.path.join(TMP, f'livro{n[0]}.epub'), **k)

    def pdf(**k):
        n[0] += 1
        return A.gerar_pdf(os.path.join(TMP, f'doc{n[0]}.pdf'), **k)

    def bib():
        n[0] += 1
        return D.Biblioteca(os.path.join(TMP, f'bib{n[0]}'))

    def processar(k=30):
        for _ in range(k):
            app.processEvents()

    @caso
    def epub_metadados_capa_e_indice():
        e = D.Epub(epub(capitulos=2))
        assert e.metadados()['titulo'] == 'O Pomar de Inverno' and e.autor == 'Helena Vasconcelos', e.metadados()
        assert len(e.spine) == 3 and e.href_capa() == 'OEBPS/imagens/capa.png'
        c = e.capa()
        assert c is not None and c.width() == 600 and c.height() == 900
        ind = e.indice()
        assert [x[0] for x in ind] == ['Capítulo 1: A geada', 'Parte 1.2', 'Capítulo 2: O caderno verde',
                                       'Parte 2.2'], ind
        assert ind[1][1:] == (1, 'secao1', 1)
        so_ncx = D.Epub(epub(capitulos=2, nav=False)).indice()
        assert [x[0] for x in so_ncx] == ['Capítulo 1 (NCX)', 'Capítulo 2 (NCX)'] and so_ncx[1][1] == 2
        nada = D.Epub(epub(capitulos=2, nav=False, ncx=False, capa=False))
        assert [x[0] for x in nada.indice()] == ['Capítulo 1 A geada', 'Capítulo 2 O caderno verde'] or \
            len(nada.indice()) == 2, nada.indice()
        assert nada.capa() is None
        ruim = os.path.join(TMP, 'ruim.epub')
        Path(ruim).write_bytes(b'PK nada')
        try:
            D.Epub(ruim)
            raise AssertionError('EPUB danificado abriu')
        except D.ErroLivro:
            pass

    @caso
    def xhtml_limpo_para_o_qt():
        e = D.Epub(epub(capitulos=2))
        html, rec = e.html(0)
        assert '<img src="livro:/OEBPS/imagens/capa.png"/>' in html and 'livro:/OEBPS/imagens/capa.png' in rec
        assert '<svg' not in html
        html, _ = e.html(1)
        assert 'Comic' not in html and 'color' not in html and 'class=' not in html, 'o CSS da editora ficou'
        assert 'font-style:italic' in html, 'itálico em style= sumiu'
        assert '<a name="secao1"></a>' in html and 'epub:type' not in html
        assert 'stylesheet' not in html and '<head' not in html

    @caso
    def paginacao_e_tamanho_da_letra():
        e = D.Epub(epub(capitulos=2))
        pg = D.Paginador(e)
        pg.configurar(QSizeF(420, 600), D.Estilo('', 19))
        n19 = pg.paginas(1)
        assert n19 >= 3, n19
        for k in range(n19):
            ini = pg.inicio_da_pagina(1, k)
            assert pg.pagina_de(1, ini) == k, (k, ini, pg.pagina_de(1, ini))
        assert pg.inicio_da_pagina(1, 1) > pg.inicio_da_pagina(1, 0)
        assert pg.ancora(1, 'secao1') > 0
        assert pg.configurar(QSizeF(420, 600), D.Estilo('', 27))
        assert pg.paginas(1) > n19, 'letra maior devia dar mais páginas'
        assert not pg.configurar(QSizeF(420, 600), D.Estilo('', 27)), 'mesma configuração repaginou'
        pg.configurar(QSizeF(900, 600), D.Estilo('', 19))
        assert pg.paginas(1) < n19
        # a capa (imagem) cabe numa página só
        pg.configurar(QSizeF(420, 600), D.Estilo('', 19))
        assert pg.paginas(0) == 1, pg.paginas(0)
        t = pg.texto(1, 0, 40)
        assert t.startswith('Capítulo 1'), t

    @caso
    def modelo_epub_vira_paginas_e_lembra():
        m = L.ModeloEpub(epub(capitulos=3))
        m.configurar(QSizeF(420, 600), D.Estilo('', 19))
        while not m.paginar_passo():
            pass
        total = m.total()
        assert total and total == sum(m.contagens)
        assert m.folhas(1) == [(0, 0)] and m.folhas(2) == [(0, 0), (1, 0)]
        progs = []
        while m.avancar(1):
            progs.append(m.progresso())
        assert m.no_fim() and progs == sorted(progs) and abs(progs[-1] - 1.0) < 1e-6
        assert m.global_(m.cap, m.pag) == total - 1
        m.ir_global(5)
        pos = m.posicao()
        assert m.global_(m.cap, m.pag) == 5 and m.de_global(5) == (m.cap, m.pag)
        # letra maior: a mesma posição (caractere) continua na tela
        m.configurar(QSizeF(420, 600), D.Estilo('', 27))
        ini, fim = m.pg.inicio_da_pagina(m.cap, m.pag), m.pg.fim_da_pagina(m.cap, m.pag)
        assert ini <= pos['pos'] <= fim + 1, (pos, ini, fim)
        m2 = L.ModeloEpub(m.ep.caminho)
        m2.configurar(QSizeF(420, 600), D.Estilo('', 27))
        m2.ir(pos)
        assert (m2.cap, m2.pag) == (m.cap, m.pag)
        assert m.voltar(1) and m.posicao() != pos
        m.ir_capitulo(2, 'secao2')
        assert m.cap == 2 and m.pag > 0 and m.rotulo() == 'Capítulo 2: O caderno verde'

    @caso
    def busca_no_livro_sem_acento():
        m = L.ModeloEpub(epub(capitulos=2))
        m.configurar(QSizeF(420, 600), D.Estilo('', 19))
        r = m.buscar('ARVORES')
        assert r and all('árvores' in x[2].lower() for x in r), r[:2]
        pos, loc, trecho, rot = r[0]
        assert m.texto(loc).lower() == 'árvores' and rot.startswith('Capítulo')
        assert m.buscar('bem-te-vi') and not m.buscar('xilofone') and not m.buscar(' ')

    @caso
    def pdf_metadados_capa_texto_e_busca():
        caminho = pdf(paginas=4)
        if not D.pdf_disponivel():
            b = bib()
            try:
                b.importar(caminho)
                raise AssertionError('PDF entrou sem o Poppler')
            except D.ErroLivro as e:
                assert 'poppler' in str(e).lower()
            print('      (sem python3-poppler-qt5 aqui: só a recusa do PDF foi testada)')
            return
        d = D.Pdf(caminho)
        assert d.paginas() == 4 and d.metadados()['titulo'] == 'Caderno de Campo', d.metadados()
        c = d.capa()
        assert c.height() == D.CAPA_ALT, c.size()
        assert d.palavras(1) and 'Página' in d.texto(1, 0, 3)
        r = d.buscar('cooperativa')
        assert r and r[0][0] >= 1 and 'cooperativa' in r[0][3].lower()
        m = L.ModeloPdf(caminho)
        assert m.folhas(2) == [(0, 0), (0, 1)] and m.avancar(2) and m.pag == 2 and not m.avancar(2) is None
        m.ir({'pag': 3})
        assert m.no_fim() and m.progresso() == 1.0
        assert m.buscar('cooperativa')[0][3].startswith('Página')

    @caso
    def importar_copiar_e_nao_duplicar():
        b = bib()
        orig = epub(capitulos=2)
        i = b.importar(orig)
        assert b.importar(orig) == i and len(b.livros) == 1, 'o mesmo arquivo entrou duas vezes'
        c = b.caminho(i)
        assert os.path.dirname(c) == os.path.join(b.dir, 'arquivos') and open(c, 'rb').read() == open(orig, 'rb').read()
        l = b.livros[i]
        assert l['titulo'] == 'O Pomar de Inverno' and l['autor'] == 'Helena Vasconcelos' and l['tipo'] == 'epub'
        os.remove(orig)
        assert os.path.exists(c), 'a cópia depende do original'
        txt = os.path.join(TMP, 'nota.txt')
        Path(txt).write_text('oi')
        try:
            b.importar(txt)
            raise AssertionError('.txt entrou na biblioteca')
        except D.ErroLivro:
            pass
        # caminho padrão: ~/.local/share/pomar/livros
        assert D.dir_dados() == os.path.join(TMP, 'dados', 'pomar', 'livros')

    @caso
    def capas_em_cache_e_capa_desenhada():
        b = bib()
        i = b.importar(epub(capitulos=1))
        img = b.capa(i)
        assert img.height() == D.CAPA_ALT and os.path.exists(os.path.join(b.dir, 'capas', i + '.png'))
        j = b.importar(epub(capitulos=1, capa=False, titulo='Sem Capa', autor='Fulano'))
        img2 = b.capa(j)
        assert not img2.isNull() and img2.width() == 400, img2.size()
        if D.pdf_disponivel():
            k = b.importar(pdf(paginas=2))
            assert b.capa(k).height() == D.CAPA_ALT

    @caso
    def remover_vai_para_a_lixeira():
        b = bib()
        i = b.importar(epub(capitulos=1))
        c = b.caminho(i)
        cid = b.nova_colecao('Férias')
        b.adicionar_a_colecao(cid, [i])
        b.capa(i)
        assert b.remover(i)
        assert not os.path.exists(c) and os.path.exists(os.path.join(lixeira, os.path.basename(c)))
        assert i not in b.livros and b.colecao(cid)['livros'] == []
        # Lixeira falhou: nada muda
        j = b.importar(epub(capitulos=1, titulo='Outro'))
        D.mandar_para_lixeira = lambda c: False
        try:
            assert not b.remover(j) and j in b.livros and os.path.exists(b.caminho(j))
        finally:
            D.mandar_para_lixeira = lixeira_falsa

    @caso
    def lixeira_usa_kioclient5_ou_gio():
        bin_ = os.path.join(TMP, 'bin')
        destino = os.path.join(TMP, 'lixeira-kio')
        os.makedirs(bin_)
        os.makedirs(destino)
        for nome, corpo in (('kioclient5', f'[ "$1" = --noninteractive ] && shift; [ "$1" = move ] && [ "$3" = trash:/ ] '
                                          f'&& /bin/mv "$2" "{destino}/"'),
                            ('gio', 'exit 1')):
            p = os.path.join(bin_, nome)
            Path(p).write_text('#!/bin/sh\n' + corpo + '\n')
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        velho = os.environ['PATH']
        os.environ['PATH'] = bin_                    # só as falsas (o kioclient5 de verdade não entra)
        try:
            f = os.path.join(TMP, 'x.epub')
            Path(f).write_text('x')
            real = sys.modules['livrosdoc'].__dict__.get('_real_lixeira')
            assert real(f) and os.path.exists(os.path.join(destino, 'x.epub')) and not os.path.exists(f)
            Path(f).write_text('y')
            os.remove(os.path.join(bin_, 'kioclient5'))
            assert not real(f) and os.path.exists(f), 'arquivo sumiu sem ir para a Lixeira'
        finally:
            os.environ['PATH'] = velho

    @caso
    def vistas_ordem_e_busca():
        b = bib()
        a = b.importar(epub(capitulos=1, titulo='Zebra no Pomar', autor='Ana Souza'))
        c = b.importar(epub(capitulos=1, titulo='A Árvore', autor='Bruno Lima'))
        e = b.importar(epub(capitulos=1, titulo='Maçãs', autor='Carla Alves'))
        ids = lambda v, **k: [l['id'] for l in b.lista(v, **k)]  # noqa: E731
        assert ids('lendo') == []
        b.guardar_posicao(c, {'cap': 0, 'pos': 10}, 0.3)
        assert ids('lendo') == [c] and b.livros[c]['progresso'] == 0.3
        b.marcar(a, 'quero')
        b.marcar(e, 'concluido')
        assert ids('quero') == [a] and ids('concluidos') == [e]
        b.marcar(e, None)
        assert ids('concluidos') == []
        assert set(ids('livros')) == {a, c, e} and ids('pdfs') == []
        assert ids('biblioteca', ordem='titulo') == [c, e, a], 'o artigo "A" devia ser ignorado'
        assert ids('biblioteca', ordem='autor') == [e, c, a], 'por sobrenome'
        assert ids('biblioteca')[0] == c, 'recentes: o aberto por último primeiro'
        assert ids('biblioteca', busca='arvore') == [c] and ids('biblioteca', busca='SOUZA') == [a]

    @caso
    def colecoes():
        b = bib()
        x = b.importar(epub(capitulos=1, titulo='Um'))
        y = b.importar(epub(capitulos=1, titulo='Dois'))
        c1 = b.nova_colecao('Clássicos')
        c2 = b.nova_colecao('Clássicos')
        assert [c['nome'] for c in b.colecoes] == ['Clássicos', 'Clássicos 2']
        b.adicionar_a_colecao(c1, [x, y, x])
        assert [l['id'] for l in b.lista('col:' + c1, ordem='manual')] == [x, y]
        b.tirar_da_colecao(c1, [x])
        assert b.colecao(c1)['livros'] == [y]
        b.renomear_colecao(c2, 'Férias')
        b2 = D.Biblioteca(b.dir)
        assert [c['nome'] for c in b2.colecoes] == ['Clássicos', 'Férias'] and b2.colecao(c1)['livros'] == [y]
        b2.apagar_colecao(c1)
        assert len(b2.colecoes) == 1 and y in b2.livros, 'apagar a coleção apagou o livro'

    @caso
    def destaques_e_marcadores_no_disco():
        b = bib()
        i = b.importar(epub(capitulos=2))
        d = b.adicionar_destaque(i, {'cap': 1, 'ini': 10, 'fim': 40}, 'trecho', 'verde', rotulo='Capítulo 1')
        b.mudar_destaque(i, d['id'], nota='Gostei', cor='rosa')
        assert b.alternar_marcador(i, {'cap': 1, 'pos': 0}, 'Capítulo 1')
        assert b.alternar_marcador(i, {'cap': 2, 'pos': 50})
        assert not b.alternar_marcador(i, {'cap': 2, 'pos': 50}), 'o segundo ⌘D devia tirar o marcador'
        b.guardar_posicao(i, {'cap': 1, 'pos': 321}, 0.42)
        b2 = D.Biblioteca(b.dir)
        l = b2.livros[i]
        assert l['destaques'][0]['nota'] == 'Gostei' and l['destaques'][0]['cor'] == 'rosa'
        assert l['destaques'][0]['loc'] == {'cap': 1, 'ini': 10, 'fim': 40}
        assert [m['posicao'] for m in l['marcadores']] == [{'cap': 1, 'pos': 0}]
        assert l['posicao'] == {'cap': 1, 'pos': 321} and l['progresso'] == 0.42
        b2.tirar_destaque(i, d['id'])
        assert D.Biblioteca(b.dir).livros[i]['destaques'] == []
        assert not os.path.exists(b.arq + '.tmp')

    @caso
    def janela_da_biblioteca():
        b = bib()
        L.CFG.clear()
        j = L.JanelaBiblioteca(b)
        j.resize(1100, 700)
        j.show()
        processar()
        nomes = [j.lateral.item(k).text() for k in range(j.lateral.count())]
        for n_ in ('Lendo Agora', 'Biblioteca', 'Quero Ler', 'Concluídos', 'Livros', 'PDFs', 'Minhas Coleções',
                   'Nova Coleção'):
            assert n_ in nomes, (n_, nomes)
        assert j.vazio.isVisible() and 'Nenhum livro' in j.vazio.text()
        ids = j.importar([epub(capitulos=1, titulo='Alfa', autor='Zé Silva'),
                          epub(capitulos=1, titulo='Beta', autor='Ana Costa')])
        assert len(ids) == 2 and j.grade.count() == 2 and j.grade.isVisible()
        j.ordenar('titulo')
        assert [j.grade.item(k).data(Qt.UserRole + 1)['titulo'] for k in range(2)] == ['Alfa', 'Beta']
        j.ordenar('autor')
        assert j.grade.item(0).data(Qt.UserRole + 1)['titulo'] == 'Beta'
        j.busca.setText('alf')
        assert j.grade.count() == 1
        j.busca.clear()
        j.grade.item(0).setSelected(True)
        md = j.grade.mimeData([j.grade.item(0)])
        assert bytes(md.data(L.MIME_LIVROS)).decode() == j.grade.item(0).data(Qt.UserRole)
        cid = b.nova_colecao('Praia')
        j.encher_lateral()
        j._soltou_na_colecao(cid, [ids[0]])
        assert b.colecao(cid)['livros'] == [ids[0]]
        j.escolher_vista('col:' + cid)
        assert j.grade.count() == 1 and j.titulo.text() == 'Praia'
        j.escolher_vista('quero')
        assert j.grade.count() == 0 and j.vazio.isVisible()
        j.marcar([ids[1]], 'quero')
        assert j.grade.count() == 1
        j.escolher_vista('biblioteca')
        # capas desenhadas na grade sem erro
        img = j.grade.viewport().grab()
        assert not img.isNull()
        assert j.remover([ids[0]], perguntar=False)
        assert j.grade.count() == 1 and ids[0] not in b.livros
        assert j.acoes['adicionar'].shortcut().toString() == 'Ctrl+Shift+A'
        assert j.acoes['buscar'].shortcut().toString() == 'Ctrl+F'
        j.close()

    @caso
    def leitor_epub():
        b = bib()
        L.CFG.clear()
        L.mudar_cfg(tema='original', tam=L.TAM_PADRAO, duas=True)
        bj = L.JanelaBiblioteca(b)
        i = b.importar(epub(capitulos=4))
        r = bj.abrir_livro(i)
        r.resize(900, 760)
        r.show()
        processar(60)
        assert r.area.colunas() == 1, 'janela estreita mostra uma página'
        assert r.m.total(), 'não paginou em segundo plano'
        assert r.acoes['indice'].shortcuts()[0].toString() == 'Ctrl+Shift+T'
        assert r.acoes['marcador'].shortcut().toString() == 'Ctrl+D'
        assert r.acoes['buscar'].shortcut().toString() == 'Ctrl+F'
        assert {s.toString() for s in r.acoes['aumentar'].shortcuts()} == {'Ctrl++', 'Ctrl+='}
        assert r.acoes['diminuir'].shortcut().toString() == 'Ctrl+-'
        # setas, trackpad (roda horizontal) e espaço viram as páginas
        QTest.keyClick(r.area, Qt.Key_Right)
        QTest.keyClick(r.area, Qt.Key_Right)
        assert (r.m.cap, r.m.pag) != (0, 0)
        g = r.m.global_(r.m.cap, r.m.pag)
        QTest.keyClick(r.area, Qt.Key_Left)
        assert r.m.global_(r.m.cap, r.m.pag) == g - 1
        ev = QWheelEvent(QPointF(200, 200), QPointF(200, 200), QPoint(), QPoint(-240, 0), Qt.NoButton, Qt.NoModifier,
                         Qt.NoScrollPhase, False)
        QApplication.sendEvent(r.area, ev)
        assert r.m.global_(r.m.cap, r.m.pag) == g
        # duas páginas na janela larga
        r.resize(1400, 820)
        processar(60)
        assert r.area.colunas() == 2 and len(r.m.folhas(2)) == 2
        g = r.m.global_(r.m.cap, r.m.pag)
        r.proxima()
        assert r.m.global_(r.m.cap, r.m.pag) == g + 2, 'com duas páginas devia avançar duas'
        # marcador (⌘D) liga e desliga
        r.alternar_marcador()
        assert r.marcador_visivel() and len(b.livros[i]['marcadores']) == 1
        assert r.acoes['marcador'].text() == 'Remover Marcador'
        r.alternar_marcador()
        assert not r.marcador_visivel() and not b.livros[i]['marcadores']
        r.alternar_marcador()
        # selecionar com o mouse abre a bolha de cores; a cor vira um destaque
        rs = r.area.retangulos()
        p1 = rs[0].topLeft() + QPointF(40, 30)
        p2 = rs[0].topLeft() + QPointF(260, 120)
        sinal = []
        r.area.selecionou.connect(lambda loc, ret: sinal.append(loc))
        QTest.mousePress(r.area, Qt.LeftButton, Qt.NoModifier, p1.toPoint())
        QTest.mouseMove(r.area, p2.toPoint())
        ev = QEvent(QEvent.MouseMove)
        from PyQt5.QtGui import QMouseEvent
        QApplication.sendEvent(r.area, QMouseEvent(QEvent.MouseMove, p2, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(r.area, Qt.LeftButton, Qt.NoModifier, p2.toPoint())
        processar()
        assert sinal and sinal[0]['fim'] > sinal[0]['ini'], sinal
        bolha = r.bolha
        assert isinstance(bolha, L.BolhaSelecao) and bolha.isVisible()
        bolha.cor('verde')
        ds = b.livros[i]['destaques']
        assert len(ds) == 1 and ds[0]['cor'] == 'verde' and ds[0]['texto'], ds
        assert ds[0]['rotulo'].startswith('Capítulo')
        # nota no destaque
        r.editar_nota(ds[0], r.area.ret_global(ds[0]['loc']))
        nota = r.bolha
        nota.ed.setPlainText('Lembrar disto')
        nota.close()
        assert b.livros[i]['destaques'][0]['nota'] == 'Lembrar disto'
        r.alternar_notas(True)
        assert r.notas.isVisible() and r.notas.lista.count() == 1
        r.notas.mostrar('marcadores')
        assert r.notas.lista.count() == 1
        img = r.grab()
        assert not img.isNull()
        # Aa: tema, fonte e tamanho
        aa = r.abrir_aa()
        assert isinstance(aa, L.BolhaAa) and len(aa.temas) == 4
        aa.temas['sepia'].click()
        assert L.cfg()['tema'] == 'sepia' and r.tema == 'sepia'
        pos = dict(r.m.posicao())
        n_antes = r.m.pg.paginas(r.m.cap)
        aa.maior.click()
        aa.maior.click()
        assert L.cfg()['tam'] == L.TAM_PADRAO + 2 and r.m.pg.estilo.px == L.TAMANHOS[L.TAM_PADRAO + 2]
        assert r.m.pg.paginas(r.m.cap) > n_antes
        ini, fim = r.m.pg.inicio_da_pagina(r.m.cap, r.m.pag), r.m.pg.fim_da_pagina(*r.m.folhas(2)[-1])
        assert r.m.cap == pos['cap'] and ini <= pos['pos'], 'mudar a letra perdeu a página'
        aa.close()
        r.diminuir()
        assert L.cfg()['tam'] == L.TAM_PADRAO + 1
        for k in L.ORDEM_TEMAS:
            r.mudar_tema(k)
            assert not r.grab().isNull()
        # índice: clicar leva ao capítulo
        ind = r.abrir_indice()
        alvo = next(k for k in range(ind.lista.count()) if ind.lista.item(k).text().startswith('Capítulo 3'))
        ind._ir(ind.lista.item(alvo))
        assert r.m.cap == 3 and r.b_voltar.isVisible()
        r.voltar_historico()
        assert r.m.cap != 3 or r.m.pag != 0
        # buscar no livro
        bb = r.abrir_busca('cooperativa')
        bb.buscar()
        assert bb.lista.count() > 0 and 'resultado' in bb.info.text()
        bb._ir(bb.lista.item(0))
        assert r.area.busca and r.m.texto(r.area.busca).lower() == 'cooperativa'
        bb.close()
        # fechar e abrir de novo: volta à mesma página
        pos = r.m.posicao()
        r.close()
        assert b.livros[i]['posicao'] == pos and b.livros[i]['progresso'] > 0
        r2 = bj.abrir_livro(i)
        r2.resize(1400, 820)
        processar(40)
        assert r2.m.cap == pos['cap'] and r2.m.pg.pagina_de(pos['cap'], pos['pos']) == r2.m.pag
        assert bj.bib.lista('lendo')[0]['id'] == i
        # ler até o fim leva para Concluídos
        r2.ir_global(r2.m.total() - 4)
        for _ in range(6):
            r2.proxima()
        assert b.livros[i]['estado'] == 'concluido'
        r2.close()
        bj.close()

    @caso
    def leitor_pdf():
        if not D.pdf_disponivel():
            print('      (sem python3-poppler-qt5: leitor de PDF não testado aqui)')
            return
        b = bib()
        L.CFG.clear()
        bj = L.JanelaBiblioteca(b)
        i = b.importar(pdf(paginas=5))
        r = bj.abrir_livro(i)
        r.resize(1400, 820)
        r.show()
        processar()
        assert r.m.tipo == 'pdf' and r.area.colunas() == 2 and r.m.total() == 5
        r.proxima()
        assert r.m.pag == 2
        r.alternar_marcador()
        assert b.livros[i]['marcadores'][0]['posicao'] == {'pag': 2}
        loc = {'pag': 2, 'ini': 0, 'fim': 3}
        d = r.destacar(loc, 'amarelo')
        assert d['texto'] and d['rotulo'] == 'Página 3'
        assert r.area.ret_global(loc).width() > 5
        r.mudar_tema('noite')
        assert not r.grab().isNull()
        bb = r.abrir_busca('cooperativa')
        bb.buscar()
        assert bb.lista.count() > 0
        r.close()
        assert b.livros[i]['posicao'] == {'pag': 2}
        bj.close()

    @caso
    def abrir_com_do_celeiro():
        b = bib()
        L.CFG.clear()
        L.BIBLIOTECA.clear()
        L.JANELAS.clear()
        f = epub(capitulos=2, titulo='Vindo dos Arquivos')
        r = L.abrir_arquivos([f], b)
        assert r is not None and r.livro()['titulo'] == 'Vindo dos Arquivos'
        assert len(b.livros) == 1 and L.JANELAS
        r2 = L.abrir_arquivos([f], b)
        assert r2 is r and len(b.livros) == 1, 'abrir de novo duplicou ou abriu outra janela'
        AVISOS.clear()
        assert L.abrir_arquivos([os.path.join(TMP, 'nao-existe.epub')], b) is None and AVISOS
        r.close()
        L.BIBLIOTECA[0].close()

    @caso
    def tema_original_segue_o_sistema():
        L.CFG.clear()
        L.mudar_cfg(tema='original')
        os.environ['MACBOOK_APARENCIA'] = 'escuro'
        try:
            assert L.tema_efetivo() == 'noite' and L.cores()['fundo'].lightness() < 128
            L.mudar_cfg(tema='sepia')
            assert L.tema_efetivo() == 'sepia'
        finally:
            os.environ['MACBOOK_APARENCIA'] = 'claro'
        L.mudar_cfg(tema='original')
        assert L.tema_efetivo() == 'original'

    @caso
    def marca_e_desktop():
        desk = (AQUI / 'macbook-livros.desktop').read_text()
        assert 'application/epub+zip' in desk and 'application/pdf' in desk and 'Exec=macbook-livros %F' in desk
        assert L.nome_app() == 'Livros'
        assert (AQUI / 'macbook-livros.svg').exists()

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    livros: {c.__name__.replace("_", " ")}')
        except Exception as e:
            print(f'FALHA livros: {c.__name__.replace("_", " ")}\n        → {e!r}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Livros: {ok}/{len(sel)} OK' + ('' if D.pdf_disponivel() else ' (PDF sem Poppler: casos reduzidos)'))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0 if ok == len(sel) else 1)


if __name__ == '__main__':
    main()
