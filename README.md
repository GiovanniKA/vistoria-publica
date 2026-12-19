# vistoria-publica

Confere se um repositório Git está pronto para ficar público. Olha os arquivos de hoje e o histórico inteiro, e mostra o que precisa ser resolvido, em português, do mais grave ao menos grave.

Nasceu de um problema real: apagar um arquivo não o tira do histórico, então o que importa é saber antes de publicar o que ficou para trás.

## O que ela confere

| Grupo | Exemplos | Gravidade |
|---|---|---|
| Segredos | tokens do GitHub, chaves `sk-`, AWS, Google, Slack, Supabase, chave privada, JWT, endereço de banco com senha | alta |
| Arquivos que não deviam subir | `.env`, chaves privadas, bancos de dados, `CLAUDE.md`, `.mcp.json`, `.claude/` | alta ou média |
| Dados pessoais | e-mails, telefones brasileiros, caminhos como `/Users/nome` | média |
| Termos seus | nomes e apelidos de terceiros que você lista em `termos_proibidos` | alta |
| Commits | atribuição ao Claude na mensagem, emoji, autor com e-mail pessoal | média |
| Qualidade | README, links quebrados, licença, `.gitignore`, testes, CI | alta a baixa |

Um segredo nunca é impresso por inteiro: aparece só o começo e o tamanho.

Achados que já existem no arquivo atual aparecem como "atual". Os que só existem em commits antigos aparecem como "só no histórico", com o primeiro commit em que surgiram. Esses só se resolvem recriando o repositório com um histórico novo.

## Usar

Precisa de Python 3.11 ou mais novo e de Git. Não tem dependências.

```bash
python3 -m vistoria_publica caminho/do/repositorio
```

Ou, instalado com `pip install .`:

```bash
vistoria-publica
```

| Opção | O que faz |
|---|---|
| `--sem-historico` | olha só os arquivos atuais (mais rápido) |
| `--formato json` | saída para outros programas |
| `--falhar-em alto\|medio\|baixo\|nunca` | gravidade que faz o comando terminar com erro (padrão: alto) |
| `--config arquivo` | outra configuração (padrão: `.vistoria.toml` do repositório) |

### Bloquear o push

```bash
python3 -m vistoria_publica hook
```

Instala um `pre-push` que roda a vistoria e barra o envio se houver achado alto. Para passar uma vez: `git push --no-verify`.

### No GitHub

```yaml
jobs:
  vistoria:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0   # precisa do histórico inteiro
      - uses: GiovanniKA/vistoria-publica@main
```

## Configuração

Arquivo `.vistoria.toml` na raiz do repositório, tudo opcional:

```toml
termos_proibidos = ["ApelidoDeAlguem"]     # alta gravidade, sem diferenciar maiúsculas
emails_permitidos = ["contato@exemplo.com"]
caminhos_permitidos = ["/Users/usuario/exemplo"]
ignorar = ["tests/*", "docs/exemplos/*"]    # caminhos que a vistoria não olha
```

Para ignorar uma linha, escreva `vistoria:ok` nela.

## Testes

```bash
python3 -m unittest discover -s tests -t .
```

Os testes criam repositórios Git temporários. Os valores que parecem segredos são montados na hora, então este repositório passa na própria vistoria.

## Limites

- É uma busca por padrões: acha o que é comum, não prova que não há nada. Leia o README e o código antes de publicar.
- Não reescreve histórico. Se o histórico estiver sujo, a saída recomendada é um repositório novo com histórico curado.

## Licença

MIT, veja [LICENSE](LICENSE).

Feito com o [Claude Code](https://claude.com/claude-code): as decisões e as regras são minhas, e o código foi escrito com a IA.
