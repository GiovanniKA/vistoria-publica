# vistoria-publica

Confere se um repositório Git está pronto para ficar público. Olha os arquivos e o histórico inteiro, porque apagar um arquivo não o tira do histórico, e lista em português, do mais grave ao menos grave, o que precisa ser resolvido.

| Grupo | Exemplos | Gravidade |
|---|---|---|
| Segredos | tokens, chaves de API, chave privada, JWT, endereço de banco com senha | alta |
| Arquivos que não deviam subir | `.env`, chaves, bancos de dados, `CLAUDE.md`, `.claude/` | alta ou média |
| Dados pessoais | e-mails, telefones, caminhos como `/Users/nome` | média |
| Termos seus | nomes e apelidos listados em `termos_proibidos` | alta |
| Commits | atribuição a ferramenta de IA, emoji, autor com e-mail pessoal | média |
| Qualidade | README, links quebrados, licença, `.gitignore`, testes, CI | alta a baixa |

Um segredo nunca é impresso por inteiro. Cada achado diz se está nos arquivos de agora ou "só no histórico", com o primeiro commit em que surgiu. O segundo caso só se resolve recriando o repositório com histórico novo.

## Usar

Python 3.11+ e Git, sem dependências.

```bash
python3 -m vistoria_publica caminho/do/repositorio    # ou `vistoria-publica` depois de `pip install .`
python3 -m vistoria_publica hook                      # instala um pre-push que barra achado alto
```

Opções: `--sem-historico`, `--formato json`, `--falhar-em alto|medio|baixo|nunca` (padrão: alto) e `--config arquivo`.

No GitHub Actions:

```yaml
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0   # precisa do histórico inteiro
      - uses: GiovanniKA/vistoria-publica@main
```

## Configuração

`.vistoria.toml` na raiz, tudo opcional. Para ignorar uma linha, escreva `vistoria:ok` nela.

```toml
termos_proibidos = ["ApelidoDeAlguem"]     # alta gravidade, sem diferenciar maiúsculas
emails_permitidos = ["contato@exemplo.com"]
caminhos_permitidos = ["/Users/usuario/exemplo"]
ignorar = ["tests/*", "docs/exemplos/*"]
```

## Testes

```bash
python3 -m unittest discover -s tests -t .
```

A busca é por padrões: acha o que é comum, mas não prova que não há nada, e não reescreve histórico.

## Licença

MIT, veja [LICENSE](LICENSE).

Feito em conjunto com o [Claude Code](https://claude.com/claude-code), usado como ferramenta de desenvolvimento.
