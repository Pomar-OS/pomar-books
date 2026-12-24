# Integrar: Livros

Tudo está em `scripts/remote/arquivos/livros/` (livros.py, livrosdoc.py, amostra.py, instalar.sh,
macbook-livros.desktop, macbook-livros.svg, teste_livros.py, README.md). Fora desta pasta nada foi alterado.

**Marca** (proposta; não editei os pacotes): chave `livros`, lida com `marca.nome('livros', 'Livros')` (título da
janela, nome do app, "Sobre"). Em `marca/pomar/nomes` e `marca/apple/nomes`:

```
livros=Livros
livros.genero=m
palavras.livros=livros;leitor;
```

(no pacote `apple`, `palavras.livros=livros;books;ibooks;` — o nome do app da Apple em português já é "Livros").
Se entrar em `comum/marca.py ▸ PADRAO`, acrescentar `'livros': 'Livros', 'livros.genero': 'm'` e rodar
`comum/teste_marca.py`.

## 1. Instalação (75-macos.sh)

Depois de instalar os apps do macOS (perto do Notas, antes do bloco "7) Aplica agora na sessão aberta"):

```bash
# Livros (biblioteca e leitor de EPUB e PDF); EPUB abre aqui, PDF continua na Pré-Visualização
bash "$ARQ/livros/instalar.sh" "$DESKTOP_USER" || aviso "Livros não instalado"
```

No bloco `--remover`:

```bash
  bash "$ARQ/livros/instalar.sh" --remover "$DESKTOP_USER" || true
```

Pacotes: só `python3-poppler-qt5` (o script instala se faltar; já vem com o PDF da Pré-Visualização). Sem
QtWebEngine. O `instalar.sh` grava `application/epub+zip → macbook-livros.desktop` no `mimeapps.list` do usuário;
o `.desktop` declara também `application/pdf`, então o Livros aparece no "Abrir com" dos Arquivos para PDF sem
mudar o padrão (que segue `macbook-previa.desktop`).

Em `70-usuario.sh`, se quiser o padrão também lá (opcional, o instalar.sh já faz):

```bash
padrao macbook-livros.desktop application/epub+zip
```

## 2. Apps e Dock (não editei)

- Apps: `macos/launchpad.py` já põe `'macbook-livros.desktop'` em **Informação e Leitura**; nada a fazer.
- Dock padrão: no Mac o Livros não fica na Dock; não acrescentar.

## 3. Testes (85-testes.sh)

```bash
teste_app "Livros"               livros/teste_livros.py   /usr/local/bin/macbook-livros
```

Checagens:

```bash
chk "EPUB abre no Livros"           "[ \"\$(como_user xdg-mime query default application/epub+zip)\" = macbook-livros.desktop ]"
chk "PDF continua na Pré-Visualização" "[ \"\$(como_user xdg-mime query default application/pdf)\" = macbook-previa.desktop ]"
chk "Livros no Abrir com de PDF"    "grep -q 'application/pdf' /usr/local/share/applications/macbook-livros.desktop"
```

Capturas (o livro e o PDF de exemplo são gerados pelo `amostra.py`, texto próprio sem direitos de terceiros):

```bash
  python3 "$ARQ/livros/amostra.py" /tmp/livros-amostra >/dev/null 2>&1 || true
  app 47e-livros-biblioteca      macbook-livros
  app 47f-livros-leitor          macbook-livros /tmp/livros-amostra/o-pomar-de-inverno.epub
  app 47g-livros-aa              macbook-livros /tmp/livros-amostra/o-pomar-de-inverno.epub --mostrar=aa
  app 47h-livros-pdf             macbook-livros /tmp/livros-amostra/caderno-de-campo.pdf
```

Para a página do app: `docs/imagens/livros.png` (biblioteca), `livros-leitor.png` (duas páginas, Original),
`livros-sepia.png` (com a bolha Aa) e `livros-noite.png` — as capturas da VM estão listadas no relatório.

## 4. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Livros próprio (`macbook-livros`, PyQt5) para EPUB e PDF, no lugar de Foliate/Calibre/Okular | Biblioteca, coleções, temas, destaques com notas e marcadores no jeito do Mac, com o nosso visual; leve |
| 2026-12-24 | EPUB lido por conta própria (zipfile + ElementTree: container.xml → OPF → spine, nav do EPUB 3 ou NCX, capa) e diagramado com `QTextDocument` paginado (`setPageSize`), um por capítulo | Sem dependência nova. Medido na VM: 43 páginas em 0,17 s; o app aberto com um livro usa ~188 MB de RSS (57 MB anônimos), o mesmo que Notas (175 MB) e Pré-Visualização (178 MB). QtWebEngine não está instalado para Python (`python3-pyqt5.qtwebengine` + webchannel), e cada janela levaria um Chromium inteiro (processos de render e de GPU, +150–250 MB) numa HD 3000 com OpenGL 3.3 |
| 2026-12-24 | O CSS da editora é descartado; ficam itálico, negrito, alinhamento e as imagens (cabem na coluna) | O tema e a fonte escolhidos mandam (como o leitor do Mac com fonte própria); o Qt só entende um pedaço de CSS e o resto quebraria a paginação |
| 2026-12-24 | Paginação em segundo plano, um capítulo por volta do laço de eventos; posição guardada como (capítulo, caractere) | A primeira página aparece na hora; mudar fonte, tamanho ou janela mantém o leitor no mesmo trecho |
| 2026-12-24 | PDF pelo Poppler (`python3-poppler-qt5`), o mesmo motor da Pré-Visualização; destaques do PDF por palavra, guardados no índice (o PDF não é alterado) | Sem dependência nova; a cópia na biblioteca fica intacta |
| 2026-12-24 | Biblioteca em `~/.local/share/pomar/livros` (cópias + `biblioteca.json` gravado de forma atômica + capas em cache); remover manda a cópia para a Lixeira (kioclient5/gio), nunca apaga | Como o app do Mac, que copia o livro para a biblioteca; regra do projeto: exclusão só pela Lixeira |
| 2026-12-24 | EPUB abre no Livros por padrão; PDF continua na Pré-Visualização, com o Livros no "Abrir com" | No Mac, PDF abre no Preview e o leitor de livros é opcional para PDF |
| 2026-12-24 | Tema Original acompanha o modo escuro do sistema (vira Noite) | Como o "combinar com a aparência do sistema" do Mac; Sépia, Cinza e Noite ficam fixos |

## 5. scripts/publicar/apps.py

```python
    dict(repo='pomar-books', nome='Livros', en='Books', pagina='livros',
         papel='Livros', papel_en='Books',
         fontes=['livros'], bin='macbook-livros',
         imagens=['livros', 'livros-leitor', 'livros-sepia', 'livros-noite'],
         resumo='Biblioteca e leitor de EPUB e PDF: coleções, temas de leitura, destaques com notas, marcadores e busca, tudo no próprio computador.',
         resumo_en='A library and reader for EPUB and PDF: collections, reading themes, highlights with notes, bookmarks and search, all on your own computer.',
         itens=['Biblioteca com Lendo Agora, Quero Ler, Concluídos, Livros, PDFs e as suas coleções; capas com o progresso embaixo',
                'Ordenar por recentes, título ou autor; buscar sem se preocupar com acentos',
                'Páginas de verdade, duas lado a lado em janela larga; setas e trackpad viram as páginas; régua de páginas',
                'Temas Original, Sépia, Cinza e Noite, fontes e tamanho no botão Aa',
                'Índice, marcadores, destaques em cinco cores ou sublinhado, notas e o painel Notas e Destaques',
                'Adicionar pelo menu, arrastando ou pelo “Abrir com”; remover manda a cópia para a Lixeira'],
         itens_en=['A library with Reading Now, Want to Read, Finished, Books, PDFs and your own collections; covers with progress underneath',
                   'Sort by recent, title or author; search without worrying about accents',
                   'Real pages, two side by side in a wide window; arrow keys and the trackpad turn pages; a page slider',
                   'Original, Sepia, Gray and Night themes, fonts and size in the Aa button',
                   'Table of contents, bookmarks, highlights in five colours or underline, notes and the Notes & Highlights panel',
                   'Add from the menu, by dragging or with “Open With”; removing sends the copy to the Trash'],
         atalhos=[('⇧⌘A', 'adicionar à biblioteca', 'add to library'), ('⌘N', 'nova coleção', 'new collection'),
                  ('⌘F', 'buscar', 'find'), ('⇧⌘T', 'índice', 'table of contents'),
                  ('⇧⌘N', 'notas e destaques', 'notes and highlights'), ('⌘D', 'marcador', 'bookmark'),
                  ('⌘+ / ⌘- / ⌘0', 'tamanho da letra', 'font size'), ('← / →', 'virar a página', 'turn the page'),
                  ('⌘[', 'voltar', 'back'), ('⌃⌘F', 'tela cheia', 'full screen'),
                  ('⌘⌫', 'remover da biblioteca', 'remove from library')]),
```

Créditos (pt/en): Poppler (GPL-2+), para PDF.

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Livros → Livros (`macbook-livros`) | Books → Livros (`macbook-livros`) |
| Livros ▸ Arquivo ▸ Adicionar à Biblioteca… → o mesmo (⇧⌘A) | Books ▸ File ▸ Add to Library… → the same (⇧⌘A) |
| Livros ▸ Aparência (Aa): temas e fontes → o mesmo botão Aa (Original, Sépia, Cinza, Noite) | Books ▸ Appearance (Aa): themes and fonts → the same Aa button (Original, Sepia, Gray, Night) |
| Livros ▸ Visualizar ▸ Notas e Destaques → o mesmo (⇧⌘N) | Books ▸ View ▸ Notes & Highlights → the same (⇧⌘N) |
| Livros ▸ Coleções (Quero Ler, Concluídos, as suas) → as mesmas | Books ▸ Collections (Want to Read, Finished, your own) → the same |
| Livraria, audiolivros e sincronização pelo iCloud → não há (só local) | Book Store, audiobooks and iCloud sync → not available (local only) |

## 6. Limitações

- Sem loja, audiolivros, sincronização, DRM e EPUB de layout fixo; o CSS da editora não é aplicado; sem hifenização
  nem animação de virar a página.
- Destaques de PDF não são gravados dentro do PDF (ficam no índice da biblioteca).
- A paginação é por capítulo: os números de página mudam com a fonte, o tamanho e a janela (como no Mac).
