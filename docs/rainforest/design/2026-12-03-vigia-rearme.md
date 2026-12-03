# Vigia: arme com prazo conta o ocioso de agora, e o fio inteiro a cada evento

## Objetivo
Entre 2026-11-16 e 2026-11-27 a vigia falhou quatro vezes com um contato esperando resposta. Os registros estão em `~/.rainforest/ideias.jsonl`:

- **`obs-2026-11-19-vigia-idle-conta-da-ultima-atividade`.** A vigia da Janaina foi rearmada com `--idle` igual aos segundos até as 19h e saiu às 17h com `END: 167 min with nothing new`. O `watch_chat.py` mede o ocioso a partir do `last_activity` gravado no arquivo de estado (14:18), não a partir do rearme (`scripts/watch_chat.py:140` e `:261`).
- **`vigia-religada-perdeu-pode-ir`.** O "pode ir" do Rangel às 15:20 não gerou aviso na vigia religada. A hipótese é o mesmo defeito: a vigia rearmada com estado antigo já nasce vencida e sai com `END` antes da mensagem chegar.
- **`vigia-aviso-perdido-na-compactacao`.** A vigia imprimiu `NEW MESSAGES` durante uma compactação, e o aviso não chegou ao turno. O Rangel ficou uma hora sem resposta.
- **`vigia-auto-ler-mensagens-do-luis-no-fio`, `whatsapp-resposta-citada-ler-o-quote-antes-de-perguntar`, `vigia-auto-pode-compilar-estendeu-ambiente` e `vigia-auto-parou-em-decisao-de-conteudo-2026-11-27`.** O texto do `commands/vigiar.md` deixa quatro lacunas:
  - não manda ler as mensagens do Luís no fio;
  - não manda ler o "reply to" da resposta curta;
  - não limita o "pode ir" do contato ao ambiente que o Luís autorizou;
  - não separa orientar o contato a usar uma rotina padrão de executar uma ação destrutiva.

## Decisões fechadas
- **D1 — O arme com prazo conta o ocioso a partir de agora; o rearme simples continua contando do estado.** Entra a flag `--idle-do-arme`: com ela, o `run` usa o horário atual como `last_activity` e grava isso no estado. Sem ela, nada muda, e o ocioso conta do `last_activity` salvo. O `vigiar.md` usa a flag no primeiro arme quando o Luís dá um prazo ("vigia até as 19h") ou quando uma vigia parada é religada. O rearme a cada 30 min, pelo teto do Monitor, repete o mesmo comando sem a flag e segue no relógio que o arme gravou. Porquê: quem arma com prazo espera N segundos a partir de agora, e a vigia sem ninguém escrevendo precisa continuar encerrando sozinha. Decidido pelo Luís em 2026-12-03 (Q1 A), depois de o revisor achar que zerar o relógio em todo arme fazia a vigia nunca encerrar. atende: `obs-2026-11-19-vigia-idle-conta-da-ultima-atividade`, `vigia-religada-perdeu-pode-ir`.
- **D2 — A cada evento, ler o fio desde a última mensagem tratada.** O passo 4.1 do `vigiar.md` passa a listar o chat desde a última mensagem tratada, incluindo as do Luís (`is_from_me`) e o "reply to" de resposta curta. O que o Luís já respondeu no fio está decidido. Resposta curta ambígua se desambigua pelo quote, não por pergunta. atende: `vigia-auto-ler-mensagens-do-luis-no-fio`, `whatsapp-resposta-citada-ler-o-quote-antes-de-perguntar`.
- **D3 — Na volta de uma compactação com vigia armada, ler o fio antes de qualquer outra coisa.** Aviso que disparou durante a compactação não chega ao turno. O mesmo vale quando há um "pode ir" pendente e a conversa com o Luís retoma: o chat se confere sem depender só da notificação. atende: `vigia-aviso-perdido-na-compactacao`, `vigia-religada-perdeu-pode-ir`.
- **D4 — A seção 6 ganha três limites.**
  - O "pode ir" ou "pode compilar" do contato libera só o ambiente que o Luís autorizou. Ambiente novo sobe ao Luís.
  - "Não é defeito", sobre dado do cliente, só se afirma com o dado consultado. Sem a consulta, a resposta é hipótese e se diz como hipótese.
  - Decisão de conteúdo com recomendada clara sai no `--auto`. Orientar o contato a usar uma rotina padrão, com conferência antes, não é a "ação destrutiva" da lista de parada, que trata do que o assistente executa.

  atende: `vigia-auto-pode-compilar-estendeu-ambiente`, `vigia-auto-parou-em-decisao-de-conteudo-2026-11-27`.

## Avaliado e descartado
- **O ocioso sempre a partir do arme** (a primeira versão do D1). O Monitor derruba o processo a cada 30 min e o `vigiar.md` manda rearmar. Com o relógio zerado em todo arme, o `END` das 2h nunca chegava, e a vigia só parava quando o Luís mandava. O revisor mediu isso com um harness na base e na branch.
- **Flag `--ate HH:MM` no `watch_chat.py`.** Com o `--idle-do-arme`, quem arma calcula o `--idle` a partir de agora, e com o chat calado a vigia encerra no prazo. Uma mensagem perto do prazo reinicia a contagem e a vigia passa dele, o que é o desejado: não se larga uma conversa ativa no meio. Um teto absoluto cortaria justo esse caso.
- **Notificar a compactação por hook.** A vigia já usa o Monitor, que avisa uma vez por linha. A perda acontece na compactação, que está fora do alcance deste repositório. A defesa possível é ler o fio na volta (D3).

## Fora de escopo
- **#55** (`.csv` chega como `.csv.xls`): exige mudar o `main.go` e recompilar a bridge em uso. Segue como Issue.
- **#56** (`410 media_gone`).
- **`mensagem-alheia-tomada-como-minha`**: marcar a sessão de origem na mensagem enviada pede design próprio. Segue plantada.
- **Itens de auto-checagem do `message-standards`** (verbo que bate com a operação, origem do erro, rodapé do `--auto`): ficam no outro repositório, em PR próprio.

## Varredura
docs/rainforest/varredura/2026-12-03-vigia-rearme.txt — nenhuma Issue ou PR trata do ocioso contado a partir do estado. O PR #32 criou o `--idle`. O #53 e o #58 mexeram na seção 6 sem tocar em ambiente autorizado nem em "pode ir". A #56 é de mídia e fica fora.

## Em aberto
nada
