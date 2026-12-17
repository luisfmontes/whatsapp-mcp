"""Tests for scripts/install_protection.py, driving the real script as a
subprocess against a temporary --claude-dir.

Run: python -m unittest scripts.test_install_protection -v
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "install_protection.py"
REPO = SCRIPT.parent.parent
PY_ESPACO = "C:/Program Files/Python/python.exe"


def frontmatter(texto):
    return texto.split("---\n")[1]


def linha(texto, prefixo):
    return [l for l in frontmatter(texto).splitlines()
            if l.strip().startswith(prefixo)][0]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name) / "claude home"
        self.dir.mkdir()
        self.hook = self.dir / "hooks" / "whatsapp_gate_respondedor.py"
        self.agent = self.dir / "agents" / "whatsapp-respondedor.md"

    def run_install(self, *extra, python=PY_ESPACO):
        args = [sys.executable, str(SCRIPT), "--claude-dir", str(self.dir)]
        if python is not None:
            args += ["--python", python]
        return subprocess.run(args + list(extra), capture_output=True,
                              text=True, encoding="utf-8")

    def inventario(self):
        return sorted(p.relative_to(self.dir).as_posix()
                      for p in self.dir.rglob("*"))

    def texto(self):
        return self.agent.read_text(encoding="utf-8")


class TestInstalacao(Base):
    def test_duas_execucoes_hook_identico_e_agente_sem_marcador(self):
        for _ in range(2):
            r = self.run_install()
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.hook.read_bytes(),
                         (REPO / "hooks" / "gate_respondedor.py").read_bytes())
        self.assertNotIn("{{", self.texto())
        self.assertIn("mcp__whatsapp__send_message", self.texto())
        self.assertFalse(self.agent.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_saida_imprime_os_dois_caminhos(self):
        r = self.run_install()
        linhas = r.stdout.strip().splitlines()
        self.assertEqual(len(linhas), 2)
        self.assertEqual(Path(linhas[0]), self.hook)
        self.assertEqual(Path(linhas[1]), self.agent)

    def test_agente_sai_com_comando_do_hook_preenchido(self):
        self.run_install()
        esperado = (f"command: '\"{PY_ESPACO}\" "
                    f"\"{self.hook.resolve().as_posix()}\" "
                    f"--sempre-respondedor'")
        self.assertEqual(linha(self.texto(), "command:"), "          " + esperado)

    def test_frontmatter_continua_yaml_valido(self):
        self.run_install()
        try:
            import yaml
        except ImportError:
            yaml = None
        if yaml is not None:
            fm = yaml.safe_load(frontmatter(self.texto()))
            cmd = fm["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
            self.assertTrue(cmd.startswith(f'"{PY_ESPACO}" "'))
            self.assertTrue(cmd.endswith('" --sempre-respondedor'))
            self.assertIn("mcp__whatsapp__send_message", fm["tools"])

    def test_servidor_personalizado(self):
        self.run_install("--servidor", "whatsapp-personal")
        tools = linha(self.texto(), "tools:")
        self.assertIn("mcp__whatsapp-personal__send_message", tools)
        self.assertNotIn("mcp__whatsapp__send_message", tools)
        self.assertNotIn("{{", self.texto())

    def test_dois_servidores_listam_as_ferramentas_de_cada_um(self):
        r = self.run_install("--servidor", "whatsapp", "--servidor", "whatsapp-trabalho")
        self.assertEqual(r.returncode, 0, r.stderr)
        tools = linha(self.texto(), "tools:")
        self.assertIn("mcp__whatsapp__send_message", tools)
        self.assertIn("mcp__whatsapp-trabalho__send_message", tools)
        self.assertIn("mcp__whatsapp-trabalho__get_message_context", tools)
        self.assertIn("mcp__plugin_whatsapp_whatsapp__send_message", tools)
        self.assertNotIn("{{", self.texto())
        itens = [i.strip() for i in tools.split("tools:", 1)[1].split(",")]
        self.assertEqual(len(itens), len(set(itens)))

    def test_servidor_repetido_nao_duplica_ferramenta(self):
        self.run_install("--servidor", "whatsapp", "--servidor", "whatsapp")
        tools = linha(self.texto(), "tools:")
        self.assertEqual(tools.count("mcp__whatsapp__send_message"), 1)

    def test_servidor_com_sublinhado_ou_sem_prefixo_sai_2(self):
        # O hook so casa mcp__whatsapp[^_]*__: estes nomes dariam um
        # respondedor recusado em toda chamada.
        for nome in ("whatsapp_work", "wa-pessoal"):
            r = self.run_install("--servidor", nome)
            self.assertEqual(r.returncode, 2, nome)
            self.assertIn("whatsapp", r.stderr)

    def test_servidor_invalido_entre_dois_sai_2_sem_gravar(self):
        r = self.run_install("--servidor", "whatsapp", "--servidor", "ruim nome")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.inventario(), [])

    def test_python_padrao_e_o_interpretador_atual(self):
        r = self.run_install(python=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(sys.executable.replace("\\", "/"), self.texto())


class TestContextoEnxuto(Base):
    """O agente instalado nao carrega o que nao usa (#66)."""

    def test_agente_nao_recebe_o_claude_md(self):
        self.run_install()
        self.assertEqual(linha(self.texto(), "omitClaudeMd:"), "omitClaudeMd: true")

    def test_message_standards_vem_pre_carregada_e_sozinha(self):
        self.run_install()
        linhas = frontmatter(self.texto()).splitlines()
        i = linhas.index("skills:")
        itens = []
        for l in linhas[i + 1:]:
            if not l.startswith("  - "):
                break
            itens.append(l[4:].strip())
        self.assertEqual(itens, ["message-standards"])

    def test_sem_a_ferramenta_skill(self):
        # Com ela, o harness anexa a lista de todas as skills a cada despacho.
        self.run_install("--servidor", "whatsapp", "--servidor", "whatsapp-trabalho")
        tools = linha(self.texto(), "tools:").split("tools:", 1)[1]
        itens = [i.strip() for i in tools.split(",")]
        self.assertIn("Read", itens)
        self.assertNotIn("Skill", itens)

    def test_vigiar_manda_passar_o_model_na_chamada(self):
        texto = (REPO / "commands" / "vigiar.md").read_text(encoding="utf-8")
        despacho = [l for l in texto.splitlines()
                    if l.startswith("**Dispatching the responder.**")]
        self.assertEqual(len(despacho), 1)
        self.assertIn('`model: "sonnet"`', despacho[0])


class TestBak(Base):
    def test_segunda_execucao_identica_nao_cria_bak(self):
        self.run_install()
        self.run_install()
        self.assertFalse(self.agent.with_name(self.agent.name + ".bak").exists())

    def test_outro_python_cria_bak_com_o_conteudo_antigo(self):
        self.run_install()
        antigo = self.agent.read_bytes()
        self.run_install(python="C:/outro/python.exe")
        bak = self.agent.with_name(self.agent.name + ".bak")
        self.assertEqual(bak.read_bytes(), antigo)
        self.assertIn("C:/outro/python.exe", self.texto())


class TestRecusas(Base):
    def test_aspa_simples_no_python_sai_2_sem_gravar(self):
        r = self.run_install(python="C:/o'brien/python.exe")
        self.assertEqual(r.returncode, 2)
        self.assertIn("aspa simples", r.stderr)
        self.assertEqual(self.inventario(), [])

    def test_aspa_simples_no_claude_dir_sai_2(self):
        self.dir = Path(self._tmp.name) / "o'brien"
        self.dir.mkdir()
        r = self.run_install()
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.inventario(), [])


class TestInventario(Base):
    def test_so_hooks_e_agents_sao_criados(self):
        antes = self.inventario()
        self.run_install()
        self.run_install(python="C:/outro/python.exe")
        novos = set(self.inventario()) - set(antes)
        self.assertEqual(novos, {
            "hooks", "hooks/whatsapp_gate_respondedor.py",
            "agents", "agents/whatsapp-respondedor.md",
            "agents/whatsapp-respondedor.md.bak"})
        self.assertFalse(any("settings" in n for n in self.inventario()))


if __name__ == "__main__":
    unittest.main()
