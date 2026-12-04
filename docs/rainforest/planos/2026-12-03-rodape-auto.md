# Plano: vigiar --auto, o rodapé segue a conta, com flag por vigia

Design: docs/rainforest/design/2026-12-03-rodape-auto.md

## O que não pode quebrar
- A lista de exceções da seção 6 do `commands/vigiar.md`, que continua sendo a lista inteira.
- A regra do "me" antes do rodapé (seção 6), que vale para os dois rodapés.
- O `--chamado`, que continua lido de volta da descrição do Monitor.

## Tarefas

### 1. Rodapé por conta e as flags `--com-aviso`/`--sem-aviso` [tipo: docs]
atende: D1, D2
arquivos: `commands/vigiar.md`, `README.md` (a linha do `--auto` na seção do vigiar)
depende de: nenhuma
- **Linha de `$ARGUMENTS`:** com `--auto`, aceitar também `--com-aviso` ou `--sem-aviso`.
- **Seção 3, descrição do Monitor:** levar a flag junto com `--auto` (por exemplo, `vigia <contact> --auto --sem-aviso`), para os rearmes e as respostas lerem a escolha de volta.
- **Seção 6, rodapé:** os dois textos exatos. A conta `pessoal` usa o rodapé curto, as outras contas usam o rodapé com "sem revisão dele". A flag vence a conta. Em dúvida, o aviso fica.
- **README:** a linha do `--auto` diz que o rodapé segue a conta e cita as duas flags.

mutacao: n/a
  motivo: só instrução em texto; nenhum código lê o vigiar.md nem o README
pronto quando: `grep -c -- "--sem-aviso" commands/vigiar.md` dá 2 ou mais, `grep -c -- "--com-aviso" commands/vigiar.md` dá 2 ou mais, `grep -c "Resposta automática do assistente do Luís Montes._" commands/vigiar.md` dá 1 ou mais, `grep -c "sem revisão dele._" commands/vigiar.md` dá 1 ou mais, `grep -c -- "--sem-aviso" README.md` dá 1 ou mais, e `git diff origin/main -- commands/vigiar.md` não remove nenhuma linha da lista de exceções da seção 6.
