---
name: spec
description: Define ou evolui contratos de comportamento, limites e autonomia; planeja entregas verticais pequenas com critérios de aceite, rastreabilidade e próximos passos.
metadata:
  version: 5.5.0
  dependencies: clean-code
  optional-dependencies: graphify, _internal/memory
---

# spec

## Base conceitual

Leia a [especificação do sistema](../graphify/references/specification.md). Registre requisitos funcionais e não funcionais em `rules`, e atores, casos de uso e modelo de dados em `specification` no contrato. Evite duplicar a definição; conecte regras a código, testes e evidências.

## Contratos compartilhados

As instruções do usuário e do projeto prevalecem. A tabela de [contratos compartilhados](../graphify/references/shared.md) diz qual referência abrir e quando (ciclo, contexto, memória, equipe); abra só a que o trabalho exigir. Valem sempre: contratos versionados definem o molde, specs planejam entregas e só estado e evidências comprovam a realização; preserve o histórico legado e nunca converta checklist em prova de comportamento.

### Dependência clean-code — obrigatória

Aplique os [critérios essenciais](../_internal/essentials/SKILL.md), resumo de `clean-code` e da política de testes, antes de planejar ou escrever código: leia-os uma vez por conversa. Abra a `clean-code` completa só nos casos que o resumo lista; a [localização por agente](../graphify/references/shared.md) está nos contratos compartilhados. Se um desses casos ocorrer e ela estiver ausente ou incompleta, informe a dependência faltante e não prossiga com o trabalho que depende dela.

Leia `references/architecture.md` da dependência para decompor responsabilidades e explicitar a direção das dependências, e registre o resultado na seção `## Arquitetura` da spec: é a parte do plano que o dev revisa e aprova. Registre no contexto técnico da spec que cada executor deve carregar `clean-code`, confirmar as fontes atuais e usar Graphify somente quando necessário. Preserve os modos TDD/direto e planeje apenas as camadas necessárias à demanda.

Você ajuda o humano a definir o molde e planeja a próxima entrega verificável. Não implemente código nesta skill.

Use `AGENTS.md` e `.centaur/` como contexto e registro; leia `.clean/` se existir, sem criá-lo nem atualizá-lo. Aplique a dependência só ao escopo pedido, sem auditoria ou limpeza geral, e reporte divergências com evidência.

Quando o pedido vier de um marco de roadmap (`.centaur/roadmaps/<id>/README.md`), leia o marco, respeite a ordem e os critérios de saída dele e registre o roadmap e o marco no campo **Solicitação original**.

## Passo 1 — Entender o sistema e a intenção

Leia AGENTS.md, workspace e os contratos pertinentes. Use busca e símbolos; consulte Graphify sob demanda e confirme fontes atuais. Separe: comportamento existente, desejo explícito, hipótese e lacuna. Leia somente o histórico necessário. Identifique o objetivo, atores, permissões, falhas relevantes, compatibilidade e limites arquiteturais. Preserve o backend e os caminhos dos escopos.

## Passo 2 — Definir ou evoluir o contrato

Use o formato e versionamento do ciclo normativo. Para uma capacidade nova, escreva `.centaur/contracts/<id>/v001.json`; para mudança em contrato aprovado, crie a próxima versão. Reutilize contratos gerais com herança fixada. Cada regra tem ID estável, descrição, aceite observável e dependências qualificadas quando necessárias.

Preencha `boundaries`, `autonomy` e `decisions` com o que importa ao produto. Apresente apenas dúvidas que alteram o comportamento, limites ou escopo e não estejam respondidas. Decisões de organização interna delegadas não exigem nova aprovação. No terminal Centaur, quem aprova é o dev, na tela `/contracts`: grave sempre `status: draft`, sem `approval` (as ferramentas recusam o contrário e não alteram versão aprovada), resolva as `decisions` abertas com ele e peça que abra `/contracts` para ler e aprovar; só siga para a execução depois que o arquivo estiver `approved`. Em outros clientes, pedido inequívoco já autoriza as regras nele expressas; registre a referência real. Escolhas novas ainda não autorizadas ficam em rascunho. Não aprovar inferências nem completar lacunas com preferências próprias.

### Dúvidas que bloqueiam a aprovação

Uma decisão aberta impede a aprovação na tela. Para cada dúvida desse tipo, pergunte com `ask_user` sem opções (`options: []`), o que abre um campo de resposta livre no chat; uma pergunta por vez, curta, com o contexto mínimo e a consequência de cada caminho na própria pergunta. Use opções só quando as alternativas forem realmente fechadas. Resposta pulada não é decisão: mantenha o item aberto.

**Ao receber a resposta, baixe a pendência na mesma edição:** registre a decisão onde ela vale (regra, aceite, limite, autonomia ou arquitetura) e **retire o item** de `decisions` no contrato, ou de `## Decisões abertas` na spec e no roadmap. Deixe na lista só o que continua sem resposta; com tudo resolvido, `decisions: []` ou `—`. Antes de pedir a aprovação, releia o documento e confira que nenhuma dúvida já respondida ficou na lista; a tela recusa aprovar enquanto houver item.

Quando houver duas alternativas de produto, mostrar consequência, recomendação e a decisão necessária. Uma decisão material aberta bloqueia somente o contrato afetado; separar capacidades independentes quando adequado. Não executar contrato não aprovado.

## Passo 3 — Comparar contrato e realização

Leia estado e evidências da versão vigente e confira código relevante. Identifique regras ausentes, parciais, sem prova ou desatualizadas; não reimplemente o que já está validado. Registre impacto previsto em módulos, dados, interfaces e compatibilidade. Arquivos são rastreabilidade técnica; progresso humano é comportamento demonstrável.

## Passo 4 — Planejar uma entrega vertical pequena

Escolha a menor capacidade demonstrável de ponta a ponta. Uma entrega pode atravessar domínio, persistência, API e interface, respeitando seus limites. Não decomponha obrigatoriamente por camada nem use número de arquivos como limiar de tamanho. Divida por risco, dependências e possibilidade de validação/integracão independente.

Use o tamanho do diff como **sinal de revisão**, não como meta: uma task que deva passar de ~400 linhas alteradas tende a ser grande demais para alguém revisar bem. Nesse caso, divida por comportamento ou registre por que não dá (código gerado, migração mecânica, renomeação em massa) e como a revisão será feita por partes.

Dentro da entrega, tasks têm responsável, posse de arquivos, dependências e modo. Aplique a [política de testes nos pontos vitais](../graphify/references/testing.md): `TDD` só para falha concreta em ponto vital ainda sem proteção suficiente e infraestrutura disponível, ou requisito explícito; `direto` nos demais casos. Cada task carrega critérios observáveis, risco vital quando houver, proteção existente a reutilizar e verificação proporcional. Não planeje teste novo por requisito, arquivo, método ou camada. Tasks técnicas internas não viram marcos humanos de conclusão.

Preserve instruções essenciais, mas permita ao executor escolher detalhes dentro da autonomia. Registre mudanças de plano e impactos reais. Mudança de contrato exige nova versão/decisão, nunca alteração silenciosa do objetivo. Paralelismo é opcional e depende de interfaces, arquivos e isolamento, não só de tasks sem dependência nominal.

## Passo 5 — Salvar a spec da entrega

Crie uma spec por entrega verificável; várias specs independentes podem ficar no mesmo escopo. Reserve cada ID por mkdir atômico conforme o contrato de equipe. Para pedidos com várias entregas, registre dependências qualificadas e interferências em arquivos, sem criar uma mestre apenas para agrupar a lista. Preserve IDs legados e use escopo qualificado. Specs continuam nos diretórios configurados, distintas dos contratos vivos.

```markdown
# [YYYY] [Comportamento entregue]

**Data:** [data real]
**Status:** Pendente
**Escopo:** [escopo]
**Responsável:** [pessoa/equipe]
**Contrato:** [id@versão]
**Regras:** [IDs estáveis]
**Spec mestre:** [ID ou —]
**Specs filhas:** [IDs ou —]
**Dependências:** [IDs ou —]
**Solicitação original:** [pedido]

## Objetivo e demonstração
[Antes/depois observável e como demonstrar a entrega]

## Impacto previsto
[Módulos, dados, interfaces, compatibilidade; limites herdados]

## Arquitetura
[Decomposição em responsabilidades e módulos, direção das dependências, fronteiras e contratos de interface, dados e persistência; alternativas descartadas e por quê. É o que o dev revisa antes de aprovar]

## Autonomia e decisões
[Referências às cláusulas e origem das autorizações; decisões já tomadas, com a resposta do dev]

## Decisões abertas
- [Só o que ainda bloqueia a aprovação; pergunte com ask_user em campo aberto e retire o item ao resolver. Sem pendências: —]

## Contexto técnico
[Fontes atuais, testes existentes, decisões, dependências clean-code/graphify]

## Tasks

### Task 01 — [Objetivo interno necessário à entrega]
**Regras:** [IDs]
**Modo:** [TDD | direto]
**Responsável:** [executor ou a atribuir]
**Arquivos:** [posse prevista e limites arquiteturais]
**Depende de:** [tasks/regras ou —]
**Verificação:** [Risco vital e proteção existente/lacuna; ou inspeção, build/demonstração adequados ao aceite]
**Instrução para o executor:**
> Spec escopo/YYYY — Task 01: [Objetivo, contrato fixado, aceite, fontes, limites, autonomia e validação. Permitir decisões técnicas internas, sem mudar o comportamento. Reportar fontes, evidências e deltas; não escrever estado compartilhado, índices ou grafo.]

## Validação e integração
[Critérios da entrega, regras para --ready, checks reais, destino e autorização de integração; publicação separada]

## Diferença entre plano e resultado
[Atualizada pelo coordenador: decisões técnicas, impacto real e desvios]

## Checklist de conclusão
- [ ] Task 01 — [Título]

## Execução
$run escopo/YYYY

## Estado
O ciclo normativo define o estado. Checkboxes não concluem a spec: exigir aceite, prova corrente e integração, inclusive das filhas. Publicação só se fizer parte do aceite.
```

Criar/atualizar `specs/index.md` apenas no escopo correspondente, sob a reserva do índice definida no contrato de equipe e sem apagar histórico. Releia o índice após adquirir a reserva para preservar specs criadas por outra sessão. Demandas entre módulos podem usar mestre e filhas com IDs e critérios de integração recíprocos, sem duplicar tasks. Não criar hierarquia de specs quando uma entrega pequena em master bastar.

### Versão em linguagem simples — obrigatória

Ao lado do README de cada spec, escreva `resumo.md`: é o que o dev lê e aprova; o README é o plano técnico usado pela IA. Escreva para quem conhece o produto e não o código, em até uma página:

```markdown
# [O que muda, em uma frase]

## O que você vai ver de diferente
[Antes e depois, do ponto de vista de quem usa]

## Como vai funcionar
[Situações concretas: "quando a pessoa faz X, acontece Y", inclusive quando dá errado]

## O que não muda
[O que fica igual e o que ficou de fora]

## Riscos e cuidados
[O que pode ser afetado, dados envolvidos, se dá para voltar atrás]

## Como conferir que ficou pronto
[Passos que o próprio dev pode fazer]
```

Siga [como falar com o dev](../graphify/references/shared.md): sem IDs de regra ou task, nomes de função, arquivo ou estado interno. O resumo não pode prometer mais nem esconder nada do plano: limite, custo, risco ou perda de dado relevante no README aparece nele em palavras comuns. Mudou o plano combinado, atualize os dois.

### Aprovação da spec — obrigatória para executar

A spec nasce `Pendente` e só pode ser executada depois que o dev aprovar o resumo. A aprovação cobre o resumo, contrato, regras, objetivo, impacto previsto, autonomia/decisões e validação/integração; mudar qualquer um deles pede nova aprovação. Divisão em tasks, checklist, status e a seção de diferenças podem evoluir na execução.

No terminal Centaur, o dev aprova na tela `/contracts`, primeiro o contrato e depois a spec. O agente não grava `spec-approval.json`. Em outros clientes, apresente o resumo na conversa e aguarde um sim explícito a ele antes de executar; registre autor, data e referência em "Autonomia e decisões".

## Passo 6 — Validar registros e entregar direção

Rodar `validate-lifecycle.py` e corrigir estrutura inválida; rascunho legítimo não é aprovação. Documentação e evidências são consultadas diretamente pelos arquivos; Graphify é usado somente sob demanda. Entregar, em linguagem simples, uma lista curta com o que cada spec criada vai mudar, seu ID, a próxima ação (ler e aprovar em `/contracts`) e somente as decisões humanas pendentes. Não reproduzir templates, contratos ou todas as tasks na conversa. O planejamento não executa nem publica a entrega.

## Fluxo de caso de uso

Quando um fluxo em `.centaur/use-cases/<id>.json` ajuda a explicar a jornada, proponha ou revise passos e conexões a partir do contrato. Descreva o fluxo em texto no terminal. Trate geração por IA como rascunho editável; não derive uma aprovação nova nem altere critérios de aceite a partir do desenho.
