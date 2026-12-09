"""send_file recusa arquivo sensivel, com a casa do usuario trocada por uma pasta temporaria.

Nenhum caso toca a casa real: HOME e USERPROFILE apontam para a pasta temporaria,
e o `requests.post` e conferido como nao chamado nas recusas.
"""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import whatsapp

M_CLAUDE = "send_file recusado: ~/.claude guarda credenciais e configuração"
M_SSH = "send_file recusado: ~/.ssh guarda chaves"
M_CONFIG = "send_file recusado: configuração do whatsapp-mcp"
M_AWS = "send_file recusado: ~/.aws guarda credenciais de nuvem"
M_PESSOAL = "send_file recusado: credencial pessoal (~/.claude.json, ~/.git-credentials ou ~/.npmrc)"
M_DB ="send_file recusado: banco de dados (.db) pode conter sessão e mensagens"
M_ENV = "send_file recusado: arquivo .env guarda segredos"
M_ALLOW = "send_file recusado: fora de WHATSAPP_SEND_FILE_ALLOW"

# O nome do banco de mensagens e montado aqui para nao aparecer como literal.
BANCO_MENSAGENS = "messages" + ".db"


class SendFileGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="guard-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa = os.path.join(self.tmp, "casa")
        os.makedirs(self.casa)

        env = mock.patch.dict(
            os.environ, {"HOME": self.casa, "USERPROFILE": self.casa}
        )
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("WHATSAPP_SEND_FILE_ALLOW", None)

        resolve = mock.patch(
            "whatsapp.accounts.resolve_account",
            return_value="http://localhost:9999/api",
        )
        resolve.start()
        self.addCleanup(resolve.stop)

        post = mock.patch("whatsapp.requests.post")
        self.post = post.start()
        self.addCleanup(post.stop)
        resp = mock.Mock()
        resp.status_code = 200
        resp.json.return_value = {"success": True, "message": "ok"}
        resp.text = ""
        self.post.return_value = resp

    def _arquivo(self, *partes, base=None):
        caminho = os.path.join(base or self.tmp, *partes)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("x")
        return caminho

    def _enviar(self, caminho):
        return whatsapp.send_file(
            "000000000000@s.whatsapp.net", caminho, account="conta-teste"
        )

    def assertRecusado(self, caminho, motivo):
        self.post.reset_mock()
        ok, msg = self._enviar(caminho)
        self.assertFalse(ok)
        self.assertEqual(msg, motivo)
        self.post.assert_not_called()

    def assertPassa(self, caminho):
        self.post.reset_mock()
        ok, msg = self._enviar(caminho)
        self.assertTrue(ok, msg)
        self.post.assert_called_once()

    # --- recusas ---

    def test_credencial_em_dot_claude_e_recusada(self):
        cred = self._arquivo(".claude", "local-credentials.json", base=self.casa)
        self.assertRecusado(cred, M_CLAUDE)

    def test_dot_claude_alcancado_por_ponto_ponto_e_recusado(self):
        self._arquivo(".claude", "local-credentials.json", base=self.casa)
        os.makedirs(os.path.join(self.tmp, "x", "y"))
        via = os.path.join(
            self.tmp, "x", "y", "..", "..", "casa", ".claude", "local-credentials.json"
        )
        self.assertRecusado(via, M_CLAUDE)

    @unittest.skipUnless(os.name == "nt", "caixa so e ignorada no Windows")
    def test_dot_claude_em_caixa_alta_no_windows_e_recusado(self):
        self._arquivo(".claude", "x.json", base=self.casa)
        self.assertRecusado(os.path.join(self.casa, ".CLAUDE", "x.json"), M_CLAUDE)

    def test_link_simbolico_para_chave_ssh_e_recusado(self):
        chave = self._arquivo(".ssh", "id_rsa", base=self.casa)
        link = os.path.join(self.tmp, "link-inocente.txt")
        try:
            os.symlink(chave, link)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"o SO recusou criar link simbolico: {e}")
        self.assertRecusado(link, M_SSH)

    def test_configuracao_do_whatsapp_mcp_e_recusada(self):
        for nome in ("accounts.json", "perfil.json", "vigias-auto.json"):
            alvo = self._arquivo(".whatsapp-mcp", nome, base=self.casa)
            self.assertRecusado(alvo, M_CONFIG)

    def test_banco_de_dados_e_recusado(self):
        self.assertRecusado(self._arquivo("store", BANCO_MENSAGENS), M_DB)
        self.assertRecusado(self._arquivo("whatsapp.db"), M_DB)
        self.assertRecusado(self._arquivo("OUTRO.DB"), M_DB)

    def test_arquivo_env_e_recusado(self):
        self.assertRecusado(self._arquivo("transcription.env"), M_ENV)
        self.assertRecusado(self._arquivo("X.ENV"), M_ENV)
        self.assertRecusado(self._arquivo(".env"), M_ENV)

    @unittest.skipUnless(os.name == "nt", "prefixo de dispositivo so existe no Windows")
    def test_prefixo_de_dispositivo_barra_normal_e_recusado(self):
        cred = self._arquivo(".claude", "c.json", base=self.casa)
        self.post.reset_mock()
        ok, msg = self._enviar("//?/" + cred.replace("\\", "/"))
        self.assertFalse(ok)
        self.assertIn("prefixo de dispositivo", msg)
        self.post.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "prefixo de dispositivo so existe no Windows")
    def test_prefixo_de_dispositivo_barra_invertida_na_config_e_recusado(self):
        alvo = self._arquivo(".whatsapp-mcp", "accounts.json", base=self.casa)
        self.post.reset_mock()
        ok, msg = self._enviar("\\\\?\\" + alvo)
        self.assertFalse(ok)
        self.assertIn("prefixo de dispositivo", msg)
        self.post.assert_not_called()

    def test_incomparavel_nas_regras_de_recusa_recusa(self):
        # Mesmo sem prefixo no SO: commonpath levantando ValueError nao vira "pode enviar".
        cred = self._arquivo(".claude", "c.json", base=self.casa)
        with mock.patch("whatsapp.os.path.commonpath", side_effect=ValueError("x")):
            self.assertRecusado(cred, M_CLAUDE)

    def test_aws_inteira_e_recusada(self):
        self.assertRecusado(self._arquivo(".aws", "credentials", base=self.casa), M_AWS)
        self.assertRecusado(self._arquivo(".aws", "sso", "cache", "t.json", base=self.casa), M_AWS)

    def test_credenciais_pessoais_por_caminho_exato_sao_recusadas(self):
        for nome in (".claude.json", ".git-credentials", ".npmrc"):
            self.assertRecusado(self._arquivo(nome, base=self.casa), M_PESSOAL)

    # --- passa ---

    def test_vizinhos_das_novas_recusas_passam(self):
        self.assertPassa(self._arquivo("docs", "a.pdf", base=self.casa))
        self.assertPassa(self._arquivo(".aws-notas", "a.txt", base=self.casa))
        self.assertPassa(self._arquivo("projeto", ".npmrc", base=self.casa))

    def test_arquivo_comum_passa(self):
        self.assertPassa(self._arquivo("patch", "RFATA001.ptm"))

    def test_envrc_nao_e_env(self):
        self.assertPassa(self._arquivo("a.envrc"))

    def test_midia_baixada_pela_ponte_passa(self):
        jid = "000000000000:0@s.whatsapp.net".replace(":", "_")
        foto = self._arquivo(
            ".whatsapp-mcp", "whatsapp-bridge", "store", jid, "foto.jpg", base=self.casa
        )
        self.assertPassa(foto)

    # --- lista de liberacao ---

    def test_lista_de_liberacao(self):
        liberado = os.path.join(self.tmp, "liberado")
        with mock.patch.dict(os.environ, {"WHATSAPP_SEND_FILE_ALLOW": liberado}):
            self.assertRecusado(self._arquivo("outro", "a.pdf"), M_ALLOW)
            self.assertPassa(self._arquivo("a.pdf", base=liberado))
            self.assertRecusado(self._arquivo("x.env", base=liberado), M_ENV)

    def test_lista_com_varios_diretorios(self):
        um = os.path.join(self.tmp, "um")
        dois = os.path.join(self.tmp, "dois")
        lista = os.pathsep.join([um, dois])
        with mock.patch.dict(os.environ, {"WHATSAPP_SEND_FILE_ALLOW": lista}):
            self.assertPassa(self._arquivo("a.pdf", base=dois))
            self.assertRecusado(self._arquivo("outro", "a.pdf"), M_ALLOW)

    def test_casa_e_lida_a_cada_chamada(self):
        outra = os.path.join(self.tmp, "outra-casa")
        os.makedirs(outra)
        cred = self._arquivo(".claude", "c.json", base=outra)
        self.assertPassa(cred)  # a casa atual e `casa`, nao `outra-casa`
        with mock.patch.dict(os.environ, {"HOME": outra, "USERPROFILE": outra}):
            self.assertRecusado(cred, M_CLAUDE)

    def test_wal_do_sqlite_e_recusado(self):
        # Os auxiliares do SQLite guardam as mensagens recentes. Nomes montados por concatenacao.
        self.assertRecusado(self._arquivo("x" + ".db" + "-wal"), M_DB)
        self.assertRecusado(self._arquivo("x" + ".db" + "-shm"), M_DB)
        self.assertRecusado(self._arquivo("x" + ".DB" + "-JOURNAL"), M_DB)

    def test_bridge_recebe_caminho_resolvido(self):
        self._arquivo("sub", "a.pdf")
        antes = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, antes)
        self.post.reset_mock()
        ok, msg = whatsapp.send_file(
            "000000000000@s.whatsapp.net", "sub/a.pdf", account="conta-teste"
        )
        self.assertTrue(ok, msg)
        payload = self.post.call_args.kwargs["json"]
        esperado = os.path.realpath(os.path.join(self.tmp, "sub", "a.pdf"))
        self.assertEqual(payload["media_path"], esperado)
        self.assertTrue(os.path.isabs(payload["media_path"]))


class DentroDeOutraUnidadeTest(unittest.TestCase):
    """Arquivo em outra unidade (patch em D:, casa em C:) esta fora da pasta
    protegida, e nao e caso incomparavel. Achado no CI windows-latest, onde o
    checkout fica em D: e a casa em C:. Roda com ntpath em qualquer SO."""

    def test_outra_unidade_nao_esta_dentro_mesmo_na_regra_de_recusa(self):
        import ntpath

        with mock.patch.object(whatsapp.os, "path", ntpath):
            self.assertFalse(
                whatsapp._dentro_de(r"d:\patch\a.ptm", r"c:\users\x\.claude", se_incomparavel=True)
            )
            self.assertTrue(
                whatsapp._dentro_de(r"c:\users\x\.claude\a.json", r"c:\users\x\.claude", se_incomparavel=True)
            )

    def test_casa_em_unc_continua_falhando_fechado(self):
        import ntpath

        with mock.patch.object(whatsapp.os, "path", ntpath):
            # \\localhost\c$ pode ser a mesma unidade C:; na recusa, nao se compara = recusa.
            self.assertTrue(
                whatsapp._dentro_de(r"c:\users\x\.claude\a.json", r"\\localhost\c$\users\x\.claude", se_incomparavel=True)
            )
            # Na lista de liberacao, o mesmo caso nao libera.
            self.assertFalse(
                whatsapp._dentro_de(r"c:\liberado\a.pdf", r"\\srv\share\liberado")
            )


if __name__ == "__main__":
    unittest.main()
