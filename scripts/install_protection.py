"""Installs the --auto prompt-injection protection at user level.

Copies hooks/gate_respondedor.py to <claude-dir>/hooks/whatsapp_gate_respondedor.py
and renders agents/whatsapp-respondedor.md into <claude-dir>/agents/, filling
{{SERVIDOR}} and {{HOOK_CMD}}. Asks nothing and touches no settings file.

--servidor repeats: one per MCP server registered for WhatsApp (e.g. "whatsapp"
and "whatsapp-trabalho"); the agent's tools line lists the tools of each.

Usage: python scripts/install_protection.py [--claude-dir DIR] [--python EXE]
                                            [--servidor NAME [--servidor NAME ...]]
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK_SRC = REPO / "hooks" / "gate_respondedor.py"
AGENT_SRC = REPO / "agents" / "whatsapp-respondedor.md"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--claude-dir", default=str(Path.home() / ".claude"))
    p.add_argument("--python", default=sys.executable)
    p.add_argument("--servidor", action="append", default=None,
                   help="MCP server name; repeat for each registered server (default: whatsapp)")
    args = p.parse_args(argv)
    if not args.servidor:
        args.servidor = ["whatsapp"]
    return args


def _expandir_servidores(texto, servidores):
    """Na linha `tools:` cada ferramenta que traz {{SERVIDOR}} vira uma por servidor."""
    saida = []
    for linha in texto.split(chr(10)):
        if linha.startswith("tools:") and "{{SERVIDOR}}" in linha:
            itens = [i.strip() for i in linha[len("tools:"):].split(",")]
            novos = []
            for item in itens:
                if "{{SERVIDOR}}" in item:
                    novos += [item.replace("{{SERVIDOR}}", s) for s in servidores]
                else:
                    novos.append(item)
            linha = "tools: " + ", ".join(novos)
        saida.append(linha)
    return chr(10).join(saida)


def main(argv=None):
    args = parse_args(argv)
    claude_dir = Path(args.claude_dir).resolve()
    python = args.python.replace("\\", "/")
    hook_dst = claude_dir / "hooks" / "whatsapp_gate_respondedor.py"
    hook_path = hook_dst.as_posix()

    # The command sits inside single quotes in the agent's YAML frontmatter.
    if "'" in python or "'" in hook_path:
        print("erro: caminho com aspa simples nao e suportado "
              "(--python ou --claude-dir)", file=sys.stderr)
        return 2
    for servidor in args.servidor:
        # O hook reconhece as ferramentas por `mcp__whatsapp[^_]*__`: nome fora
        # desse formato daria um respondedor que o hook recusa em toda chamada.
        if not re.fullmatch(r"whatsapp[A-Za-z0-9-]*", servidor):
            print("erro: --servidor tem de comecar com 'whatsapp' e so ter letras, digitos e '-' (sem '_')",
                  file=sys.stderr)
            return 2
    servidores = list(dict.fromkeys(args.servidor))

    comando = f'"{python}" "{hook_path}" --sempre-respondedor'
    texto = AGENT_SRC.read_text(encoding="utf-8")
    texto = _expandir_servidores(texto, servidores)
    texto = texto.replace("{{SERVIDOR}}", servidores[0])
    texto = texto.replace("{{HOOK_CMD}}", comando)
    novo = texto.encode("utf-8")

    hook_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HOOK_SRC, hook_dst)

    agent_dst = claude_dir / "agents" / "whatsapp-respondedor.md"
    agent_dst.parent.mkdir(parents=True, exist_ok=True)
    if agent_dst.exists() and agent_dst.read_bytes() != novo:
        shutil.copyfile(agent_dst, agent_dst.with_name(agent_dst.name + ".bak"))
    agent_dst.write_bytes(novo)

    print(hook_dst)
    print(agent_dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
