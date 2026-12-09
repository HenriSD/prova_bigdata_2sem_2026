# Visualização — MercadoFacil


> Os dois gráficos usam os resultados do **dataset em escala** (5 milhões de eventos) e são gerados por
> [`scripts/gerar_graficos.py`](../scripts/gerar_graficos.py), que lê `saida/rbc_escala.csv` (estágio `sql`)
> e `saida/resumo_escala.json` (estágio `pipeline`).

## Gráfico 1 — Receita por categoria

![Receita por categoria](img/receita_por_categoria.png)

**Pergunta de negócio:** quais categorias geram mais receita, e quanto cada uma pesa no total?

**Leitura:** as cinco categorias têm receita quase igual, entre 25,08 e 25,77 milhões, e cada uma responde por 19,7% a 20,2% do total de 127,58 milhões. `casa` lidera, mas a diferença para `eletronicos` é de apenas 0,08%. A conclusão de negócio é "receita distribuída de forma equilibrada", e não "uma categoria domina".

**Por que barras horizontais:** o objetivo é **comparar magnitudes** de uma medida entre poucas categorias, e barras alinhadas em uma mesma linha de base são o que o olho compara com mais exatidão. As barras partem do zero, porque cortar o eixo exageraria diferenças que na prática são de 2,7% entre a maior e a menor. A orientação horizontal acomoda os nomes sem girar texto, e a ordenação da maior para a menor mostra o ranking de relance. Uma só cor basta, pois as categorias são a mesma medida e a ordem já vem da posição. Em vez de uma rosca (ou pizza) para a participação percentual, escrevi o percentual ao lado do valor de cada barra: a rosca exigiria comparar ângulos, e com fatias de cerca de 20% cada, isso é impossível de ler. Cada barra tem rótulo direto, então não há legenda nem necessidade de eixo para ler o valor.

## Gráfico 2 — Funil de conversão

![Funil de conversão](img/funil_conversao.png)

**Pergunta de negócio:** em que etapa da jornada o marketplace perde mais clientes?

**Leitura:** de 3.002.011 visualizações, 1.497.651 viram adição ao carrinho (49,9%) e 500.338 viram compra, o que representa 33,4% dos carrinhos e 16,7% das visualizações. A maior perda proporcional acontece entre o carrinho e a compra: dois em cada três carrinhos não terminam em compra, e esse é o ponto onde uma ação (frete, lembrete, simplificar o pagamento) teria mais efeito.

**Por que barras horizontais em sequência, e não funil desenhado:** as três etapas têm uma **ordem natural**, e o comprimento de cada barra compara a quantidade de eventos sem a distorção de um desenho de funil. O tom do azul vai do claro ao escuro conforme a etapa avança, uma rampa de uma só cor, para sugerir sequência sem introduzir categorias diferentes. Os percentuais entre etapas estão escritos nas próprias barras, então o leitor não precisa calcular. O eixo parte do zero.

## Reprodução

```bash
# 1. gerar os resultados em escala (já feitos antes)
./run.sh sql      --input aws-lab/data/escala --output saida/rbc_escala.csv
./run.sh pipeline --input aws-lab/data/escala --output saida/resumo_escala.json

# 2. gerar os gráficos (requer matplotlib)
pip install matplotlib
python scripts/gerar_graficos.py
```

O `matplotlib` não faz parte do `requirements.txt` da prova nem do container de correção. O script é uma ferramenta de documentação e não é chamado por nenhum estágio de `./run.sh`.

## Limitações

- A receita de cada categoria é tão parecida que o ranking não é estável: qualquer ruído nos dados trocaria as posições. O gráfico mostra isso, mas quem só olhar a ordem pode superestimar a diferença.
- O funil usa contagem de **eventos**, e não de sessões ou usuários: o mesmo usuário (são 50, no dataset sintético) pode ter várias visualizações do mesmo produto, e as etapas não são necessariamente do mesmo produto. A taxa de 16,7% é, portanto, uma razão entre contagens de eventos, e não a probabilidade de um visitante comprar.
- Os dados são sintéticos, com 50 usuários, então os padrões servem para demonstrar a técnica, e não para decisões de negócio reais.