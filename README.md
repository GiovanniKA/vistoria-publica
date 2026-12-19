# vistoria-publica

Confere se um repositório Git está pronto para ficar público. Olha os arquivos de hoje e o histórico inteiro e lista, em português e do mais grave ao menos grave, o que precisa ser resolvido. Apagar um arquivo não o tira do histórico, então a conferência cobre os dois.

| Grupo | Exemplos | Gravidade |
|---|---|---|
| Segredos | tokens do GitHub, chaves `sk-`, AWS, Google, Slack, Supabase, chave privada, JWT, endereço de banco com senha | alta |
| Arquivos que não deviam subir | `.env`, chaves privadas, bancos de dados, `CLAUDE.md`, `.mcp.json`, `.claude/` | alta ou média |
| Dados pessoais | e-mails, telefones brasileiros, caminhos como `/Users/nome` | média |
| Termos seus | nomes e apelidos de terceiros listados em `termos_proibidos` | alta |
| Commits | atribuição a ferramenta de IA na mensagem, emoji, autor com e-mail pessoal | média |
| Qualidade | README, links quebrados, licença, `.gitignore`, testes, CI | alta a baixa |

Um segredo nunca é impresso por inteiro. Achados do arquivo atual aparecem como "atual"; os que só existem em commits antigos aparecem como "só no histórico", com o primeiro commit em que surgiram, e só se resolvem recriando o repositório com histórico novo.

## Usar

Python 3.11+ e Git, sem dependências.

```bash
python3 -m vistoria_publica caminho/do/repositorio    # ou `vistoria-publica` depois de `pip install .`
python3 -m vistoria_publica hook                      # instala um pre-push que barra achado alto (--no-verify passa uma vez)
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

## Testes e limites

```bash
python3 -m unittest discover -s tests -t .
```

Os testes criam repositórios Git temporários e montam os valores que parecem segredos na hora, então o próprio repositório passa na vistoria. É uma busca por padrões: acha o que é comum, não prova que não há nada, e não reescreve histórico.

## Licença

MIT, veja [LICENSE](LICENSE).

Feito em conjunto com o [Claude Code](https://claude.com/claude-code), usado como ferramenta de desenvolvimento.
