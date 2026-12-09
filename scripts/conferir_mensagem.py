"""Confere uma mensagem no messages.db da bridge SEM devolver o texto dela.

Serve a janela principal do `vigiar --auto`, que nao pode ler texto de
contato: para confirmar que uma resposta saiu (`enviadas`) ou de quem partiu
uma mensagem (a releitura da delegacao), ela precisa de id, chat, remetente,
sentido e hora, e de mais nada. Esta ferramenta imprime so esses campos, uma
linha JSON por linha encontrada, e nunca `content`, `media_type`, nome ou
qualquer outro campo vindo do remetente. A unica excecao e `--texto`.

Uso:
  python conferir_mensagem.py --db <messages.db> --id <id> --chat <jid> [--chat <jid-lid>] [--texto]
  python conferir_mensagem.py --db <messages.db> --do-dono-desde <ISO> --chat <jid> [--chat <jid-lid>]

Exatamente um entre --id e --do-dono-desde (senao exit 4, erro de uso).

--texto (so com --id): a linha da mensagem pedida (nenhuma vizinha) traz
tambem "texto" = o content cercado como a D3 do servidor faz: todo "<" (e os
sinais parecidos) vira "&lt;" e o texto inteiro vai num unico par
<conteudo-externo>...</conteudo-externo> (vazio sai ""). Sem --texto nunca
sai content.

--do-dono-desde: uma linha {"id","timestamp"} por mensagem is_from_me dos
chats dados com timestamp >= o instante. Nunca texto. Serve a conferir
`enviadas` sem id vindo do agente (o send_message nao devolve id).

Saida e codigo:
  0  uma linha JSON por mensagem achada: {"id","chat_jid","sender","is_from_me","timestamp"}
     (--texto acrescenta "texto"; --do-dono-desde so {"id","timestamp"})
  1  {"erro":"nao-encontrada"}  (id inexistente nos chats dados, ou nenhuma
                                 mensagem do dono desde o instante)
  2  {"erro":"id-invalido"}     (id fora de [A-Za-z0-9]{1,64}; o id e escolhido
                                 pelo cliente de quem envia e pode carregar texto)
  3  {"erro":"banco-ilegivel"}  (nao abriu ou nao leu o banco)
  4  {"erro":"uso"}             (nem --id nem --do-dono-desde, ou os dois;
                                 --texto sem --id; instante ilegivel)

So biblioteca padrao. O banco abre somente leitura, como o watch_chat.py.
"""
import argparse
import json
import pathlib
import re
import sqlite3
import sys
from datetime import datetime

# watch_chat.py mora na mesma pasta (scripts/) e tambem e so stdlib; quando
# este arquivo roda como script, sys.path[0] e essa pasta.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from watch_chat import _id_seguro  # noqa: E402

_ID_RE = re.compile(r"[A-Za-z0-9]{1,64}")

# Copiado de whatsapp-mcp-server/whatsapp.py (ABRE_EXTERNO, FECHA_EXTERNO,
# _MENOR_RE e _delimitar_externo, a D3): este script e stdlib e standalone,
# e o servidor tem dependencias (requests etc.), entao nao da para importa-lo.
# Manter igual aos de la: scripts/test_conferir_mensagem.py compara as duas
# copias (constantes e saidas) e fica vermelho se divergirem.
ABRE_EXTERNO = "<conteudo-externo>"
FECHA_EXTERNO = "</conteudo-externo>"
_MENOR_RE = re.compile("[<\uff1c\ufe64\u2039\u2329\u27e8\u3008\u276c\u276e]")

_TS_RE = re.compile(
    r"(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:\.(\d+))?\s*(Z|[+-]\d\d:?\d\d)?")


def _delimitar_externo(texto):
    if not texto:
        return ""
    return ABRE_EXTERNO + _MENOR_RE.sub("&lt;", texto) + FECHA_EXTERNO


def _instante(valor):
    """Le o timestamp como a bridge o grava ("2026-12-09 10:00:00-03:00", com
    ou sem fracao, o mesmo formato que o watch_chat.py imprime em `first`) ou
    um ISO 8601 ("T", "Z"). Sem fuso conta como hora local. Devolve datetime
    com fuso, ou None se nao der para ler."""
    m = _TS_RE.match(str(valor).strip())
    if not m:
        return None
    dia, hora, frac, off = m.groups()
    texto = f"{dia}T{hora}"
    if frac:
        texto += "." + frac[:6].ljust(6, "0")
    if off == "Z":
        texto += "+00:00"
    elif off:
        texto += off if ":" in off else off[:3] + ":" + off[3:]
    try:
        dt = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.astimezone()


def _db_uri(db_path):
    return pathlib.Path(db_path).resolve().as_uri() + "?mode=ro"


def _linha_json(dado):
    return json.dumps(dado, ensure_ascii=True)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", required=True, help="path of the bridge's messages.db")
    p.add_argument("--id", dest="msg_id", help="message id to check")
    p.add_argument("--do-dono-desde", dest="desde",
                   help="ISO timestamp: list the owner's own messages (id, time) from then on")
    p.add_argument("--texto", action="store_true",
                   help="with --id: also print that one message's text, wrapped as external content")
    p.add_argument("--chat", action="append", required=True,
                   help="chat JID the message must belong to (repeat for the @lid twin)")
    return p.parse_args(argv)


def _do_dono_desde(args, out):
    piso = _instante(args.desde)
    if piso is None:
        print(_linha_json({"erro": "uso"}), file=out)
        return 4
    try:
        conn = sqlite3.connect(_db_uri(args.db), uri=True, timeout=5)
        try:
            marcadores = ",".join("?" * len(args.chat))
            linhas = conn.execute(
                "SELECT id, timestamp FROM messages "
                f"WHERE is_from_me = 1 AND chat_jid IN ({marcadores}) ORDER BY timestamp",
                args.chat,
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        print(_linha_json({"erro": "banco-ilegivel"}), file=out)
        return 3
    achadas = []
    for id_, ts in linhas:
        inst = None if ts is None else _instante(ts)
        if inst is not None and inst >= piso:
            achadas.append((id_, ts))
    if not achadas:
        print(_linha_json({"erro": "nao-encontrada"}), file=out)
        return 1
    for id_, ts in achadas:
        print(_linha_json({"id": _id_seguro(id_), "timestamp": str(ts)}), file=out)
    return 0


def main(argv=None, out=None):
    out = out or sys.stdout
    args = parse_args(argv)
    if (args.msg_id is None) == (args.desde is None) or (args.texto and args.msg_id is None):
        print(_linha_json({"erro": "uso"}), file=out)
        return 4
    if args.desde is not None:
        return _do_dono_desde(args, out)
    if not _ID_RE.fullmatch(args.msg_id):
        print(_linha_json({"erro": "id-invalido"}), file=out)
        return 2
    try:
        conn = sqlite3.connect(_db_uri(args.db), uri=True, timeout=5)
        try:
            marcadores = ",".join("?" * len(args.chat))
            linhas = conn.execute(
                "SELECT id, chat_jid, sender, is_from_me, timestamp, content FROM messages "
                f"WHERE id = ? AND chat_jid IN ({marcadores})",
                [args.msg_id, *args.chat],
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        print(_linha_json({"erro": "banco-ilegivel"}), file=out)
        return 3
    if not linhas:
        print(_linha_json({"erro": "nao-encontrada"}), file=out)
        return 1
    for id_, chat_jid, sender, is_from_me, ts, content in linhas:
        saida = {
            "id": id_,
            "chat_jid": chat_jid,
            "sender": sender,
            "is_from_me": bool(is_from_me),
            "timestamp": None if ts is None else str(ts),
        }
        if args.texto:
            saida["texto"] = _delimitar_externo(content)
        print(_linha_json(saida), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
