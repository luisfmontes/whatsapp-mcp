"""PreToolUse hook: trava o agente respondedor do WhatsApp no contato vigiado.

Contrato K1/K5 em docs/rainforest/planos/2026-12-09-prompt-injection-whatsapp.md.
So biblioteca padrao. Recusa = exit 2 com `gate_respondedor: <motivo>` no stderr.
"""
import json
import os
import pathlib
import re
import sqlite3
import sys
from datetime import datetime, timezone

RESPONDEDORES = {"whatsapp-respondedor", "whatsapp:whatsapp-respondedor"}
SKILL_PERMITIDA = "message-standards"
WA_TOOL = re.compile(r"mcp__(?:whatsapp[^_]*|plugin_whatsapp_[^_]+)__(\w+)")


class Recusa(Exception):
    pass


def recusar(motivo):
    # Bytes em UTF-8: no Windows o stderr padrao usa a pagina de codigo do
    # console, e o harness, que le UTF-8, mostrava "destinat?rio".
    sys.stderr.buffer.write(("gate_respondedor: %s\n" % motivo).encode("utf-8"))
    sys.stderr.flush()
    sys.exit(2)


def caminho(p):
    return os.path.normcase(os.path.realpath(os.path.expanduser(str(p))))


def dentro(alvo, pastas):
    alvo = caminho(alvo)
    for pasta in pastas:
        pasta = caminho(pasta)
        try:
            if os.path.commonpath([alvo, pasta]) == pasta and alvo != pasta:
                return True
        except ValueError:
            continue
    return False


def carregar_vigias():
    arq = os.environ.get("WHATSAPP_VIGIAS_AUTO") or os.path.join(
        os.path.expanduser("~"), ".whatsapp-mcp", "vigias-auto.json")
    vivas = []
    try:
        with open(arq, encoding="utf-8") as f:
            vigias = json.load(f)["vigias"]
        agora = datetime.now(timezone.utc)
        for v in vigias:
            ate = datetime.fromisoformat(v["ate"])
            if ate.tzinfo is None:
                ate = ate.astimezone()
            if ate > agora:
                vivas.append(v)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return vivas


def jids_de(entrada):
    return [str(j).lower() for j in entrada.get("jids") or []]


def destinatario_ok(recipient, entrada):
    jids = jids_de(entrada)
    r = str(recipient).strip()
    if "@" in r:
        return r.lower() in jids
    digitos = re.sub(r"[+\s()\-]", "", r)
    if not digitos.isdigit():
        return False
    for j in jids:
        if j.endswith("@s.whatsapp.net") and digitos in (
                j.split("@")[0], j.split("@")[0].split(":")[0]):
            return True
    return False


def chat_da_mensagem(db, message_id):
    # as_uri() escapa "#", "%" e afins no caminho; montar a URI na mao quebra.
    con = sqlite3.connect(pathlib.Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return [r[0] for r in con.execute(
            "SELECT chat_jid FROM messages WHERE id = ?", (message_id,))]
    finally:
        con.close()


def decidir(tool, args, vivas):
    if tool == "Skill":
        # A ferramenta Skill recebe `skill` (nome) e `args`. So o padrao de
        # mensagens passa; qualquer outra skill carregaria instrucoes alheias.
        if str(args.get("skill") or "").strip() != SKILL_PERMITIDA:
            raise Recusa("skill não permitida ao respondedor")
        return
    if tool == "Read":
        fp = args.get("file_path")
        if not fp or not any(dentro(fp, v.get("media_dirs") or []) for v in vivas):
            raise Recusa("Read fora das pastas de midia da vigia")
        return
    m = WA_TOOL.fullmatch(tool)
    if not m:
        raise Recusa("ferramenta não permitida ao respondedor: %s" % tool)
    acao = m.group(1)
    conta = args.get("account")
    cand = [v for v in vivas if v.get("conta") == conta]
    if not cand:
        raise Recusa("conta fora da vigia")
    if acao in ("send_message", "send_file"):
        ok = [v for v in cand if destinatario_ok(args.get("recipient", ""), v)]
        if not ok:
            raise Recusa("destinatário fora da vigia")
        if acao == "send_file":
            mp = args.get("media_path")
            # So a midia do chat vigiado: a liberacao de envio por variavel
            # vale para a janela principal (com o ok do dono), nunca aqui.
            pastas = ok[0].get("media_dirs") or []
            if not mp or not dentro(mp, pastas):
                raise Recusa("send_file fora das pastas permitidas")
    elif acao in ("list_messages", "get_last_interaction", "download_media"):
        chave = "jid" if acao == "get_last_interaction" else "chat_jid"
        alvo = args.get(chave)
        if not alvo or not any(str(alvo).lower() in jids_de(v) for v in cand):
            raise Recusa("%s fora da vigia" % chave)
    elif acao == "get_message_context":
        mid = args.get("message_id")
        if not mid:
            raise Recusa("mensagem fora da vigia")
        for v in cand:
            try:
                chats = chat_da_mensagem(v["db"], mid)
            except (sqlite3.Error, KeyError, OSError):
                continue
            if chats and all(str(c).lower() in jids_de(v) for c in chats):
                return
        raise Recusa("mensagem fora da vigia")
    else:
        raise Recusa("ferramenta do WhatsApp não permitida ao respondedor: %s" % acao)


def main():
    sempre = "--sempre-respondedor" in sys.argv
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise ValueError("payload nao e objeto")
    except ValueError:
        if sempre:
            recusar("payload ilegível")
        sys.exit(0)
    agent_type = payload.get("agent_type")
    if not sempre and agent_type not in RESPONDEDORES:
        sys.exit(0)
    try:
        vivas = carregar_vigias()
        if not vivas:
            raise Recusa("nenhuma vigia --auto armada")
        args = payload.get("tool_input") or {}
        if not isinstance(args, dict):
            raise Recusa("tool_input inválido")
        decidir(str(payload["tool_name"]), args, vivas)
    except Recusa as e:
        recusar(str(e))
    except Exception as e:  # falha fechada: erro inesperado nunca vira aceite
        recusar("erro interno (%s)" % type(e).__name__)
    sys.exit(0)


if __name__ == "__main__":
    main()
