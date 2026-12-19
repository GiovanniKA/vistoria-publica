"""Linha de comando: vistoria-publica [pasta] e vistoria-publica hook [pasta]."""

import argparse
import json
import stat
import sys
from collections import Counter
from pathlib import Path

from . import regras
from .varredura import Config, e_git, vistoriar

HOOK = """#!/bin/sh
# Instalado por vistoria-publica. Para ignorar uma vez: git push --no-verify
PYTHONPATH="{pacote}" "{python}" -m vistoria_publica "$(git rev-parse --show-toplevel)" --falhar-em alto || {{
  echo "Push bloqueado pela vistoria-publica. Resolva os achados ou use --no-verify." >&2
  exit 1
}}
"""


def relatorio(repo: Path, achados, commits: int) -> str:
    contagem = Counter(a.regra.gravidade for a in achados)
    linhas = [f"Vistoria de {repo.resolve().name}" + (f" ({commits} commits no histórico)" if commits else " (sem histórico)")]
    if not achados:
        return "\n".join(linhas + ["Nenhum achado. O repositório está pronto para ficar público."])
    linhas.append("Resumo: " + ", ".join(f"{contagem[g]} {g}" for g in (regras.ALTO, regras.MEDIO, regras.BAIXO) if contagem[g]))
    for gravidade in (regras.ALTO, regras.MEDIO, regras.BAIXO):
        grupo = [a for a in achados if a.regra.gravidade == gravidade]
        if not grupo:
            continue
        linhas += ["", gravidade.upper()]
        ultima = None
        for a in grupo:
            if a.regra.id != ultima:
                linhas.append(f"  {a.regra.titulo}  [{a.regra.id}]")
                linhas.append(f"    como resolver: {a.regra.dica}")
                ultima = a.regra.id
            vezes = f" ({a.vezes} vezes)" if a.vezes > 1 else ""
            if a.origem == "histórico":
                onde = f"{a.onde}, só no histórico, primeiro no commit {a.commit}"
            else:
                onde = a.onde
            linhas.append(f"    - {onde}: {a.trecho}{vezes}")
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "hook":
        return instalar_hook(Path(argv[1] if len(argv) > 1 else "."))

    ap = argparse.ArgumentParser(prog="vistoria-publica", description="Confere se um repositório está pronto para ficar público.")
    ap.add_argument("pasta", nargs="?", default=".", help="pasta do repositório (padrão: a atual)")
    ap.add_argument("--config", help="arquivo de configuração (padrão: .vistoria.toml na pasta)")
    ap.add_argument("--formato", choices=["texto", "json"], default="texto")
    ap.add_argument("--sem-historico", action="store_true", help="olha só os arquivos atuais")
    ap.add_argument("--falhar-em", choices=["alto", "médio", "baixo", "nunca"], default="alto",
                    type=lambda s: "médio" if s == "medio" else s,
                    help="gravidade mínima que faz o comando terminar com erro (padrão: alto)")
    args = ap.parse_args(argv)

    repo = Path(args.pasta)
    if not repo.is_dir():
        print(f"Pasta não encontrada: {repo}", file=sys.stderr)
        return 2
    cfg = Config.ler(Path(args.config) if args.config else repo / ".vistoria.toml")
    achados, commits = vistoriar(repo, cfg, historico=not args.sem_historico)

    if args.formato == "json":
        print(json.dumps({"commits": commits, "achados": [a.como_dict() for a in achados]}, ensure_ascii=False, indent=2))
    else:
        print(relatorio(repo, achados, commits))
    if args.falhar_em == "nunca":
        return 0
    limite = regras.ORDEM[args.falhar_em]
    return 1 if any(regras.ORDEM[a.regra.gravidade] <= limite for a in achados) else 0


def instalar_hook(repo: Path) -> int:
    if not e_git(repo):
        print("Esta pasta não é um repositório Git.", file=sys.stderr)
        return 2
    destino = repo.resolve() / ".git" / "hooks" / "pre-push"
    if destino.exists() and "vistoria-publica" not in destino.read_text():
        print(f"Já existe um pre-push que não é meu em {destino}; não mexi.", file=sys.stderr)
        return 2
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(HOOK.format(pacote=Path(__file__).resolve().parent.parent, python=sys.executable))
    destino.chmod(destino.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"Hook instalado em {destino}. O push será bloqueado se houver achado de gravidade alta.")
    return 0
