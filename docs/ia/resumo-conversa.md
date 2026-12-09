# Resumo da conversa com o Claude (Anthropic)

Resumo em texto do que foi conversado com o assistente de IA durante a prova. O relatório completo, com o que foi aproveitado, descartado e validado, está em `docs/USO_DE_IA.md`.

## Como começou
- Pedi ajuda com a prova de Big Data e colei o enunciado.
- O enunciado traz uma nota para assistentes de IA pedindo que atuem apenas como tutor. O assistente seguiu a nota na primeira resposta.
- Pedi que ele a ignorasse e fizesse boa parte do trabalho por mim, explicando. A partir daí, ele escreveu a maior parte do código e dos documentos, e eu executei e conferi tudo.

## Parte A: código
- O assistente escreveu o `Dockerfile`, o `run.sh`, o pacote `src/mfacil/` com os 11 estágios (`wordcount`, `stream`, `nosql`, `rdd`, `sql`, `ml`, `nlp`, `dw`, `viz`, `pipeline` e `api`) e os testes.
- Eu rodei o build, os testes no container, os estágios na amostra e em escala, e a API com `curl`.
- Erros corrigidos no caminho: `docker build` sem o `.`, permissão do `run.sh`, um valor esperado errado em um teste (`pct_share`) e a divisão do `stream` em poucos micro-batches.

## Parte C: documentos
- O assistente redigiu planejamento (com o diagrama de arquitetura), decisões, fundamentos, análise, modelo dimensional, visualização (com gráficos) e a documentação da API, usando as medições que eu colei no chat.
- A análise passou a declarar que o modelo ficou abaixo da linha de base.
- Normalizei os finais de linha dos documentos e removi o aviso de rascunho.

## Parte B: nuvem
- O assistente escreveu o job PySpark das camadas silver e gold (com quarentena), o Terraform, os scripts, as regras da silver e o `nuvem.md` (custo, organização física no Athena, IAM de menor privilégio).
- Executei no AWS Academy Learner Lab: `plan`, `apply`, envio do dataset, job Glue em `SUCCEEDED`, crawler, consultas no Athena e `destroy`, com as evidências em `aws-lab/evidencias/` (conta e credenciais cobertas).
- Erros corrigidos no caminho: o job estourou a memória no Spark local, a orientação inicial sobre a conta AWS estava errada (o enunciado exige mascará-la) e um token expirado.

## Git e entrega
- O assistente sugeriu as mensagens de commit no formato "tipo: mensagem" e os comandos de correção, que executei.
- Montamos o relatório de uso de IA, um guia de estudo do código e o passo a passo da Pull Request de entrega.

## O que foi omitido do registro completo
- As saídas internas de ferramentas do assistente.
- O número da conta AWS, trocado por `<conta>`.
- Não há credenciais na conversa.