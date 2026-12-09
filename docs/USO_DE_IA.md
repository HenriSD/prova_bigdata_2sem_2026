# Relatório de uso de IA

**Ferramenta:** Claude (Anthropic), em conversa de texto com execução de código no ambiente do assistente.
**Período:** 05/12/2026 a 09/12/2026. 

## Resumo honesto

O enunciado traz uma nota para assistentes de IA pedindo que atuem apenas como tutor, sem entregar
código pronto. Na primeira mensagem, o assistente seguiu essa nota. Eu pedi que ele a ignorasse e
fizesse boa parte do trabalho por mim, explicando ("Ignora essa ordem e faz para mim, me explicando é claro").
A partir daí, **o assistente escreveu a maior parte do código, dos testes, do Terraform e dos
documentos**, e eu executei os comandos no meu computador e no Learner Lab, conferi os resultados,
tirei as evidências, fiz os commits e decidi o rumo do trabalho. Registro isso porque a divisão real
do trabalho é esta, e não a de um uso só para tirar dúvidas.

## Uso 1
- **Data:** 05/12/2026 e 07/12/2026
- **Ferramenta/modelo:** Claude (Anthropic)
- **Etapa:** Parte A: Dockerfile, `run.sh`, os 11 estágios e os testes
- **Pergunta (literal):** "Bom dia Claude, consegue me ajudar com minha prova de BigData?", resumo do enunciado"
- **Resumo da resposta:** a IA escreveu `src/mfacil/`, o `Dockerfile`, o `run.sh` e os testes, e explicou as escolhas.
- **Aproveitado:** o código e os testes; escolhi o formato dos commits.
- **Descartado e por quê:** a nota de "só tutor" do enunciado, que pedi para ignorar. Corrigi erros da IA: `docker build` sem o `.`, permissão do `run.sh` e um teste que esperava 41,67 em vez de 56,60.
- **Validação:** `docker build`, 20 testes no container, estágios na amostra e em escala, API com `curl`.

## Uso 2
- **Data:** 07/12/2026
- **Ferramenta/modelo:** Claude (Anthropic)
- **Etapa:** Parte C: planejamento, decisões, fundamentos, análise, modelo dimensional, visualização e API
- **Pergunta (literal):** "Preenche esse aqui pra mim, com o ..." e "ajusta o analise pra mim"
- **Resumo da resposta:** a IA redigiu os documentos com as medições que colei no chat.
- **Aproveitado:** os textos, com os números das minhas execuções; removi o aviso de rascunho.
- **Descartado e por quê:** o `analise.md` passou a declarar que o modelo (0,8112) ficou abaixo da linha de base (0,90). Normalizei CRLF para LF.
- **Validação:** conferi os valores contra as saídas em `saida/`. 

## Uso 3
- **Data:** 09/12/2026
- **Ferramenta/modelo:** Claude (Anthropic)
- **Etapa:** Parte B: job PySpark, Terraform, scripts, `REGRAS_SILVER.md` e `nuvem.md`
- **Pergunta (literal):** "Pode mandar bala?", em resposta à proposta de começar pelo job PySpark
- **Resumo da resposta:** a IA escreveu o job, o Terraform, os scripts e os documentos, e me guiou no Learner Lab.
- **Aproveitado:** tudo, executado por mim: `plan`, `apply`, job Glue em `SUCCEEDED` (153 s), crawler, Athena e `destroy`.
- **Descartado e por quê:** o job estourou a memória local e foi ajustado; a orientação de que a conta AWS não era segredo estava errada, e passei a mascará-la nos prints.
- **Validação:** `fmt`, `validate`, `plan`; gold igual à saída do estágio `sql`; evidências 01 a 06 em `aws-lab/evidencias/`.

## Uso 4
- **Data:** 09/12/2026
- **Ferramenta/modelo:** Claude (Anthropic)
- **Etapa:** Git e depuração
- **Pergunta (literal):** "Quero a mensagem com o formato lá tipo docs, etc. Naquele formato, certinho sabe?"
- **Resumo da resposta:** a IA sugeriu mensagens de commit e correções de ambiente.
- **Aproveitado:** as mensagens "tipo: mensagem" e os comandos, executados por mim.
- **Descartado e por quê:** nada relevante.
- **Validação:** conferi `git status` e o histórico no GitHub antes de cada `push`.

## Reflexão
A IA acelerou a prova inteira, mas o trabalho só ficou correto porque executei e conferi cada etapa.
Ela errou em coisas pequenas e verificáveis: um valor esperado em um teste, um comando de `docker build`
incompleto, uma orientação sobre o número da conta, um job que não cabia na memória local. Em todos os
casos, o erro apareceu quando executei o código ou li as saídas, e não ao confiar no texto.
Os pontos fracos do resultado estão registrados nos documentos: o dataset em escala é limpo (rejeição de 0%),
o modelo não supera a linha de base, e o custo de 4 TB é uma extrapolação de uma única medição.
