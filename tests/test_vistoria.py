"""Os valores de teste são montados na hora, para o próprio repositório passar na vistoria."""

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from vistoria_publica.cli import main
from vistoria_publica.varredura import Config, vistoriar

TOKEN = "ghp_" + "a1B2c3D4" * 5
NOREPLY = "1+eu@users.noreply.github.com"


class Repo:
    """Repositório Git temporário."""

    def __init__(self, autor=NOREPLY):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.autor = autor
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Eu")
        self.git("config", "user.email", autor)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.dir), *args], check=True, capture_output=True, text=True)

    def arquivo(self, caminho, texto=""):
        destino = self.dir / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")

    def commit(self, mensagem="Muda algo"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensagem)

    def completo(self):
        """Um repositório sem nenhum achado."""
        self.arquivo("README.md", "# Projeto\n\n[Guia](docs/guia.md)\n")
        self.arquivo("docs/guia.md", "texto\n")
        self.arquivo("LICENSE", "MIT\n")
        self.arquivo(".gitignore", "*.log\n")
        self.arquivo("tests/test_a.py", "x = 1\n")
        self.arquivo(".github/workflows/t.yml", "name: t\n")
        self.commit("Primeira versão")
        return self

    def achados(self, cfg=None, historico=True):
        achados, _ = vistoriar(self.dir, cfg or Config(), historico)
        return achados

    def ids(self, **kw):
        return {a.regra.id for a in self.achados(**kw)}


class Base(unittest.TestCase):
    def novo(self, **kw):
        r = Repo(**kw).completo()
        self.addCleanup(r.tmp.cleanup)
        return r


class Segredos(Base):
    def test_repositorio_limpo_nao_tem_achados(self):
        self.assertEqual(self.novo().achados(), [])

    def test_segredo_no_arquivo_atual_e_mascarado(self):
        r = self.novo()
        r.arquivo("src/app.py", f'chave = "{TOKEN}"\n')
        r.commit("Adiciona app")
        achado = next(a for a in r.achados() if a.regra.id == "segredo-github")
        self.assertEqual(achado.origem, "atual")
        self.assertEqual(achado.onde, "src/app.py:1")
        self.assertNotIn(TOKEN, achado.trecho)

    def test_segredo_apagado_continua_no_historico(self):
        r = self.novo()
        r.arquivo("src/app.py", f'chave = "{TOKEN}"\n')
        r.commit("Adiciona app")
        r.arquivo("src/app.py", "chave = None\n")
        r.commit("Tira a chave")
        achado = next(a for a in r.achados() if a.regra.id == "segredo-github")
        self.assertEqual(achado.origem, "histórico")
        self.assertTrue(achado.commit)
        self.assertNotIn("segredo-github", r.ids(historico=False))

    def test_endereco_de_banco_com_senha(self):
        r = self.novo()
        r.arquivo("a.txt", "url = postgresql://admin:" + "s3nh4-longa" + "@db.exemplo.net/x\n")
        r.commit("Config")
        self.assertIn("segredo-banco", r.ids())

    def test_comentario_vistoria_ok_ignora_a_linha(self):
        r = self.novo()
        r.arquivo("a.txt", f"{TOKEN}  # vistoria:ok\n")
        r.commit("Exemplo")
        self.assertNotIn("segredo-github", r.ids())


class DadosPessoais(Base):
    def test_email_pessoal_e_permitidos(self):
        r = self.novo()
        r.arquivo("a.md", "fale com ana@empresa.com.br, git@github.com e eu@example.com\n")
        r.commit("Contato")
        achados = [a for a in r.achados() if a.regra.id == "email"]
        self.assertEqual([a.trecho for a in achados], ["ana@empresa.com.br"])
        cfg = Config(emails_permitidos=["ana@empresa.com.br"])
        self.assertNotIn("email", r.ids(cfg=cfg))

    def test_caminho_pessoal_mas_nao_o_generico(self):
        r = self.novo()
        r.arquivo("a.sh", "cd /Users/joao/projetos\ncd /Users/usuario/projetos\ncd /home/teste/x\n")
        r.commit("Script")
        achados = [a for a in r.achados() if a.regra.id == "caminho-pessoal"]
        self.assertEqual([a.trecho for a in achados], ["/Users/joao"])

    def test_telefone_brasileiro(self):
        r = self.novo()
        r.arquivo("a.md", "ligue (11) 91234-5678\n")
        r.commit("Telefone")
        self.assertIn("telefone", r.ids())

    def test_termo_proibido_da_configuracao(self):
        r = self.novo()
        r.arquivo("a.md", "jogou contra Fulano123\n")
        r.commit("Partida")
        self.assertNotIn("termo-proibido", r.ids())
        self.assertIn("termo-proibido", r.ids(cfg=Config(termos_proibidos=["fulano123"])))


class Arquivos(Base):
    def test_env_proibido_mas_exemplo_nao(self):
        r = self.novo()
        r.arquivo(".env", "A=1\n")
        r.arquivo(".env.example", "A=\n")
        r.commit("Env")
        achados = [a for a in r.achados() if a.regra.id == "arquivo-env"]
        self.assertEqual({a.onde for a in achados}, {".env"})

    def test_arquivo_apagado_aparece_no_historico(self):
        r = self.novo()
        r.arquivo("dados/real.sqlite", "x")
        r.commit("Dados")
        r.git("rm", "-q", "dados/real.sqlite")
        r.commit("Tira dados")
        achado = next(a for a in r.achados() if a.regra.id == "arquivo-banco")
        self.assertEqual(achado.origem, "histórico")

    def test_ignorar_por_padrao(self):
        r = self.novo()
        r.arquivo(".claude/agents/a.md", "agente\n")
        r.commit("Agente")
        self.assertIn("arquivo-agente", r.ids())
        self.assertNotIn("arquivo-agente", r.ids(cfg=Config(ignorar=[".claude/agents/*"])))


class Commits(Base):
    def test_atribuicao_e_emoji_na_mensagem(self):
        r = self.novo()
        r.arquivo("a.txt", "a\n")
        r.commit("Muda a \U0001F680\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        ids = r.ids()
        self.assertTrue({"commit-atribuicao", "commit-emoji"} <= ids)

    def test_autor_com_email_pessoal(self):
        r = Repo(autor="eu@gmail.com")
        self.addCleanup(r.tmp.cleanup)
        r.completo()
        self.assertIn("commit-autor", r.ids())
        self.assertNotIn("commit-autor", self.novo().ids())


class Qualidade(Base):
    def test_link_quebrado_e_o_que_falta(self):
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.arquivo("README.md", "[Some](docs/some.md) [Site](https://x.org) [Topo](#a)\n")
        r.commit("Início")
        ids = r.ids()
        self.assertTrue({"link-quebrado", "sem-licenca", "sem-gitignore", "sem-testes", "sem-ci"} <= ids)

    def test_sem_readme(self):
        r = Repo()
        self.addCleanup(r.tmp.cleanup)
        r.arquivo("a.txt", "a\n")
        r.commit("Início")
        self.assertIn("sem-readme", r.ids())


class Comando(Base):
    def rodar(self, *args):
        saida = io.StringIO()
        with redirect_stdout(saida):
            codigo = main(list(args))
        return codigo, saida.getvalue()

    def test_codigos_de_saida(self):
        r = self.novo()
        self.assertEqual(self.rodar(str(r.dir))[0], 0)
        r.arquivo("a.txt", TOKEN + "\n")
        r.commit("Segredo")
        codigo, texto = self.rodar(str(r.dir))
        self.assertEqual(codigo, 1)
        self.assertIn("ALTO", texto)
        self.assertNotIn(TOKEN, texto)
        self.assertEqual(self.rodar(str(r.dir), "--falhar-em", "nunca")[0], 0)
        self.assertEqual(self.rodar(str(self.novo().dir), "--falhar-em", "medio")[0], 0)
        self.assertEqual(self.rodar("/nao/existe")[0], 2)

    def test_formato_json_e_configuracao_do_repositorio(self):
        r = self.novo()
        r.arquivo("a.md", "Fulano123 jogou\n")
        r.arquivo(".vistoria.toml", 'termos_proibidos = ["Fulano123"]\n')
        r.commit("Config")
        codigo, texto = self.rodar(str(r.dir), "--formato", "json")
        dados = json.loads(texto)
        self.assertEqual(codigo, 1)
        self.assertEqual(dados["commits"], 2)
        self.assertEqual(dados["achados"][0]["regra"], "termo-proibido")

    def test_hook_bloqueia_o_push_com_achado_alto(self):
        r = self.novo()
        destino = Repo()
        self.addCleanup(destino.tmp.cleanup)
        destino.git("init", "-q", "--bare", "-b", "main", str(destino.dir / "remoto.git"))
        self.assertEqual(self.rodar("hook", str(r.dir))[0], 0)
        self.assertTrue(os.access(r.dir / ".git/hooks/pre-push", os.X_OK))
        r.git("remote", "add", "origem", str(destino.dir / "remoto.git"))
        r.git("push", "-q", "origem", "main")  # limpo: passa
        r.arquivo("a.txt", TOKEN + "\n")
        r.commit("Segredo")
        bloqueado = subprocess.run(["git", "-C", str(r.dir), "push", "origem", "main"], capture_output=True, text=True)
        self.assertNotEqual(bloqueado.returncode, 0)
        self.assertIn("bloqueado", bloqueado.stderr)


if __name__ == "__main__":
    unittest.main()
