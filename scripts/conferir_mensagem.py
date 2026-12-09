"""Confere uma mensagem no messages.db da bridge SEM devolver o texto dela.

Serve a janela principal do `vigiar --auto`, que nao pode ler texto de
contato: para confirmar que uma resposta saiu (`enviadas`) ou de quem partiu
uma mensagem (a releitura da delegacao), ela precisa de id, chat, remetente,
sentido e hora, e de mais nada. Esta ferramenta imprime so esses campos, uma
linha JSON por linha encontrada, e nunca `content`, `media_type`, nome ou
qualquer outro campo vindo do remetente.

Uso:
  python conferir_mensagem.py --db <messages.db> --id <id> --chat <jid> [--chat <jid-lid>]

Saida e codigo:
  0  uma linha JSON por mensagem achada: {"id","chat_jid","sender","is_from_me","timestamp"}
  1  {"erro":"nao-encontrada"}  (id inexistente nos chats dados)
  2  {"erro":"id-invalido"}     (id fora de [A-Za-z0-9]{1,64}; o id e escolhido
                                 pelo cliente de quem envia e pode carregar texto)
  3  {"erro":"banco-ilegivel"}  (nao abriu ou nao leu o banco)

So biblioteca padrao. O banco abre somente leitura, como o watch_chat.py.
"""
import argparse
import json
import pathlib
import re
import sqlite3
import sys

_ID_RE = re.compile(r"[A-Za-z0-9]{1,64}")


def _db_uri(db_path):
    return pathlib.Path(db_path).resolve().as_uri() + "?mode=ro"


def _linha_json(dado):
    return json.dumps(dado, ensure_ascii=True)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", required=True, help="path of the bridge's messages.db")
    p.add_argument("--id", required=True, dest="msg_id", help="message id to check")
    p.add_argument("--chat", action="append", required=True,
                   help="chat JID the message must belong to (repeat for the @lid twin)")
    return p.parse_args(argv)


def main(argv=None, out=None):
    out = out or sys.stdout
    args = parse_args(argv)
    if not _ID_RE.fullmatch(args.msg_id):
        print(_linha_json({"erro": "id-invalido"}), file=out)
        return 2
    try:
        conn = sqlite3.connect(_db_uri(args.db), uri=True, timeout=5)
        try:
            marcadores = ",".join("?" * len(args.chat))
            linhas = conn.execute(
                "SELECT id, chat_jid, sender, is_from_me, timestamp FROM messages "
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
    for id_, chat_jid, sender, is_from_me, ts in linhas:
        print(_linha_json({
            "id": id_,
            "chat_jid": chat_jid,
            "sender": sender,
            "is_from_me": bool(is_from_me),
            "timestamp": None if ts is None else str(ts),
        }), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
