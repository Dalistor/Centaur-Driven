---
name: tdd
description: Implementa uma mudança guiada por testes (red-green-refactor), com ciclos mínimos, reaproveitamento e manutenção dos testes existentes e registro no backend de memória configurado. Use para falhas concretas em pontos vitais ainda sem proteção suficiente, ou por pedido explícito.
metadata:
  version: 5.4.0
  dependencies: clean-code
  optional-dependencies: graphify, _internal/memory
---

# tdd

## Contratos compartilhados

Instruções do usuário e do projeto prevalecem. A tabela de [contratos compartilhados](../graphify/references/shared.md) diz qual referência abrir e quando (ciclo, contexto, memória, equipe); abra só a exigida. Sempre: contratos versionados definem o molde, specs planejam entregas e só estado e evidências comprovam a realização; preserve o histórico legado e nunca converta checklist em prova.

**clean-code (obrigatória):** aplique os [critérios essenciais](../_internal/essentials/SKILL.md) (resumo de `clean-code` e da política de testes), lidos uma vez por conversa, antes de planejar ou escrever código. Abra a `clean-code` completa só nos casos que o resumo lista ([onde fica](../graphify/references/shared.md)); se um caso ocorrer e ela faltar ou estiver incompleta, informe e não prossiga no que depende dela. Leia também `references/session-protocol.md` e `references/tests.md` dela. Responsabilidade, localização e dependências no GREEN; clareza no REFACTOR.

Use `AGENTS.md` e `.centaur/` como contexto e registro; `.clean/` é só leitura. Aplique a dependência apenas ao escopo pedido, sem auditoria geral, e reporte divergências com evidência.

## Princípio

Leia a [política de testes](../graphify/references/testing.md). Sem falha concreta em ponto vital sem proteção suficiente, use `implement`, salvo pedido explícito de TDD. Comece pela menor lacuna vital e mantenha a suíte coerente com o contrato atual. Quantidade de testes e cobertura não são metas. Referência de processo (não é dependência): [TDD do Superpowers](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md), adaptado para reaproveitar proteção em vez de acumular casos.

**Escopo:** invariantes essenciais, validações e cálculos críticos ou regressões de alto impacto. Demandas grandes: `spec` + `run`. Estrutura, UI/estilo, configuração e fiação trivial: `implement`. Não crie infraestrutura de testes sem autorização do pedido.

## Regras do ciclo

- O comportamento vital escolhido precisa de evidência RED antes da mudança de produção (um teste existente que reproduz o problema serve); os demais comportamentos não exigem testes.
- Refatoração que preserva comportamento usa os testes existentes antes e depois; não quebre código para fabricar RED nem apague trabalho que não nasceu por TDD.
- Cada caso novo protege uma falha concreta ainda descoberta (explique qual); nada de teste por método, arquivo, camada ou item de checklist.
- Teste o contrato observado pelo consumidor; mudança interna não deveria obrigar a reescrever a suíte.
- Falha exige diagnóstico: mudar a expectativa é correto se o requisito mudou, nunca para esconder defeito.
- Reporte só execuções observadas; um teste isolado não é suíte verde.

## Vínculo ao contrato

- Antes de editar, identifique contrato/versão/regras, limites herdados e autorização. Mudança pequena pode reusar contrato; sem um pertinente, registre o molde mínimo pela spec (pedido inequívoco autoriza). Em legado, preserve o histórico; não infira evidência nem estado de checklists antigos.
- Uma entrega por comportamento, atravessando camadas dentro da arquitetura e do escopo; decida detalhes técnicos dentro de `autonomy`. Mudar regra, permissão, compatibilidade ou limite exige decisão/nova versão; nunca ajuste contrato ou teste para encobrir divergência.
- Após validar, registre fontes (caminho:linha) e evidências conforme o ciclo, incluindo produção, testes e configuração. Separe implementação, verificação e entrega; sem prova, "não verificada"; execução local não marca integração nem publicação.
- Modo direto: atualize estado e evidências. Modo spec: evidência individual imutável e delta de estado no relatório; só o coordenador consolida `.centaur/state/`, specs e índices. Antes de integrar, gate `--ready` por regra e checks reais. Sem Graphify, estado e evidência continuam obrigatórios.

## Passo 1 — Contexto e modo spec

Leia `AGENTS.md`, siga os contratos de contexto, memória e equipe e consulte só o pertinente. Falta contexto indispensável: informe; projeto sem documentação: indique `start-project`.

Pedido `Spec <escopo/id> — Task NN` (ou referência a task): leia a spec inteira e preserve os critérios; não edite spec, checklist nem índices (o coordenador consolida). Critérios não são uma quantidade de testes. Em `files`, crie o índice de implementações só se necessário; em ai-memory, use o destino e a fila do contrato, sem `implements/`.

## Passo 2 — Suíte atual

Identifique framework, comando por arquivo/teste, suíte e gates (manifestos e CI); cobertura só se exigida ou útil para uma lacuna. Leia testes e fixtures afetados e rode a seleção relevante antes de editar. Não introduza um segundo padrão. Sem infraestrutura, use `implement` se o pedido não incluir configurá-la; em modo spec que exija TDD sem permitir criá-la, bloqueie pelo Passo 5.

## Passo 3 — Mudança observável

Descreva o que passa a valer e o que deve continuar. Classifique cada critério de aceite: já coberto, precisa atualizar ou lacuna real (critério ≠ teste novo). Comece por um exemplo representativo ou pela reprodução do bug; acrescente casos só se distinguirem outra decisão da regra, um limite relevante ou risco desprotegido. Dinheiro, autorização e integridade pedem os modos de falha reais, não toda combinação de vazio/nulo/erro/borda. Teste no nível mais próximo da regra que dê confiança; integração quando o defeito depende da ligação entre componentes; não repita a regra em vários níveis sem risco diferente. Parametrize quando melhorar a leitura, sem matriz enorme.

## Passo 4 — Testes afetados

| Situação comprovada | Ação |
|---|---|
| Regra válida e o teste a protege | Preserve; falha após a edição é candidata a regressão. |
| Pedido altera a regra | Atualize nome, dados e expectativa; rode contra a implementação anterior (RED). Preserve o que não mudou. |
| Dois casos protegem a mesma falha nas mesmas condições | Consolide se nenhum risco se perder. |
| Depende de detalhes internos | Reescreva pelo efeito observável, mantendo a proteção. |
| Funcionalidade removida pelo pedido | Remova o caso; teste a ausência só se for parte do contrato. |
| Falha de motivo incerto ou intermitente | Investigue; nada de skip, delete ou atualizar snapshot como solução. |

Idade ou incompatibilidade com o código não provam obsolescência; a evidência vem do requisito e do contrato. Compatibilidade que deve continuar fica protegida. Só na área afetada, registrando o motivo de remoções e substituições; sem limpeza geral.

## Passo 5 — Lacunas reais

Pergunte só se a resposta mudar o contrato e não estiver no pedido, fontes ou spec. Sem ambiguidade e autorizado, informe o primeiro comportamento e prossiga, sem pedir aprovação de bateria.

<!-- Mantenha sincronizado com implement, Passo 4 -->
**[modo spec]** Preserve critérios e escopo; escolha a organização dos testes sem mudar requisitos. Conflito entre spec, contrato e código que impeça: reporte bloqueio e o que destrava. Em ai-memory, grave na fila individual; em `files`, reserve o ID (Passo 12) e salve README mínimo (data, status Bloqueado, spec/task, motivo). Não altere spec nem índices; não publique direto na wiki.

## Passo 6 — Próximo ciclo

Menor lacuna aberta, respeitando dependências reais. Sem ciclos por camada nem bateria antecipada; um ciclo pode só atualizar um teste. Se a proteção existente basta, reutilize-a, corrija e valide. O restante de baixo impacto segue `implement`.

## Passo 7 — RED observado

Releia os trechos que vai tocar. Escreva ou atualize o teste e rode a seleção mínima: a falha deve vir da diferença entre o contrato desejado e o código atual (corrija antes erros de sintaxe, import e setup; API inexistente que a mudança criará vale, se identificada). Se já passar, investigue (comportamento existente, duplicação ou asserção fraca); não force vermelho. Teste de caracterização pode ficar, mas não é prova RED.

## Passo 8 — GREEN mínimo

Implemente só o necessário, respeitando arquitetura e convenções; rode o caso e os testes afetados. Falhas: classifique pelo Passo 4; não ajuste expectativas em massa.

## Passo 9 — REFACTOR

Com verde, simplifique código e testes tocados (nomes do domínio, responsabilidades claras, helpers só contra repetição real) e reexecute; em regressão, corrija ou desfaça só a própria edição. Qualidade ([referência](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/writing-good-tests.md)):

- Verifique resultados e efeitos reais; isole só o externo ou não determinístico, sem mockar a regra em teste.
- Valores esperados independentes da implementação (não o mesmo cálculo nos dois lados).
- Asserções de chamada só quando são contrato de integração.
- Evite snapshots amplos, comparação de texto-fonte e teste de constante; texto exato vale se for requisito.
- Várias asserções podem provar um resultado; não teste o framework.

Consolide redundâncias e atualize fixtures; não remova proteção para reduzir contagem; sem meta de quantidade ou duração.

## Passo 10 — Outro ciclo?

Só se restar risco vital sem proteção ou requisito explícito de testes. Não complete listas genéricas nem persiga cobertura.

## Passo 11 — Verificar a entrega

1. Testes relacionados e gates exigidos. Suíte completa quando projeto/CI ou impacto transversal exigirem; em monorepo, o escopo documentado mais consumidores de contratos compartilhados.
2. Lint/type-check e build quando exigidos ou pertinentes. Reporte comandos, resultados e o que ficou sem verificar; falhas preexistentes separadas das regressões.
3. Revise o diff dos testes: regra antiga deixou de ser exigida? Remoção perdeu cenário válido? Fixtures e snapshots refletem o contrato? Sem atualização em massa não examinada.
4. Cobertura é pista, ou gate se o projeto já exigir; não crie meta nem reduza gates.
5. Tela, fluxo ou saída visível: execute e confira pela [referência compartilhada](../graphify/references/shared.md); sem como, "parte visual não verificada".
6. Confirme que nada extrapolou o pedido; sem os checks necessários, não apresente como validada.

## Passo 12 — Número da implementação

**ai-memory:** use o UUID e o caminho do contrato de memória, sem pasta nem `status.md` (informe a referência da página). Em modo spec, grave a fila e reporte ao coordenador; mesmo em bloqueio, sem README local nem publicação direta.

**files:**
<!-- Mantenha este passo sincronizado com implement (Passo 9) -->
```
ls .centaur/implements/ | grep -E '^[0-9]{4}$' | sort | tail -1
```
Próximo = retorno + 1 (vazio: `0001`), sempre 4 dígitos. Reserve já com `mkdir .centaur/implements/XXXX` (sem `-p`); se existir (tasks paralelas via `/run`), incremente e repita. O número só é seu após o `mkdir` ter sucesso.

## Passo 13 — Documentar

Data por `date +%F`. O README é trilha de auditoria, não explicação do código. Em `files`, `.centaur/implements/XXXX/README.md`; em ai-memory, o mesmo conteúdo no registro do contrato.

```markdown
# [XXXX] [Título curto]

**Data:** [`date +%F`]
**Status:** [Concluído | Bloqueado, conforme validação]
**Modo:** TDD
**Spec:** [`.centaur/specs/YYYY/` — Task NN; omita se não houver]

## Solicitação
[Com as palavras do usuário]

## Contexto
[Por que era necessário]

## Critérios de aceite
[Comportamentos observáveis do Passo 3]

## Ciclos TDD
| Comportamento | Teste novo ou atualizado | RED observado | GREEN observado |
|---|---|---|---|
| [regra] | `caminho` | [comando e falha] | [comando e resultado] |

## Manutenção dos testes
[Reaproveitados, atualizados, consolidados ou removidos, motivo e proteção preservada; omita se não houver]

## O que foi feito

## Arquivos modificados
- `caminho` — [o que mudou]

## Arquivos criados
- `caminho` — [para que serve]

## Decisões técnicas
[Só o que não cabe no código: alternativas, trade-offs, estratégia de mock, o que ficou sem teste de propósito]

## Como validar
[Comando exato dos testes]

## Contrato e realização
[Contrato/versão/regras; fontes com linhas; IDs de evidências; implementação/verificação/entrega; decisões autônomas, impacto previsto × real e próximo passo]

## Resultado da validação
[Comandos e resultados reais, suíte/gates, falhas e limitações; cobertura só se medida]
```

## Passo 14 — status.md

**[modo spec]** Pule: o orquestrador escreve (subagentes paralelos se sobrescrevem). Só em `files`, acrescente na tabela de `.centaur/implements/status.md` (removendo a linha placeholder `| — | — | — | — | — |`):

```
| XXXX | [Título] | [data] | [status real] | [arquivos afetados] |
```

## Passo 15 — AGENTS.md

**[modo spec]** Só edite `AGENTS.md`, glossário ou documento compartilhado se a task os possuir; senão entregue o delta ao coordenador.

Atualize (essencial no `AGENTS.md`, detalhes em fontes vinculadas, sem duplicar) se houver: funcionalidade relevante, mudança de arquitetura, dependência importante, **infraestrutura de testes criada** (framework, comando, nomes) ou termo novo do domínio (glossário da seção "Vocabulário e Idioma do Código"; sem glossário, na própria seção enquanto curta). Correção interna não precisa.

## Passo 16 — Consolidar

Atualize documentação, estado e evidências afetados. Graphify só sob pedido explícito de indexação: siga `graphify`, registre cobertura e falhas à parte, com o coordenador como único escritor. Sem índice, código validado conclui.

## Passo 17 — Informar

Saída curta do contrato de contexto, com link do registro: o que foi feito (2–3 linhas), comportamentos validados e manutenção relevante de testes, resultado real da suíte/gates e limitações, referência da memória ou número/README, pendência material, próximo passo e Graphify (só se solicitado). O relatório abaixo vai ao coordenador, não ao humano.

**[modo spec]** Em ai-memory, use o relatório com `Registro` e `Fila` do contrato. Em `files`:

```
Spec YYYY — Task NN: [Concluída | Bloqueada]
Implementação: XXXX
Título: [o do README]
Arquivos afetados: [código, testes, documentos, incluindo o README]
Graphify: não solicitado | consultado | atualizado | pendente após solicitação explícita
Contrato/regras: [IDs e versão]
Realização: [implementação, evidências, entrega local, delta de estado]
Impacto: [previsto × real, decisões e desvios]
Próximo passo: [ação ou decisão]
Validação: [evidências RED/GREEN, suíte/gates, falhas e limitações]
Testes mantidos/atualizados/removidos: [motivos e proteção preservada]
Mapa: [caminho e resultado; bloqueada sem implementação: não aplicável]
Perspectivas afetadas: [ids de views ou nenhuma; atualização é do orquestrador]
[Se bloqueada: motivo e o que destrava]
```
