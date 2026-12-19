"""Varre a árvore atual, o histórico inteiro e a qualidade básica do repositório."""

import os
import re
import subprocess
import tomllib
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from . import regras
from .regras import ALTO, BAIXO, MEDIO, Regra


@dataclass
class Config:
    termos_proibidos: list[str] = field(default_factory=list)
    emails_permitidos: list[str] = field(default_factory=list)
    caminhos_permitidos: list[str] = field(default_factory=list)
    ignorar: list[str] = field(default_factory=list)

    @classmethod
    def ler(cls, arquivo: Path | None) -> "Config":
        if not arquivo or not arquivo.exists():
            return cls()
        dados = tomllib.loads(arquivo.read_text(encoding="utf-8"))
        return cls(**{k: list(dados.get(k, [])) for k in cls.__dataclass_fields__})


@dataclass
class Achado:
    regra: Regra
    onde: str          # arquivo:linha, ou o nome do arquivo
    trecho: str
    origem: str        # "atual" ou "histórico"
    commit: str = ""
    vezes: int = 1

    def como_dict(self) -> dict:
        return {"regra": self.regra.id, "gravidade": self.regra.gravidade, "titulo": self.regra.titulo,
                "onde": self.onde, "trecho": self.trecho, "origem": self.origem, "commit": self.commit,
                "vezes": self.vezes, "dica": self.regra.dica}


class Acumulador:
    """Junta achados repetidos (mesma regra, arquivo e trecho) em um só."""

    def __init__(self):
        self.itens: dict[tuple, Achado] = {}

    def somar(self, regra, arquivo, onde, trecho, origem, commit=""):
        chave = (regra.id, arquivo, trecho, origem)
        if chave in self.itens:
            self.itens[chave].vezes += 1
        else:
            self.itens[chave] = Achado(regra, onde, trecho, origem, commit)


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")


def e_git(repo: Path) -> bool:
    return git(repo, "rev-parse", "--git-dir").returncode == 0


def arquivos_rastreados(repo: Path) -> list[str]:
    if e_git(repo):
        saida = subprocess.run(["git", "-C", str(repo), "ls-files", "-z"], capture_output=True).stdout
        return [p for p in saida.decode("utf-8", "replace").split("\0") if p]
    achados = []
    for raiz, pastas, nomes in os.walk(repo):
        pastas[:] = [p for p in pastas if p != ".git"]
        achados += [os.path.relpath(os.path.join(raiz, n), repo) for n in nomes]
    return achados


def varrer_arvore(repo: Path, cfg: Config, acc: Acumulador) -> None:
    for caminho in arquivos_rastreados(repo):
        if regras.ignorado(caminho, cfg.ignorar):
            continue
        proibida = regras.arquivo_proibido(caminho)
        if proibida:
            acc.somar(proibida, caminho, caminho, caminho, "atual")
        arquivo = repo / caminho
        try:
            if arquivo.stat().st_size > 2_000_000 or b"\0" in arquivo.read_bytes()[:4096]:
                continue
            texto = arquivo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for numero, linha in enumerate(texto.splitlines(), 1):
            for regra, trecho in regras.achar_na_linha(linha, cfg):
                acc.somar(regra, caminho, f"{caminho}:{numero}", trecho, "atual")


def _checar_commit(hash_, nome, email, mensagem, cfg, acc):
    onde = f"commit {hash_}"
    if regras.PADRAO_ATRIBUICAO.search(mensagem):
        acc.somar(regras.MSG_ATRIBUICAO, "mensagens", onde, "Co-Authored-By/Generated with", "histórico", hash_)
    if regras.PADRAO_EMOJI.search(mensagem):
        acc.somar(regras.MSG_EMOJI, "mensagens", onde, "emoji", "histórico", hash_)
    email_ok = email.lower().endswith(regras.DOMINIOS_OK) or email in cfg.emails_permitidos
    if not email_ok:
        acc.somar(regras.AUTOR_EMAIL, "autores", onde, email, "histórico", hash_)
    for regra, trecho in regras.achar_na_linha(mensagem.replace("\n", " "), cfg):
        if regra.id != "email":
            acc.somar(regra, "mensagens", onde, trecho, "histórico", hash_)


def varrer_historico(repo: Path, cfg: Config, acc: Acumulador) -> int:
    """Lê todos os commits de todas as branches. Devolve quantos commits viu."""
    formato = "%x01%h%x02%an%x02%ae%x02%B%x03"
    proc = subprocess.Popen(
        ["git", "-C", str(repo), "log", "--all", "--no-textconv", "--no-color", "-p", f"--format={formato}"],
        stdout=subprocess.PIPE, text=True, errors="replace")
    commits, hash_, cabecalho, arquivo, numero = 0, "", None, "", 0
    for linha in proc.stdout:
        if cabecalho is not None:
            if "\x03" in linha:
                cabecalho.append(linha.split("\x03")[0])
                h, nome, email, *resto = "".join(cabecalho).split("\x02", 3)
                hash_ = h.lstrip("\x01")
                _checar_commit(hash_, nome, email, resto[0] if resto else "", cfg, acc)
                cabecalho = None
                commits += 1
            else:
                cabecalho.append(linha)
            continue
        if linha.startswith("\x01"):
            cabecalho = [linha]
            if "\x03" in linha:
                linha_toda = linha.split("\x03")[0]
                h, nome, email, *resto = linha_toda.split("\x02", 3)
                _checar_commit(h.lstrip("\x01"), nome, email, resto[0] if resto else "", cfg, acc)
                hash_, cabecalho = h.lstrip("\x01"), None
                commits += 1
            continue
        if linha.startswith("diff --git"):
            arquivo = linha.rsplit(" b/", 1)[-1].strip()
            continue
        if linha.startswith("new file mode") and not regras.ignorado(arquivo, cfg.ignorar):
            proibida = regras.arquivo_proibido(arquivo)
            if proibida:
                acc.somar(proibida, arquivo, arquivo, arquivo, "histórico", hash_)
            continue
        if linha.startswith("+") and not linha.startswith("+++") and not regras.ignorado(arquivo, cfg.ignorar):
            for regra, trecho in regras.achar_na_linha(linha[1:], cfg):
                acc.somar(regra, arquivo, arquivo, trecho, "histórico", hash_)
    proc.wait()
    return commits


# --- qualidade ---------------------------------------------------------------

LINK = re.compile(r"\]\(([^)\s]+)\)")


def checar_qualidade(repo: Path, acc: Acumulador) -> None:
    arquivos = set(arquivos_rastreados(repo))
    baixo = {p.lower() for p in arquivos}

    def falta(id_, gravidade, titulo, dica):
        acc.somar(Regra(id_, gravidade, titulo, dica), id_, "repositório", titulo, "atual")

    readme = next((p for p in arquivos if p.lower() == "readme.md"), None)
    if not readme:
        falta("sem-readme", ALTO, "Sem README", "Crie um README com o que é, como rodar e como testar.")
    else:
        texto = (repo / readme).read_text(encoding="utf-8", errors="replace")
        for alvo in LINK.findall(texto):
            if re.match(r"^(?:[a-z]+:|#|//)", alvo):
                continue
            caminho = urllib.parse.unquote(alvo.split("#")[0].split("?")[0])
            if caminho and not (repo / caminho).exists():
                acc.somar(Regra("link-quebrado", MEDIO, "Link do README que não existe", "Conserte o caminho ou tire o link."),
                          readme, readme, caminho, "atual")
    if not any(p.split("/")[-1].startswith(("license", "licence", "copying")) for p in baixo):
        falta("sem-licenca", MEDIO, "Sem licença", "Escolha uma licença antes de tornar público.")
    if ".gitignore" not in arquivos:
        falta("sem-gitignore", MEDIO, "Sem .gitignore", "Crie um `.gitignore` para segredos, dados e arquivos gerados.")
    tem_teste = any(re.search(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|\.(test|spec)\.[jt]sx?$", p) for p in arquivos)
    if not tem_teste:
        falta("sem-testes", BAIXO, "Sem testes", "Adicione testes: eles são parte da vitrine.")
    if not any(p.startswith(".github/workflows/") for p in arquivos):
        falta("sem-ci", BAIXO, "Sem CI", "Adicione um workflow do GitHub Actions que rode os testes.")


def vistoriar(repo: Path, cfg: Config, historico: bool = True) -> tuple[list[Achado], int]:
    acc = Acumulador()
    varrer_arvore(repo, cfg, acc)
    commits = varrer_historico(repo, cfg, acc) if historico and e_git(repo) else 0
    checar_qualidade(repo, acc)
    # o que está na árvore atual não precisa aparecer de novo como "histórico"
    atuais = {(a.regra.id, a.trecho) for a in acc.itens.values() if a.origem == "atual"}
    achados = [a for a in acc.itens.values() if a.origem == "atual" or (a.regra.id, a.trecho) not in atuais]
    achados.sort(key=lambda a: (regras.ORDEM[a.regra.gravidade], a.regra.id, a.onde))
    return achados, commits
