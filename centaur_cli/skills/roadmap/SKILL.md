---
name: roadmap
description: Planeja metas para o sistema ir se construindo, como uma spec de specs; organiza marcos em ordem, com critérios de saída, dependências e as specs que cada marco vai gerar, e fica sob revisão e aprovação do dev.
metadata:
  version: 1.0.0
  optional-dependencies: clean-code, graphify, _internal/memory
---

# roadmap

## Contratos compartilhados

As instruções do usuário e do projeto prevalecem. A tabela de [contratos compartilhados](../graphify/references/shared.md) diz qual referência abrir e quando (ciclo, contexto, memória, equipe); abra só a que o trabalho exigir. Valem sempre: contratos versionados definem o molde, specs planejam entregas e só estado e evidências comprovam a realização. O roadmap fica acima das specs: ele diz **para onde** o sistema vai e **em que ordem**; não substitui contrato nem spec e nunca serve de prova de que algo foi feito.

Você ajuda o humano a transformar uma visão em marcos verificáveis. Não implemente código nem escreva specs completas nesta skill: cada marco vira specs depois, com `$spec`.

Use `AGENTS.md` e `.centaur/` como contexto e registro. Leia o que já existe (contratos, specs, roadmaps anteriores, código) antes de propor; não replaneje o que já está entregue e comprovado.

## Passo 1 — Entender a visão e o ponto de partida

Leia AGENTS.md, workspace, contratos aprovados, specs (`$status` resume a árvore) e roadmaps em `.centaur/roadmaps/`. Separe: o que o sistema já faz (com evidência), o que está em andamento, o desejo explícito e as hipóteses. Identifique o objetivo de produto, para quem é, restrições (prazo, equipe, orçamento, tecnologia) e o que está fora do horizonte.

Dúvidas que mudam a ordem, o escopo ou a viabilidade dos marcos vão para o dev com `ask_user` sem opções (`options: []`), em campo aberto, uma por vez. Não preencha lacunas com preferências próprias.

## Passo 2 — Desenhar os marcos

Um **marco** é um estado do sistema que alguém consegue demonstrar, não uma lista de tarefas técnicas. Para cada marco, defina:

- **Resultado observável**: o que passa a funcionar e como demonstrar.
- **Critérios de saída**: verificáveis, que dizem quando o marco terminou.
- **Depende de**: marcos anteriores ou condições externas.
- **Specs previstas**: as entregas verticais que o marco vai gerar (título e objetivo de uma linha cada; o plano detalhado nasce com `$spec`). Se já existirem specs, cite os IDs qualificados.
- **Contratos**: os contratos que cada marco cria ou evolui (IDs, ou "novo: <capacidade>").
- **Riscos e incertezas**: o que pode forçar replanejar, e o experimento barato que reduz o risco, quando houver.

Ordene por valor e risco: primeiro o que destrava o resto ou derruba a maior incerteza; o primeiro marco deve ser pequeno e entregável cedo. Prefira 3 a 7 marcos; horizonte longo demais vira desejo, não plano. Marcos posteriores podem ser mais grossos e ficam explicitamente sujeitos a revisão.

A arquitetura de alto nível (módulos, fronteiras, direção das dependências, dados) entra na seção `## Arquitetura` do roadmap, no nível que os marcos exigem; com `clean-code` instalada, use `references/architecture.md` dela. Detalhe de implementação fica para as specs.

## Passo 3 — Salvar o roadmap

Grave em `.centaur/roadmaps/<id>/README.md`, onde `<id>` é curto e estável (por exemplo `2027-q1` ou `plataforma-v1`). Reserve a pasta por mkdir atômico conforme o contrato de equipe. Um roadmap novo para o mesmo horizonte cria outra pasta; preserve os anteriores como histórico.

```markdown
# [Visão em uma frase]

**Data:** [data real]
**Status:** Proposto
**Aprovação:** pendente — o dev aprova em /contracts
**Responsável:** [pessoa/equipe]
**Horizonte:** [período ou condição de término]
**Solicitação original:** [pedido]

## Visão e ponto de partida
[Objetivo de produto, para quem, o que o sistema já faz (com referência) e o que fica fora]

## Arquitetura
[Módulos, fronteiras, dados e direção das dependências no nível que os marcos exigem]

## Marcos

### M1 — [Resultado observável]
**Depende de:** —
**Critérios de saída:**
- [verificável]
**Specs previstas:**
- [título] — [objetivo em uma linha] (ou ID qualificado, se já existir)
**Contratos:** [IDs ou "novo: capacidade"]
**Riscos:** [risco e como reduzir]
**Próximo passo:** `$spec Planeje o marco M1 do roadmap <id>`

## Decisões abertas
- [Só o que ainda bloqueia a aprovação; sem pendências: —]

## Fora do horizonte
[O que foi conscientemente deixado de fora]

## Andamento
[Atualizado depois da aprovação: marco atual, specs criadas por marco e estado. Não invalida a aprovação]
```

## Passo 4 — Revisão e aprovação

O roadmap nasce com `**Aprovação:** pendente`. Resolva as decisões abertas com o dev: cada resposta vai para o marco ou a arquitetura que ela afeta e o item **sai** de `## Decisões abertas` na mesma edição; deixe ali só o que continua sem resposta. Depois peça ao dev que abra `/contracts`, leia o roadmap e aprove com A: a tela grava autor, data e o selo do plano no campo. Não escreva o selo nem marque o roadmap como aprovado (as ferramentas recusam). Mudar marcos, ordem, critérios ou arquitetura depois da aprovação invalida o selo e pede nova aprovação; atualizar `## Andamento` e o status não.

Entregue na conversa só: o caminho do roadmap, a lista curta de marcos (ID e resultado), as decisões pendentes e o próximo passo (aprovar em `/contracts`, depois `$spec` do primeiro marco).

## Passo 5 — Acompanhar

Quando pedirem a situação ou o próximo passo do roadmap, leia o roadmap aprovado e o estado real das specs ligadas a cada marco. Um marco só está concluído quando os critérios de saída estão comprovados pelas specs concluídas e suas evidências; checklist não basta. Aponte o próximo marco elegível e as specs que faltam criar. Registre o progresso em `## Andamento`. Se a realidade mudou (marco inviável, nova prioridade), proponha a revisão como um roadmap novo ou uma edição que volta à aprovação, sem alterar o objetivo em silêncio.
