# Livros

Biblioteca e leitor de livros EPUB e documentos PDF, no jeito dos leitores do macOS (Sequoia/Tahoe), feito em
PyQt5, só local. Binário: `macbook-livros`. Ícone, capas desenhadas e o livro de exemplo são próprios do Pomar OS.

- **Biblioteca**: barra lateral com busca, Lendo Agora, Biblioteca, Coleções (Quero Ler, Concluídos, Livros, PDFs)
  e Minhas Coleções (+ Nova Coleção). Grade de capas apoiadas na mesma linha, com NOVO / 37% / LIDO e o "⋯"
  embaixo. Ordenar por Recentes, Título (sem o artigo) ou Autor (sobrenome). Buscar (⌘F) por título ou autor, sem
  acento. Arrastar livros até uma coleção na lateral; arrastar arquivos para a janela importa.
- **Adicionar**: Arquivo ▸ Adicionar à Biblioteca… (⇧⌘A), arrastar e soltar, ou "Abrir com" nos Arquivos (o EPUB abre
  aqui por padrão; o PDF continua na Pré-Visualização e o Livros aparece no "Abrir com"). O livro é copiado para
  `~/.local/share/pomar/livros/arquivos/` (o mesmo arquivo não entra duas vezes).
- **Remover…** (⌘⌫ ou menu do livro) pergunta e manda a cópia para a Lixeira (kioclient5, ou gio); se a Lixeira
  falhar, nada é apagado.
- **Leitor**: páginas de verdade, duas lado a lado em janela larga (Aa ▸ Duas Páginas). Setas, espaço, Page Up/Down
  e o trackpad (deslizar ou rolar) viram as páginas. Régua de páginas embaixo (aparece com o ponteiro perto) com
  "Página 12 – 13 de 61 · 8 páginas restantes no capítulo".
- **Aa**: A menor / A maior (⌘- / ⌘+, ⌘0 volta), temas Original, Sépia, Cinza e Noite (o Original acompanha o
  modo escuro do sistema), fontes instaladas (cada uma no próprio desenho), Justificar Texto.
- **Índice** (⇧⌘T) com o número da página de cada capítulo; links internos do livro funcionam, com "‹ Voltar".
- **Marcadores** (⌘D liga/desliga; fita vermelha no canto), **destaques** em cinco cores ou sublinhado, com
  **notas** (o quadradinho amarelo na margem abre a nota). Painel **Notas e Destaques** (⇧⌘N), com Destaques e
  Marcadores; clicar leva ao trecho; botão direito muda a cor, edita ou remove.
- **Buscar no livro** (⌘F): lista com o capítulo e o trecho; o resultado fica marcado na página.
- Lembra a página de cada livro (e o progresso que aparece na grade). Chegar à última página lendo leva o livro
  para Concluídos.
- **PDF**: o mesmo motor da Pré-Visualização (Poppler). Uma ou duas páginas, índice (outline), busca, marcadores,
  destaques por palavra e notas; no tema Noite a página é invertida.

Dados: `~/.local/share/pomar/livros/biblioteca.json` (gravação atômica: livros, posição, progresso, marcadores,
destaques, coleções), `arquivos/` (as cópias) e `capas/` (cache em PNG). Preferências: `~/.config/macbook-livros.json`.
Claro/escuro seguem `~/.config/macbook-aparencia` (`MACBOOK_APARENCIA=claro|escuro` força, para testes).

Motor (`livrosdoc.py`, instalado em `/usr/local/share/pomar/livros/`): o EPUB é lido direto do zip (container.xml →
OPF → spine, índice nav do EPUB 3 ou NCX, capa); cada capítulo vira um `QTextDocument` paginado no tamanho da coluna.
O CSS da editora sai (o tema e a fonte mandam); ficam itálico, negrito e alinhamento.

Instalar: `sudo bash instalar.sh [usuário]` (remover: `--remover`). Testes: `python3 teste_livros.py
[/usr/local/bin/macbook-livros]`. Livro e PDF de exemplo: `python3 amostra.py PASTA`.
`macbook-livros livro.epub --mostrar=aa|indice|notas|busca:termo` abre já com a bolha (capturas).

**Não tem**: loja, audiolivros, sincronização, livros com DRM, layout fixo de EPUB (fixed-layout), CSS da editora,
hifenização, animação de virar página.
