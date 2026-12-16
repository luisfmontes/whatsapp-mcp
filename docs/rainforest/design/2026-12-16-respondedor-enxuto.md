# Respondedor do vigiar --auto: model na chamada e contexto enxuto (#66)

## Objetivo
No `--auto`, cada rajada dispara um `whatsapp-respondedor`. Em 5 sessões de 11 a 16/12/2026 o primeiro despacho foi negado por falta de `model` na chamada, e cada respondedor abre com cerca de 40 mil tokens de contexto, quase todo de coisa que ele não usa: o CLAUDE.md e a memória do dono (75 KB) e a lista de todas as skills (66 KB).

Brainstorm conduzido em modo autônomo, a pedido do dono ("no modo automatico"). Toda decisão abaixo é **decidida pela sessão** e fica marcada no PR para veto.

## Decisões fechadas
- **D1 — A seção 6 do `vigiar.md` manda passar `model: "sonnet"` na chamada do agente.** Porquê: o frontmatter já diz `sonnet`, mas hook que exige o modelo na chamada só lê a chamada. Passar o mesmo valor não muda nada em instalação sem esse hook.
- **D2 — O agente ganha `omitClaudeMd: true`.** Porquê: o respondedor não usa o CLAUDE.md do projeto. O do dono manda mostrar o rascunho antes de enviar, o contrário do `--auto`, e instrução privada não deve estar no contexto de quem lê texto de terceiro. Medido com dois agentes de sonda iguais, um com o campo e um sem: o anexo `instructions` some, e o agente sem o campo citou a regra do rascunho.
- **D3 — A `message-standards` entra por `skills:` no frontmatter, e a ferramenta `Skill` sai da lista `tools:`.** Porquê: ter a ferramenta `Skill` faz o harness anexar a lista de todas as skills. Medido na sonda: 19.219 tokens na primeira chamada com a ferramenta e sem a skill carregada, e 16.843 sem a ferramenta e com a skill inteira já no contexto. Poupa também a ida e volta de carregar a skill. E aperta a trava: o agente fica sem ferramenta para carregar skill nenhuma. Skill inexistente no campo não quebra o agente (sonda com nome inventado respondeu normalmente), então instalação sem `message-standards` continua funcionando.
- **D4 — Com `message_standards: sim` e o texto da skill ausente do contexto, o agente para e diz isso em `parou_por`.** Porquê: antes a falha aparecia na chamada da ferramenta. Sem ela, a ausência seria silenciosa e a mensagem sairia fora do padrão.
- **D5 — O `gate_respondedor.py` não muda.** Porquê: a recusa de toda skill fora da `message-standards` continua valendo como segunda camada, e quem tem o agente antigo instalado precisa dela até rodar o instalador.

## Avaliado e descartado
- **Reaproveitar o mesmo respondedor por `SendMessage` a cada rajada:** o contexto cresce a cada rodada, e a vigia roda por horas.
- **Juntar rajadas próximas num despacho só:** das sessões medidas, poucas rajadas vêm a menos de 2 minutos da anterior. O ganho é pequeno e o contato esperaria mais.

## Fora de escopo
- As instruções dos servidores MCP no contexto do agente: não há campo documentado para omiti-las.
- O teto de despachos do rainforest-mind: é a luisfmontes/rainforest-mind#812.

## Varredura
docs/rainforest/varredura/2026-12-16-respondedor-enxuto.txt: nenhuma Issue ou PR anterior trata do custo de contexto do respondedor. O PR #64 criou o agente e a trava, e este design não muda o contrato de destinatário, arquivos nem envelope.

## Em aberto
nada
