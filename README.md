🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Livros

Biblioteca e leitor de EPUB e PDF: coleções, temas de leitura, destaques com notas, marcadores e busca, tudo no próprio computador.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Livros](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/livros.webp)

## O que faz

- Biblioteca com Lendo Agora, Quero Ler, Concluídos, Livros, PDFs e as suas coleções; capas com o progresso embaixo
- Ordenar por recentes, título ou autor; buscar sem se preocupar com acentos
- Páginas de verdade, duas lado a lado em janela larga; setas e trackpad viram as páginas; régua de páginas
- Temas Original, Sépia, Cinza e Noite, fontes e tamanho no botão Aa
- Índice, marcadores, destaques em cinco cores ou sublinhado, notas e o painel Notas e Destaques
- Adicionar pelo menu, arrastando ou pelo “Abrir com”; remover manda a cópia para a Lixeira

## Atalhos

| Atalho | O que faz |
|---|---|
| ⇧⌘A | adicionar à biblioteca |
| ⌘N | nova coleção |
| ⌘F | buscar |
| ⇧⌘T | índice |
| ⇧⌘N | notas e destaques |
| ⌘D | marcador |
| ⌘+ / ⌘- / ⌘0 | tamanho da letra |
| ← / → | virar a página |
| ⌘[ | voltar |
| ⌃⌘F | tela cheia |
| ⌘⌫ | remover da biblioteca |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

