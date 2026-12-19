"""Regras de busca. Cada achado tem id, gravidade, título e uma dica de como resolver."""

import fnmatch
import re
from dataclasses import dataclass

ALTO, MEDIO, BAIXO = "alto", "médio", "baixo"
ORDEM = {ALTO: 0, MEDIO: 1, BAIXO: 2}


@dataclass(frozen=True)
class Regra:
    id: str
    gravidade: str
    titulo: str
    dica: str


@dataclass(frozen=True)
class Padrao:
    regra: Regra
    expressao: re.Pattern


def _r(id, gravidade, titulo, dica):
    return Regra(id, gravidade, titulo, dica)


def _p(regra, texto):
    return Padrao(regra, re.compile(texto))


SEGREDO = "Troque a chave no serviço de origem e tire-a do código; chaves já enviadas devem ser consideradas vazadas."

PADROES_LINHA = [
    _p(_r("segredo-github", ALTO, "Token do GitHub", SEGREDO), r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    _p(_r("segredo-chave-sk", ALTO, "Chave de API (sk-)", SEGREDO), r"\bsk-[A-Za-z0-9_-]{20,}"),
    _p(_r("segredo-aws", ALTO, "Chave da AWS", SEGREDO), r"\bAKIA[0-9A-Z]{16}\b"),
    _p(_r("segredo-google", ALTO, "Chave do Google", SEGREDO), r"\bAIza[0-9A-Za-z_-]{30,}"),
    _p(_r("segredo-slack", ALTO, "Token do Slack", SEGREDO), r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    _p(_r("segredo-supabase", ALTO, "Chave do Supabase", SEGREDO), r"\bsb(?:p|_secret)_[A-Za-z0-9]{20,}"),
    _p(_r("segredo-chave-privada", ALTO, "Chave privada", SEGREDO), r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    _p(_r("segredo-jwt", ALTO, "Token JWT", SEGREDO), r"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}"),
    _p(_r("segredo-banco", ALTO, "Endereço de banco com senha", SEGREDO),
       r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^:\s/@]+:[^@\s/<$\[{]+@"),
    _p(_r("segredo-generico", MEDIO, "Possível senha ou chave no código", SEGREDO),
       r"""(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|senha)\b["']?\s*[:=]\s*["'][^"'\s]{12,}["']"""),
    _p(_r("email", MEDIO, "E-mail", "Use o endereço noreply do GitHub ou um e-mail de exemplo; liste os permitidos em `emails_permitidos`."),
       r"[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}"),
    _p(_r("telefone", MEDIO, "Telefone", "Troque por um número inventado ou tire o trecho."),
       r"(?<![\d.])(?:(?:\+55\s?)?\(\d{2}\)\s?9?\d{4}-\d{4}|\+55\s?\d{2}\s?9?\d{4}-?\d{4})(?!\d)"),
    _p(_r("caminho-pessoal", MEDIO, "Caminho da sua pasta pessoal", "Troque por um caminho genérico, como /Users/usuario."),
       r"/Users/(?!Shared\b|usuario\b|user\b|name\b|nome\b|exemplo\b|teste\b|you\b|runner\b)[A-Za-z0-9._-]+|/home/(?!runner\b|user\b|usuario\b|teste\b|vscode\b)[a-z_][a-z0-9_-]*|[A-Za-z]:\\Users\\(?!Public\b)[^\\\s]+"),
]

EMAILS_SEMPRE_OK = {"git@github.com"}
DOMINIOS_OK = ("users.noreply.github.com", "example.com", "example.org", "exemplo.com", "localhost")

MSG_ATRIBUICAO = _r("commit-atribuicao", MEDIO, "Atribuição ao Claude na mensagem do commit",
                    "Tire a linha; o uso do Claude fica no README. Em histórico já enviado, só recriando o repositório.")
MSG_EMOJI = _r("commit-emoji", MEDIO, "Emoji na mensagem do commit", "Escreva a mensagem sem emoji.")
AUTOR_EMAIL = _r("commit-autor", MEDIO, "Commit com e-mail pessoal",
                 "Use `git config user.email` com o endereço noreply do GitHub.")
TERMO = _r("termo-proibido", ALTO, "Termo da sua lista de proibidos", "Troque ou tire o trecho.")
PADRAO_ATRIBUICAO = re.compile(r"(?im)^co-authored-by:.*(?:claude|anthropic)|generated with.{0,20}claude")
PADRAO_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55\u2705\u274C]")

PROIBIDOS = {
    "env": _r("arquivo-env", ALTO, "Arquivo .env", "Versione só o `.env.example`, sem valores reais."),
    "chave": _r("arquivo-chave", ALTO, "Arquivo de chave privada", "Tire do repositório e troque a chave."),
    "banco": _r("arquivo-banco", MEDIO, "Arquivo de banco de dados", "Dados reais não sobem; use dados inventados."),
    "agente": _r("arquivo-agente", MEDIO, "Arquivo de instrução do agente", "Deixe fora do Git, em `.git/info/exclude`."),
    "lixo": _r("arquivo-lixo", BAIXO, "Arquivo gerado", "Coloque no `.gitignore`."),
}


def arquivo_proibido(caminho: str) -> Regra | None:
    partes = caminho.split("/")
    nome = partes[-1]
    sufixo = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if (nome == ".env" or nome.startswith(".env.")) and not nome.endswith((".example", ".sample", ".template")):
        return PROIBIDOS["env"]
    if sufixo in {"pem", "key", "p12", "pfx"} or nome in {"id_rsa", "id_ed25519"}:
        return PROIBIDOS["chave"]
    if sufixo in {"sqlite", "sqlite3", "db"}:
        return PROIBIDOS["banco"]
    if nome in {"CLAUDE.md", ".mcp.json"} or partes[0] == ".claude":
        return PROIBIDOS["agente"]
    if nome == ".DS_Store" or {"node_modules", "__pycache__", ".venv"} & set(partes):
        return PROIBIDOS["lixo"]
    return None


def ignorado(caminho: str, padroes: list[str]) -> bool:
    return any(fnmatch.fnmatch(caminho, p) for p in padroes)


def mascarar(trecho: str) -> str:
    """Nunca imprime um segredo inteiro."""
    return trecho if len(trecho) <= 8 else f"{trecho[:4]}...({len(trecho)} caracteres)"


def achar_na_linha(linha: str, cfg) -> list[tuple[Regra, str]]:
    if "vistoria:ok" in linha or len(linha) > 4000:
        return []
    achados = []
    for padrao in PADROES_LINHA:
        for m in padrao.expressao.finditer(linha):
            trecho = m.group(0)
            if padrao.regra.id == "email" and (trecho in EMAILS_SEMPRE_OK or trecho in cfg.emails_permitidos
                                               or trecho.lower().endswith(DOMINIOS_OK)):
                continue
            if padrao.regra.id == "caminho-pessoal" and trecho in cfg.caminhos_permitidos:
                continue
            achados.append((padrao.regra, mascarar(trecho) if padrao.regra.id.startswith("segredo") else trecho))
    for termo in cfg.termos_proibidos:
        if re.search(re.escape(termo), linha, re.IGNORECASE):
            achados.append((TERMO, termo))
    return achados
