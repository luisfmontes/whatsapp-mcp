# Impasse: 2026-12-09-prompt-injection-whatsapp

Data: 2026-12-09. A revisão reprovou três vezes e o teto parou o laço.

## O que reprovou em cada volta

- **Volta 1 (8 achados, 3 de design):** prefixo `\\?\` no guard do `send_file`, transcrição no log, janela principal lendo o chat, envelope incompleto (D3), `Skill` livre (D6), hook sem sonda, recusa sem `~/.claude.json` (D4), `--servidor` no setup. O Luís decidiu os três de design; os oito fecharam.
- **Volta 2 (9 achados):** releitura com contexto, `enviadas` por `list_messages`, ids crus, caminho do plugin, stderr do ffmpeg, nome do comando, notas de prática, `--servidor` único, `topic`. Oito fecharam.
- **Volta 3 (4 achados, 1 de design):**
  1. `before=0` não lê só a mensagem: a bridge troca 0 pelo padrão 5 (`main.go:5322-5329`).
  2. O `send_message` não devolve id (`main.go:2114`), então o relato K4 não tem como trazer o id de `enviadas`.
  3. Id cru no aviso de falha de contexto (`whatsapp.py:708`), preexistente.
  4. [design] D6: o respondedor envia qualquer arquivo de `WHATSAPP_SEND_FILE_ALLOW`.

## Por que não convergiu

A mesma classe (texto ou id escolhido pelo remetente chegando à janela principal) voltou a cada volta por uma porta que a anterior não olhou. A volta 3 fez o inventário da classe, e o que sobrou não é mais da classe: são duas premissas falsas do plano sobre a bridge (0 como "sem contexto" e o id devolvido pelo envio).

## O que o Luís decidiu (2026-12-09, "recomendado")

- Uma quarta volta, com os consertos 1, 2 e 3:
  - 1: `conferir_mensagem.py` ganha um modo que devolve só a mensagem pedida, com o texto cercado;
  - 2: a janela principal confere os envios contando no banco as mensagens do dono no chat desde o despacho, sem id vindo do agente; o K4 deixa de pedir id;
  - 3: o id do aviso passa pelo `_id_exibivel` e o erro não é impresso.
- D6, opção A: o `send_file` do respondedor envia só da pasta de mídia do chat vigiado; o `WHATSAPP_SEND_FILE_ALLOW` vale para a janela principal, que envia com o ok do dono.
- A delegação do primeiro contato fica só no P12_DEV.

## Volta 4 (2026-12-09)

A quarta revisão fechou os 4 achados da terceira e não achou furo de segurança novo. Reprovou por 7 achados de manutenção:
1. duplicata sem teste que a prenda (`_delimitar_externo` e `_id_exibivel` copiados no `conferir_mensagem.py`);
2. design (D5, D9) e plano (tarefas 4 e 8) descrevendo o mecanismo antigo;
3. URI do SQLite sem escape no hook (caminho com `#` ou `%` falha fechado sem causa);
4. sonda do arme aceita exit 2 de script ausente;
5. nenhum teste com o formato real de timestamp da bridge;
6. relógio local adiantado faz um envio real contar como "não saiu";
7. nome de terceiro na varredura do fluxo.

## O que o Luís decidiu (2026-12-09)

"sim libero enquanto vc achar necessario": voltas extras liberadas enquanto a janela principal julgar necessário. Os achados 2 e 7 são documentos do fluxo e foram corrigidos pela janela principal; os outros cinco vão ao executor na quinta volta.

## Volta 5 (2026-12-09)

A quinta revisão fechou 6 dos 7 achados da quarta. O sétimo (margem de relógio) abriu um defeito de contagem: a janela de 2 minutos sobrepõe a rodada anterior e contaria de novo uma resposta já registrada. Vieram também dois achados [baixa]: nome de servidor com `_` aceito pelo instalador mas não pelo hook, e `send_audio_message` sem a recusa da D4 (preexistente).

Sexta volta, sob a liberação "enquanto vc achar necessario", feita pela janela principal por serem três ajustes pequenos: o `vigiar.md` guarda os ids já contados e só confirma e registra os da rodada; o instalador exige nome `whatsapp[A-Za-z0-9-]*`, com teste e mutação vermelha; o `send_audio_message` fica como resíduo aceito no design.
