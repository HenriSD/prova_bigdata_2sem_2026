# API de consulta — MercadoFacil

Serviço HTTP local, **somente leitura**, que expõe os resultados dos estágios `sql`, `dw`, `viz` e `pipeline`. Implementado em `src/mfacil/api.py` com `ThreadingHTTPServer` da biblioteca padrão do Python (justificativa em `DECISOES.md`, seção api). Aparece na camada de consumo do desenho de arquitetura (`img/arquitetura.png`).

## Como subir

```bash
./run.sh api --input <diretório> [--port <porta>]
```

- `--input` é um diretório com **estes 4 arquivos**, com estes nomes exatos:
  `revenue_by_category.csv`, `top_categories.csv`, `dashboard_dataset.csv` e `pipeline_summary.json`.
- `--port` é opcional (padrão `8000`). O serviço escuta em `0.0.0.0`, roda em primeiro plano até ser encerrado (`Ctrl+C` ou `SIGTERM`) e **não grava nada**: lê os arquivos uma única vez, na inicialização.
- Se faltar algum dos 4 arquivos, o serviço **não sobe**: imprime a lista dos ausentes em `stderr` e termina com código diferente de 0.
- Não precisa de rede nem de credenciais AWS, e fica pronto em menos de 1 segundo.

**Exemplo com os resultados da amostra, dentro do container:**

```bash
mkdir -p saida/api
cp saida/revenue_by_category.csv saida/top_categories.csv saida/dashboard_dataset.csv saida/api/
cp saida/resumo.json saida/api/pipeline_summary.json     # o pipeline gravou como resumo.json

docker run --rm -p 8000:8000 -v "$PWD":/app mercadofacil ./run.sh api --input saida/api
```

## Convenções gerais

- Respostas em **JSON UTF-8**, com **chaves ordenadas** (`Content-Type: application/json; charset=utf-8`).
- Valores monetários e percentuais são **texto com 2 casas decimais** (`"885.52"`); `rank` é inteiro.
- Só aceita `GET` (e `HEAD`, sem corpo). Barra final no caminho é ignorada (`/health/` equivale a `/health`) e a *query string* é ignorada.
- Nomes de categoria com acento ou espaço vão codificados na URL (`eletr%C3%B4nicos`) e são decodificados pelo serviço.
- Erros sempre têm o formato `{"erro": "<mensagem>"}`.

## Endpoints

| Método e caminho | Resposta (200) | Origem dos dados |
|---|---|---|
| `GET /health` | `{"status": "ok"}` | — |
| `GET /receita-por-categoria` | lista de `{"category", "revenue"}`, ordenada por `category` | `revenue_by_category.csv` |
| `GET /receita-por-categoria/{categoria}` | um objeto `{"category", "revenue"}` | `revenue_by_category.csv` |
| `GET /top-categorias` | lista de `{"category", "pct_share", "rank", "revenue"}`, ordenada por `rank` | `dashboard_dataset.csv` |
| `GET /resumo` | conteúdo de `pipeline_summary.json` | `pipeline_summary.json` |

## Erros

| Situação | Status | Corpo |
|---|---|---|
| Categoria inexistente em `/receita-por-categoria/{categoria}` | `404` | `{"erro": "Categoria não encontrada: <categoria>"}` |
| Caminho inexistente | `404` | `{"erro": "Caminho inexistente: <caminho>"}` |
| Método diferente de `GET`/`HEAD` em um caminho existente | `405` | `{"erro": "Método não permitido: <MÉTODO>"}` (cabeçalho `Allow: GET, HEAD`) |

Um método não permitido em caminho **inexistente** responde `404` (o caminho é verificado primeiro).

## Exemplos de chamada e resposta

Os exemplos usam os resultados da **amostra** (JSON formatado aqui só para leitura; a API devolve em uma linha).

**Saúde**
```bash
curl -s localhost:8000/health
```
```json
{"status": "ok"}
```

**Receita por categoria**
```bash
curl -s localhost:8000/receita-por-categoria
```
```json
[
  {"category": "eletronicos", "revenue": "679.58"},
  {"category": "livros",      "revenue": "885.52"},
  {"category": "moda",        "revenue": "251.16"}
]
```

**Uma categoria**
```bash
curl -s localhost:8000/receita-por-categoria/livros
```
```json
{"category": "livros", "revenue": "885.52"}
```

**Categoria inexistente (404)**
```bash
curl -s -w " [%{http_code}]\n" localhost:8000/receita-por-categoria/games
```
```json
{"erro": "Categoria não encontrada: games"} [404]
```

**Top categorias**
```bash
curl -s localhost:8000/top-categorias
```
```json
[
  {"category": "livros",      "pct_share": "48.76", "rank": 1, "revenue": "885.52"},
  {"category": "eletronicos", "pct_share": "37.42", "rank": 2, "revenue": "679.58"},
  {"category": "moda",        "pct_share": "13.83", "rank": 3, "revenue": "251.16"}
]
```

**Resumo do pipeline**
```bash
curl -s localhost:8000/resumo
```
```json
{
  "categorias_ranqueadas": ["livros", "eletronicos", "moda"],
  "event_counts": {"add_to_cart": 14, "purchase": 6, "view": 40},
  "ml_accuracy": 0.9444,
  "products_por_categoria": {"eletronicos": 4, "livros": 3, "moda": 3},
  "sentiment_counts": {"neg": 10, "neu": 3, "pos": 2},
  "top_category": "livros",
  "usuarios_com_receita": 6
}
```

**Caminho inexistente e método não permitido**
```bash
curl -s -w " [%{http_code}]\n" localhost:8000/nada
curl -s -w " [%{http_code}]\n" -X POST localhost:8000/health
```
```json
{"erro": "Caminho inexistente: /nada"} [404]
{"erro": "Método não permitido: POST"} [405]
```

## Concorrência

O servidor cria **uma thread por requisição** (`ThreadingHTTPServer`, com fila de espera de 128 conexões). Como os dados são carregados uma vez e nunca alterados, as threads só leem estruturas imutáveis em memória, e por isso não precisam de travas. O teste de concorrência dispara 200 requisições a partir de 32 threads e exige que todas respondam `200`.

## Testes

Os testes ficam em `tests/test_api.py` e sobem o servidor numa porta livre. Cobrem: `/health`, ordenação da lista, categoria com acento, `404` de categoria e de caminho, `405`, conteúdo de `/top-categorias` e `/resumo`, e a concorrência.

```bash
docker run --rm mercadofacil python -m pytest tests/test_api.py -q
```

Além disso, o serviço foi testado como processo real, com `./run.sh api`, conferindo `/health`, uma categoria, o `405`, o `404` e o encerramento limpo por `SIGTERM`.

## Limitações

- **Sem autenticação nem TLS:** serve para uso local. Em produção, ficaria atrás de um proxy reverso com HTTPS e controle de acesso (e, por tratar de dados do negócio, não deve ser exposto à internet).
- **Dados estáticos:** são lidos na inicialização. Para ver resultados novos é preciso reiniciar o serviço.
- **Uma thread por requisição** não escala para milhares de conexões simultâneas; para isso, usaria um servidor assíncrono (por exemplo, Uvicorn).
- **Sem paginação nem filtros:** as listas são pequenas (uma linha por categoria).
- **Categoria com `/` no nome** não é suportada na rota de consulta individual.