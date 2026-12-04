# vigiar --auto: o rodapé segue a conta, com flag por vigia

## Objetivo
Em 2026-11-15, numa vigia `--auto` do WhatsApp pessoal com o Oscar Eduardo, o Luís pediu para tirar do rodapé a parte que diz que ele não está vendo. O registro está em `~/.rainforest/ideias.jsonl` (`obs-rodape-auto-sem-revisao`). O `commands/vigiar.md` (seção 6) fixa um rodapé só: `🤖 _Resposta automática do assistente do Luís Montes, sem revisão dele._`.

A skill `message-standards` já mudou a regra 1a em luisfmontes/message-standards#6: na conta pessoal o rodapé sai sem "sem revisão dele", na de trabalho fica, e a vigia pode trocar por flag. Falta o `vigiar.md` seguir a regra.

## Decisões fechadas
- **D1 — O rodapé do `--auto` segue a conta resolvida no passo 1.** Na conta `pessoal` (alias do `~/.whatsapp-mcp/accounts.json`), o rodapé é `🤖 _Resposta automática do assistente do Luís Montes._`. Em qualquer outra conta, e em instalação de conta única, fica o rodapé com "sem revisão dele". Porquê: na conta pessoal quem recebe é gente próxima, e o aviso soa como "ele não está vendo". Na de trabalho, o cliente executa a instrução e precisa saber que ninguém conferiu. Decidido pelo Luís em 2026-12-03 (A+C). atende: `obs-rodape-auto-sem-revisao`.
- **D2 — `--com-aviso` e `--sem-aviso` vencem a conta.** São para quando a conta não acerta o caso (cliente no WhatsApp pessoal, amigo no de trabalho). Elas entram na descrição do Monitor junto com `--auto`, para que todo rearme e toda resposta leiam a escolha de volta. Sem flag e com dúvida, o aviso fica. atende: `obs-rodape-auto-sem-revisao`.

## Avaliado e descartado
- **Tirar o aviso sempre.** Um cliente que executa uma instrução (apagar registro, rodar SQL) precisa saber que ninguém conferiu. Foi a razão da regra 1a em 2026-09-24.
- **Decidir pelo contato, e não pela conta.** Não existe cadastro de quem é cliente. A conta é o sinal que a vigia já tem no passo 1, e a flag cobre a exceção.

## Fora de escopo
- O `watch_chat.py`: o rodapé é texto da mensagem, e o script não o vê.

## Varredura
docs/rainforest/varredura/2026-12-03-rodape-auto.txt: nenhuma Issue ou PR aberto trata do rodapé do `--auto`. As Issues #35 e #52 estão fechadas, e os PRs #39 e #53 (mergeados) deixaram o rodapé como está hoje.

## Em aberto
nada
