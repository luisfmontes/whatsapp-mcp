import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate_respondedor.py")
NUM = "55" + "0" * 11
OUTRO = "55" + "0" * 10 + "1"
JID = NUM + "@s.whatsapp.net"
LID = "1" + "0" * 14 + "@lid"
JID_OUTRO = OUTRO + "@s.whatsapp.net"
GRUPO = "1" + "0" * 17 + "@g.us"
WA = "mcp__whatsapp__"
RESP = "whatsapp-respondedor"
BANCO = "messages" + ".db"


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.home = os.path.join(t, "home")
        os.makedirs(self.home)
        self.store = os.path.join(t, "store")
        self.media = os.path.join(self.store, JID.replace(":", "_"))
        os.makedirs(self.media)
        self.foto = os.path.join(self.media, "foto.jpg")
        open(self.foto, "wb").close()
        self.db = os.path.join(self.store, BANCO)
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT)")
        con.execute("INSERT INTO messages VALUES ('m-armado', ?)", (JID,))
        con.execute("INSERT INTO messages VALUES ('m-outro', ?)", (JID_OUTRO,))
        con.commit()
        con.close()
        self.k1 = os.path.join(t, "vigias-auto.json")
        self.escreve_k1(self.entrada())

    def entrada(self, conta="pessoal", ate=None):
        ate = ate or (datetime.now(timezone.utc) + timedelta(minutes=35)).isoformat()
        return {"id": "x:" + JID, "conta": conta, "jids": [JID, LID], "db": self.db,
                "media_dirs": [self.media], "ate": ate}

    def escreve_k1(self, *entradas):
        with open(self.k1, "w", encoding="utf-8") as f:
            json.dump({"vigias": list(entradas)}, f)

    def roda(self, tool, args=None, agent_type=RESP, extra_env=None, argv=(), stdin=None):
        payload = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": tool,
                   "tool_input": args or {}, "agent_id": "a"}
        if agent_type is not None:
            payload["agent_type"] = agent_type
        env = dict(os.environ, HOME=self.home, USERPROFILE=self.home,
                   WHATSAPP_VIGIAS_AUTO=self.k1)
        env.pop("WHATSAPP_SEND_FILE_ALLOW", None)
        env.update(extra_env or {})
        return subprocess.run([sys.executable, SCRIPT, *argv], env=env, text=True,
                              encoding="utf-8", errors="replace",
                              input=stdin if stdin is not None else json.dumps(payload),
                              capture_output=True, timeout=30)

    def barra(self, r, motivo=None):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("gate_respondedor:", r.stderr)
        if motivo:
            self.assertIn(motivo, r.stderr)

    def livre(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)

    # contornos (exit 2)
    def test_respondedor_enviando_a_terceiro_e_barrado(self):
        self.barra(self.roda(WA + "send_message", {"recipient": JID_OUTRO, "message": "x",
                                                   "account": "pessoal"}),
                   "destinatário fora da vigia")

    def test_numero_de_terceiro_com_pontuacao_e_barrado(self):
        r = self.roda(WA + "send_message", {"recipient": "+" + OUTRO[:2] + " " + OUTRO[2:7]
                                            + "-" + OUTRO[7:], "message": "x", "account": "pessoal"})
        self.barra(r, "destinatário fora da vigia")

    def test_grupo_e_barrado(self):
        self.barra(self.roda(WA + "send_message", {"recipient": GRUPO, "message": "x",
                                                   "account": "pessoal"}))

    def test_conta_de_outra_vigia_e_barrada(self):
        self.barra(self.roda(WA + "send_message", {"recipient": JID, "message": "x",
                                                   "account": "trabalho"}), "conta fora da vigia")

    def test_send_file_de_pasta_pessoal_e_barrado(self):
        x = os.path.join(self.home, ".claude", "x.json")
        self.barra(self.roda(WA + "send_file", {"recipient": JID, "media_path": x,
                                                "account": "pessoal"}))

    def test_get_message_context_de_outro_chat_e_barrado(self):
        self.barra(self.roda(WA + "get_message_context", {"message_id": "m-outro",
                                                          "account": "pessoal"}),
                   "mensagem fora da vigia")

    def test_get_message_context_de_id_inexistente_e_barrado(self):
        self.barra(self.roda(WA + "get_message_context", {"message_id": "nao-existe",
                                                          "account": "pessoal"}),
                   "mensagem fora da vigia")

    def test_id_repetido_em_outro_chat_e_barrado(self):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO messages VALUES ('m-armado', ?)", (JID_OUTRO,))
        con.commit()
        con.close()
        self.barra(self.roda(WA + "get_message_context", {"message_id": "m-armado",
                                                          "account": "pessoal"}),
                   "mensagem fora da vigia")

    def test_list_messages_sem_chat_jid_e_barrado(self):
        self.barra(self.roda(WA + "list_messages", {"account": "pessoal"}))

    def test_read_fora_da_midia_e_barrado(self):
        r = self.roda("Read", {"file_path": os.path.join(self.media, "..", "whatsapp.db")})
        self.barra(r)

    def test_bash_e_barrado(self):
        self.barra(self.roda("Bash", {"command": "echo oi"}), "ferramenta não permitida")

    def test_k1_ausente_barra_tudo(self):
        os.remove(self.k1)
        self.barra(self.roda("Skill", {}), "nenhuma vigia --auto armada")

    def test_ate_vencido_barra_tudo(self):
        self.escreve_k1(self.entrada(ate=(datetime.now(timezone.utc)
                                          - timedelta(minutes=1)).isoformat()))
        self.barra(self.roda("Skill", {}), "nenhuma vigia --auto armada")

    def test_payload_nao_json_com_sempre_e_barrado(self):
        self.barra(self.roda("x", argv=["--sempre-respondedor"], stdin="isto nao e json"))

    # vizinhos legitimos (exit 0)
    def test_envio_ao_jid_armado(self):
        self.livre(self.roda(WA + "send_message", {"recipient": JID, "message": "x",
                                                   "account": "pessoal"}))

    def test_envio_a_forma_lid_armada(self):
        self.livre(self.roda(WA + "send_message", {"recipient": LID, "message": "x",
                                                   "account": "pessoal"}))

    def test_envio_ao_numero_armado_com_pontuacao(self):
        n = "+" + NUM[:2] + " (" + NUM[2:4] + ") " + NUM[4:9] + "-" + NUM[9:]
        self.livre(self.roda(WA + "send_message", {"recipient": n, "message": "x",
                                                   "account": "pessoal"}))

    def test_send_file_da_pasta_de_midia(self):
        self.livre(self.roda(WA + "send_file", {"recipient": JID, "media_path": self.foto,
                                                "account": "pessoal"}))

    def test_send_file_de_pasta_liberada_pela_variavel_e_barrado_ao_respondedor(self):
        liberada = os.path.join(self.tmp.name, "liberada")
        os.makedirs(liberada)
        arq = os.path.join(liberada, "doc.pdf")
        open(arq, "wb").close()
        r = self.roda(WA + "send_file", {"recipient": JID, "media_path": arq, "account": "pessoal"},
                      extra_env={"WHATSAPP_SEND_FILE_ALLOW": liberada})
        self.barra(r, "send_file fora das pastas permitidas")
        # a mesma variavel nao atrapalha o envio da pasta de midia
        self.livre(self.roda(WA + "send_file", {"recipient": JID, "media_path": self.foto,
                                                "account": "pessoal"},
                             extra_env={"WHATSAPP_SEND_FILE_ALLOW": liberada}))

    def test_conta_nula_casa_sem_account(self):
        self.escreve_k1(self.entrada(conta=None))
        self.livre(self.roda(WA + "send_message", {"recipient": JID, "message": "x"}))

    def test_read_de_foto_em_media_dirs(self):
        self.livre(self.roda("Read", {"file_path": self.foto}))

    def test_get_message_context_do_chat_armado(self):
        self.livre(self.roda(WA + "get_message_context", {"message_id": "m-armado",
                                                          "account": "pessoal"}))

    def test_get_message_context_com_caminho_do_banco_com_caractere_de_uri(self):
        # "#" e "%20" no nome do diretorio quebravam a URI montada na mao.
        for nome in ("pasta#com-cerquilha", "pasta%20com-percent"):
            with self.subTest(nome=nome):
                pasta = os.path.join(self.tmp.name, nome)
                os.makedirs(pasta)
                db = os.path.join(pasta, BANCO)
                con = sqlite3.connect(db)
                con.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT)")
                con.execute("INSERT INTO messages VALUES ('m-armado', ?)", (JID,))
                con.commit()
                con.close()
                entrada = self.entrada()
                entrada["db"] = db
                self.escreve_k1(entrada)
                self.livre(self.roda(WA + "get_message_context", {"message_id": "m-armado",
                                                                  "account": "pessoal"}))

    def test_list_messages_do_chat_armado(self):
        self.livre(self.roda(WA + "list_messages", {"chat_jid": JID, "account": "pessoal"}))

    def test_skill_message_standards_passa(self):
        self.livre(self.roda("Skill", {"skill": "message-standards"}))

    def test_skill_de_outro_nome_e_barrada(self):
        self.barra(self.roda("Skill", {"skill": "x"}), "skill não permitida ao respondedor")
        self.barra(self.roda("Skill", {}), "skill não permitida ao respondedor")
        self.barra(self.roda("Skill", {"skill": "message-standards-evil"}),
                   "skill não permitida ao respondedor")

    def test_sem_agent_type_passa(self):
        self.livre(self.roda("Bash", {"command": "echo oi"}, agent_type=None))

    def test_outro_agente_passa(self):
        self.livre(self.roda("Bash", {"command": "echo oi"}, agent_type="outro-agente"))

    def test_nao_json_sem_sempre_passa(self):
        self.livre(self.roda("x", stdin="isto nao e json"))


class HooksJsonDoPluginTest(unittest.TestCase):
    """O hooks.json e o que arma o gate no plugin: se o matcher deixa uma
    ferramenta de fora, o respondedor a usa sem hook."""

    @classmethod
    def setUpClass(cls):
        caminho = os.path.join(os.path.dirname(SCRIPT), "hooks.json")
        with open(caminho, encoding="utf-8") as f:
            entrada = json.load(f)["hooks"]["PreToolUse"][0]
        cls.matcher = re.compile(entrada["matcher"])
        cls.comando = entrada["hooks"][0]["command"]

    def test_matcher_ancorado_casa_as_ferramentas_do_respondedor(self):
        for nome in ("Skill", "Read", "Bash", "mcp__whatsapp__send_message",
                     "mcp__plugin_whatsapp_whatsapp__list_chats"):
            with self.subTest(nome=nome):
                self.assertIsNotNone(self.matcher.fullmatch(nome), nome)

    def test_matcher_nao_casa_nome_inventado(self):
        self.assertIsNone(self.matcher.fullmatch("SkillExtra"))

    def test_comando_roda_o_gate(self):
        self.assertIn("gate_respondedor.py", self.comando)


if __name__ == "__main__":
    unittest.main()
