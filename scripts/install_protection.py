"""Installs the --auto prompt-injection protection at user level.

Copies hooks/gate_respondedor.py to <claude-dir>/hooks/whatsapp_gate_respondedor.py
and renders agents/whatsapp-respondedor.md into <claude-dir>/agents/, filling
{{SERVIDOR}} and {{HOOK_CMD}}. Asks nothing and touches no settings file.

Usage: python scripts/install_protection.py [--claude-dir DIR] [--python EXE]
                                            [--servidor NAME]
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
    p.add_argument("--servidor", default="whatsapp")
    return p.parse_args(argv)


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
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.servidor):
        print("erro: --servidor so aceita letras, digitos, '_' e '-'",
              file=sys.stderr)
        return 2

    comando = f'"{python}" "{hook_path}" --sempre-respondedor'
    texto = AGENT_SRC.read_text(encoding="utf-8")
    texto = texto.replace("{{SERVIDOR}}", args.servidor)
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
