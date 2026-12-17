# Plano: respondedor do vigiar --auto com model na chamada e contexto enxuto (#66)

Design: docs/rainforest/design/2026-12-16-respondedor-enxuto.md

## O que não pode quebrar
- A lista de ferramentas do WhatsApp do agente e a trava `gate_respondedor.py`: nenhuma ferramenta entra, só a `Skill` sai.
- O instalador com vários `--servidor` continua expandindo a linha `tools:`.
- Instalação sem a skill `message-standards` continua respondendo.

## Tarefas

### 1. Frontmatter enxuto, regra 5 do agente e `model` na chamada [tipo: implementar]
atende: D1, D2, D3, D4, D5
prova: `python -m unittest scripts.test_install_protection.TestContextoEnxuto`
arquivos: `agents/whatsapp-respondedor.md`, `commands/vigiar.md`, `scripts/test_install_protection.py`, `README.md`
depende de: nenhuma
busca:
- repo | grep -rn "message-standards" agents commands README.md hooks | os pontos que dizem que o agente carrega a skill
- catalogo | pulado: mudança de frontmatter e de instrução, sem função nova além do teste
desfecho: estender
- `agents/whatsapp-respondedor.md`: `omitClaudeMd: true`, `skills:` com `message-standards`, `Skill` fora de `tools:`. A regra 5 diz que a skill já está no contexto e manda parar quando o pacote diz `sim` e o texto dela não está.
- `commands/vigiar.md`, seção 6: despachar com `model: "sonnet"` na chamada; onde diz que o agente carrega a skill, dizer que ela vem pré-carregada.
- `README.md`: a linha do respondedor restrito diz que a skill vem pré-carregada e que o agente não recebe o CLAUDE.md.
- Classe `TestContextoEnxuto` em `scripts/test_install_protection.py`, sobre o agente **renderizado pelo instalador**: tem `omitClaudeMd: true`, `skills:` só com `message-standards`, `tools:` sem `Skill`; e a seção de despacho do `vigiar.md` manda passar `model: "sonnet"`.

mutacao:
  arquivo: `agents/whatsapp-respondedor.md`
  de: `omitClaudeMd: true`
  para: `omitClaudeMd: false`
  bateria: `python -m unittest scripts.test_install_protection`
  fixture: `TestContextoEnxuto.test_agente_nao_recebe_o_claude_md`
pronto quando: com o instalador real gravando num diretório temporário, o agente instalado sai com os três campos, provado por `python -m unittest scripts.test_install_protection` devolvendo `OK`; e `python -m unittest hooks.test_gate_respondedor` continua `OK`. Depois do merge, `python scripts/install_protection.py` na máquina do dono deixa `~/.claude/agents/whatsapp-respondedor.md` igual ao molde renderizado, e a primeira chamada medida do agente instalado fica abaixo de 40.223 tokens.
