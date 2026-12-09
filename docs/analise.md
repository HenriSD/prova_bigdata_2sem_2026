# Análise dos resultados — MercadoFacil

## 1. Resultados obtidos

| Indicador | Amostra | Escala |
|---|---|---|
| Eventos `view` / `add_to_cart` / `purchase` | 40 / 14 / 6 | 3.002.011 / 1.497.651 / 500.338 |
| Usuários com receita | 6 | 50 |
| Produtos por categoria | eletronicos 4, livros 3, moda 3 | casa 50.240, eletronicos 50.217, moda 50.167, livros 49.879, esporte 49.497 |
| Categorias ranqueadas (receita, da maior para a menor) | livros, eletronicos, moda | casa, eletronicos, moda, livros, esporte |
| Categoria de rank 1 | livros | casa |
| Acurácia do modelo (`ml_accuracy`) | 0,9444 | 0,8112 |
| Sentimento `neg` / `neu` / `pos` | 10 / 3 / 2 | 416.584 / 416.760 / 416.656 |

**Receita por categoria**

| Categoria | Amostra | Escala |
|---|---|---|
| casa | — | 25.766.547,13 |
| eletronicos | 679,58 | 25.745.953,17 |
| moda | 251,16 | 25.674.345,26 |
| livros | 885,52 | 25.315.759,77 |
| esporte | — | 25.076.682,32 |

Receita total em escala: 127.579.287,65. Na amostra, `livros` lidera com 885,52, seguido de `eletronicos` (679,58) e `moda` (251,16).

Observações:
- A amostra tem 3 categorias e a escala tem 5, então o corte do top 5 devolve todas em ambos os casos.
- Na amostra, cada um dos 6 usuários com compra tem exatamente 1 compra (6 compras, 6 usuários). Em escala só há 50 usuários, com cerca de 10 mil compras cada em média.
- A categoria líder muda entre a amostra e a escala (`livros` contra `casa`). A amostra, com 6 compras, é pequena demais para antecipar o ranking de escala.
- Em escala, as 5 categorias têm receitas **muito próximas**: cada uma responde por 19,7% a 20,2% do total, e a diferença entre a primeira (`casa`) e a segunda (`eletronicos`) é de 20.593,96, ou 0,08% da receita de `casa`. O ranking é frágil: uma pequena variação nos dados trocaria as posições, então a conclusão de negócio é "receita distribuída de forma equilibrada", e não "`casa` domina". Isso também explica por que a categoria líder da amostra (`livros`, com 6 compras) é a quarta em escala.
- A proporção de compras se mantém: 10,0% na amostra e 10,0% em escala (500.338 de 5.000.000).

## 2. Avaliação crítica do modelo

**Linha de base escolhida:** classificador que prevê sempre "não converteu" (a classe majoritária). Escolhi essa porque o problema é desbalanceado: só 10% dos eventos são compra. Uma acurácia alta pode vir apenas de acertar sempre a classe comum. A linha de base é medida no mesmo conjunto de teste do modelo (`train_test_split` com `test_size=0.3` e `random_state=42`).

| Cenário | Acurácia do modelo (3 features) | Linha de base no teste | Diferença |
|---|---|---|---|
| Amostra (18 exemplos de teste) | 0,9444 | 0,8889 | +0,0555 (1 acerto a mais) |
| Escala (1,5 milhão de exemplos de teste) | 0,8112 | 0,9000 | **−0,0888** |

**Conclusão: o modelo não é útil.**
- Em escala, a árvore acerta **menos** que a linha de base trivial, quase 9 pontos percentuais abaixo.
- Na amostra, o "ganho" de 5,5 pontos é 1 exemplo a mais em 18. Isso é ruído, e não evidência de que o modelo funciona.
- A acurácia de 0,8112 é compatível com um classificador **sem sinal**: se as previsões fossem independentes do rótulo, com 10% de positivos, a acurácia esperada seria 0,9² + 0,1² = 0,82. O resultado observado é muito próximo disso, o que sugere que `price`, `price_ratio` e `user_bucket` não carregam informação sobre a conversão.
- A árvore sem limite de profundidade (`DecisionTreeClassifier(random_state=42)`) tende a memorizar o treino, inclusive o ruído, e prever "compra" em muitos casos em que não há compra (muitos falsos positivos), o que derruba a acurácia.

**Por que `event_type_idx` não pode ser feature:** ela é o tipo do evento codificado (0, 1, 2), e o rótulo `converteu` vale 1 exatamente quando o evento é `purchase`. Ou seja, a feature **contém a resposta**: é *vazamento de dados* (*data leakage*). Medi isso: com `event_type_idx` a acurácia vai a **1,0 tanto na amostra quanto em escala**, mesmo num modelo que, sem ela, não supera o acaso. Um resultado perfeito é um sinal de alerta, e não de qualidade. Em produção, o modelo precisaria prever a compra **antes** de ela acontecer, e nesse momento `event_type_idx` não existe.

**Limitações da avaliação:**
- A acurácia sozinha é inadequada para dados desbalanceados.
- Há um único *split*, sem validação cruzada, então não dá para medir a variação.
- O dataset é sintético, e as features podem não ter sido geradas com relação à conversão.

**O que eu faria para melhorar:**
- Reportar precisão, revocação, F1 e AUC (ROC/PR) da classe "comprou", e comparar sempre com a linha de base.
- Limitar a profundidade da árvore ou usar floresta aleatória, e ajustar `class_weight="balanced"`.
- Usar validação cruzada estratificada.
- Criar features informativas e disponíveis **antes** da compra: contagem de visualizações e de itens no carrinho do usuário nas últimas horas, tempo desde o último evento, categoria e preço relativo do produto.

## 3. Sentimento calculado contra `rating`

Tabela cruzada em escala (1.250.000 reviews):

| rating | neg | neu | pos |
|---|---|---|---|
| 1 | 207.701 | 0 | 0 |
| 2 | 208.883 | 0 | 0 |
| 3 | 0 | 416.760 | 0 |
| 4 | 0 | 0 | 208.363 |
| 5 | 0 | 0 | 208.293 |

Na amostra (15 reviews), o padrão é o mesmo: notas 1 e 2 vão para `neg` (5 e 5), a nota 3 para `neu` (3) e a nota 4 para `pos` (2). A amostra não tem nota 5.

**Leitura:** a concordância é **perfeita (100%)** com o mapeamento 1–2 → `neg`, 3 → `neu`, 4–5 → `pos`. Isso não indica que o léxico seja bom. Indica que o texto das reviews foi **gerado a partir do `rating`**, com um vocabulário que o léxico do enunciado reconhece. Em avaliações reais, escritas por pessoas, a concordância seria bem menor. O resultado serve para validar que o código implementa o contrato, mas não para concluir que o método é preciso.

## 4. Limitações da abordagem de sentimento

- **Comparação exata de tokens:** `ótima`, `Excelente` e `excelente!` não casam com `otima` e `excelente`. Maiúsculas, acentos e pontuação grudada na palavra fazem o token ser perdido (o contrato do estágio pede essa regra literal).
- **Negação:** em "não gostei", `nao` conta como negativo e `gostei` como positivo, e o empate cai em `neu`, quando a frase é negativa.
- **Palavras de intensidade ambíguas:** `muito`, `bem` e `bastante` contam como positivas mesmo em "muito ruim" (que vira empate).
- **Ironia, gírias e contexto:** não são tratados.
- **Léxico pequeno e fixo:** poucas palavras, sem pesos, e sem adaptação ao domínio.
- **Sem avaliação independente:** a única referência é o `rating`, que foi usado para gerar o texto.

**O que eu melhoraria:**
1. Normalizar o texto (minúsculas, remoção de acentos e pontuação) antes de comparar.
2. Tratar negação com uma janela de 1 a 3 palavras após `nao`/`nunca`.
3. Treinar um classificador (TF-IDF + regressão logística) com o `rating` como rótulo, e avaliar com validação cruzada e F1 por classe.
4. Em produção, usar um modelo de linguagem pré-treinado para português, avaliado em uma amostra rotulada à mão.
5. Medir a concordância com o `rating` em reviews reais, sem a influência do gerador.