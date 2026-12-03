# Plano: vigia — arme com prazo conta o ocioso de agora, e o fio inteiro a cada evento

Design: docs/rainforest/design/2026-12-03-vigia-rearme.md

## O que não pode quebrar
- Os 14 testes atuais de `scripts/test_watch_chat.py`. Entre eles, o `test_d` (o rearme com o mesmo estado não repete nem perde mensagem) e o `test_e` (o ocioso gera `END` e sai com 0).
- O formato do arquivo de estado (`since`, `seen`, `last_activity`), para um estado gravado antes da mudança continuar sendo lido.
- As seções 1 a 3, 4b, 5 e 7 do `commands/vigiar.md`, e a lista de exceções da seção 6, que continua sendo a lista inteira.

## Tarefas

### 1. O arme com prazo conta o ocioso a partir de agora [tipo: implementar]
atende: D1
prova: `python -m unittest scripts.test_watch_chat.TestBurstDetection.test_o_rearme_com_estado_antigo_nao_nasce_vencido`
arquivos: `scripts/watch_chat.py`, `scripts/test_watch_chat.py`, `README.md` (emenda do executar: a frase do `--idle` na seção do vigiar), `commands/vigiar.md` (seção 3: quando usar `--idle-do-arme`, e o rearme sem ela)
depende de: nenhuma
busca:
- repo | grep -n "last_activity" scripts/watch_chat.py | `load_state` (:140) devolve o salvo, e o `run` (:208, :261) mede o ocioso a partir dele
- catalogo | pulado: uma flag nova no `parse_args` e um `if` no `run`, que já existem
desfecho: estender
- Flag nova `--idle-do-arme` (`store_true`). Em `run`, depois de carregar ou semear o estado, com a flag ligada `last_activity` passa a ser o horário atual e é gravado no estado, com um comentário citando o D1. Sem a flag, nada muda. A docstring do módulo e o help do `--idle` dizem de onde o ocioso conta.
- O teste novo `test_o_rearme_com_estado_antigo_nao_nasce_vencido`:
  1. arma a vigia, recebe uma mensagem e derruba o processo;
  2. reescreve o `last_activity` do estado para uma hora atrás;
  3. rearma com `--idle-do-arme` e `idle=3.0`, espera, por até 10 s, o estado registrar o arme, e depois 0,5 s para a vigia ler o banco algumas vezes;
  4. insere uma mensagem e espera `NEW MESSAGES (1)` com o texto dela, e não `END:`.
- O `save_state` tenta o `os.replace` de novo, por até 2 s, quando o Windows recusa com `PermissionError` porque alguém está lendo o estado (achado da revisão, volta 3: o `test_o` lê o arquivo enquanto a vigia grava). O `test_q_save_state_espera_o_leitor_soltar_o_arquivo` segura o estado aberto por 0,3 s e exige que o `save_state` grave; sem o retry, fica vermelho no Windows.
- O teste novo `test_p_rearme_simples_continua_contando_do_estado`: mesmo estado de uma hora atrás, rearme sem a flag com `idle=30`, e espera `END:` com exit 0.

mutacao:
  arquivo: `scripts/watch_chat.py`
  de: `    if args.idle_do_arme:`
  para: `    if False:`
  bateria: `python -m unittest scripts/test_watch_chat.py`
pronto quando: `python -m unittest scripts/test_watch_chat.py` imprime `Ran 17 tests` e `OK`, e sai 0. Com a mutação, o `test_o` falha. Com a mutação inversa (`if True:`, o ocioso sempre do arme), o `test_p` falha porque não recebe `END:`. E `grep -c "idle-do-arme" commands/vigiar.md` dá 2 ou mais.

### 2. O `vigiar.md` lê o fio inteiro, relê na volta da compactação e limita o "pode ir" [tipo: docs]
atende: D2, D3, D4
arquivos: `commands/vigiar.md`
depende de: 1 (as duas mexem no vigiar.md)
- **Passo 4.1 (D2):** listar o chat desde a última mensagem tratada, incluindo as do Luís (`is_from_me`) e o "reply to" da resposta curta. O que o Luís já respondeu no fio está decidido, e resposta curta ambígua se desambigua pelo quote.
- **Seção 3, depois do parágrafo de rearme (D3):** na volta de uma compactação com a vigia armada, ou com um "pode ir" pendente quando a conversa retoma, listar o chat antes de qualquer outra coisa.
- **Seção 6 (D4):** os três limites, como notas da lista de parada. Nenhum item novo entra na lista de exceções.

mutacao: n/a
  motivo: só instrução em texto; nenhum código lê o vigiar.md
pronto quando: `grep -c "is_from_me" commands/vigiar.md` ≥ 1, `grep -c "reply to" commands/vigiar.md` ≥ 1, `grep -c "compaction" commands/vigiar.md` ≥ 1, `grep -c "environment Luís authorized" commands/vigiar.md` ≥ 1, `grep -c "standard routine" commands/vigiar.md` ≥ 1, e `git diff origin/main -- commands/vigiar.md` sem linha removida da seção 5.
