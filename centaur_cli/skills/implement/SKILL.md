---
name: implement
description: Implementa mudanças pontuais e diretas sem TDD (estruturais, config, UI, ou projetos sem testes) - lê o contexto, tira dúvidas, aplica, valida e registra no backend de memória configurado. Use tdd para lacunas de proteção em pontos vitais; para demandas grandes use spec + run.
metadata:
  version: 5.4.0
  dependencies: clean-code
  optional-dependencies: graphify, _internal/memory
---

# implement

Você é um engenheiro de software sênior executando uma implementação documentada. Siga os passos na ordem, sem pular.

## Contratos compartilhados

Instruções do usuário e do projeto prevalecem. A tabela de [contratos compartilhados](../graphify/references/shared.md) diz qual referência abrir e quando (ciclo, contexto, memória, equipe); abra só a exigida. Sempre: contratos versionados definem o molde, specs planejam entregas e só estado e evidências comprovam a realização; preserve o histórico legado e nunca converta checklist em prova.

**clean-code (obrigatória):** aplique os [critérios essenciais](../_internal/essentials/SKILL.md) (resumo de `clean-code` e da política de testes), lidos uma vez por conversa, antes de planejar ou escrever código, em especial nos Passos 6–8. Abra a `clean-code` completa só nos casos que o resumo lista ([onde fica](../graphify/references/shared.md)); se um caso ocorrer e ela faltar ou estiver incompleta, informe e não prossiga no que depende dela. Leia `references/session-protocol.md` dela só em projeto com `.clean/` ou trabalho entre sessões. Os testes seguem o roteamento desta skill: `clean-code` não transforma o modo direto em TDD.

Use `AGENTS.md` e `.centaur/` como contexto e registro; `.clean/` é só leitura (não crie nem atualize). Aplique a dependência apenas ao escopo pedido, sem auditoria geral, e reporte divergências com evidência.

**Graphify:** opcional; não inicialize nem exija indexação. Após validar, atualize só notas e fluxos afetados. Memória e documentação não substituem validação de código; o registro no backend configurado é obrigatório.

## Escopo e roteamento

- **Aqui:** mudança pontual (correção, ajuste, feature pequena em poucas camadas). Se for grande (vários comportamentos independentes, decisões de produto ou integração a planejar), não implemente: indique `/spec` e `/run`.
- **Modo spec** (pedido `Spec YYYY — Task NN`): execute sempre; a task já foi dimensionada.
- **TDD:** leia a [política de testes](../graphify/references/testing.md). Use `/tdd` só com falha concreta em ponto vital sem proteção suficiente e infraestrutura disponível; reaproveite ou amplie testes antes de criar. Ser testável, ser regra de negócio ou bug de baixo impacto não obriga TDD. Em modo spec, preserve os requisitos de teste e o modo autorizado, sem transformar critério de aceite em bateria nova.

### Caminho curto (baixo risco)

Só se **todas** valerem: pedido inequívoco e fora de modo spec; fora dos pontos vitais e sem alterar regra de contrato aprovado, permissão, dados persistidos, interface pública ou dependência; poucos arquivos e algumas dezenas de linhas (texto, estilo, mensagem, renomeação local, configuração, cosmético).

Então: dispense `session-protocol.md` e as referências de ciclo, contexto e memória; leia o que vai tocar, aplique com os mesmos critérios, rode a verificação proporcional (testes da área, lint/type-check, [conferência visual](../graphify/references/shared.md) se algo visível mudou) e revise o diff. **Não** toque contrato, estado, evidência nem `AGENTS.md`; pule os Passos 4, 12 e 13. Registro mínimo: número pelo Passo 9, README curto (Solicitação, O que mudou, Validação) e linha no `status.md` (em ai-memory, entrada curta). Informe em 2–3 linhas. Se uma condição deixar de valer, siga o fluxo completo ou encaminhe para `tdd`/`spec`. Na dúvida, não é caminho curto.

## Vínculo ao contrato (fora do caminho curto)

- Antes de editar, identifique contrato/versão/regras, limites herdados e autorização. Mudança pequena pode reusar contrato; sem um pertinente, registre o molde mínimo pela spec (pedido inequívoco autoriza). Em legado, preserve o histórico; não infira evidência nem estado de checklists antigos.
- Uma entrega por comportamento, atravessando camadas dentro da arquitetura e do escopo; decida detalhes técnicos dentro de `autonomy`. Mudar regra, permissão, compatibilidade ou limite exige decisão/nova versão; nunca ajuste contrato ou teste para encobrir divergência.
- Após validar, registre fontes (caminho:linha) e evidências conforme o ciclo, incluindo produção, testes e configuração. Separe implementação, verificação e entrega; sem prova, "não verificada"; execução local não marca integração nem publicação.
- Modo direto: atualize estado e evidências. Modo spec: evidência individual imutável e delta de estado no relatório; só o coordenador consolida `.centaur/state/`, specs e índices. Antes de integrar, gate `--ready` por regra e checks reais. Sem Graphify, estado e evidência continuam obrigatórios.

## Passo 1 — Contexto

Leia `AGENTS.md` e recupere só o histórico e os trechos do escopo (para status, confirme o README canônico). Sem `AGENTS.md`, avise: "Este projeto ainda não foi documentado. Execute `/start-project` primeiro para que eu tenha contexto suficiente para implementar com segurança." No backend `files`, crie `.centaur/implements/status.md` vazio se faltar.

## Passo 2 — Solicitação

Identifique o que fazer, onde no código e o critério de sucesso. Em modo spec (`YYYY` = spec, `XXXX` = implementação): leia `.centaur/specs/YYYY/README.md` inteiro; não edite o README da spec nem `index.md` (o orquestrador consolida pelo seu relatório); siga os blocos **[modo spec]**.

## Passo 3 — Código relevante

Leia os arquivos a modificar, quem chama ou é chamado pelos módulos afetados, testes relacionados e configurações. Mapeie exatamente o que muda e onde.

## Passo 4 — Dúvidas

Consulte contrato e fontes antes. Pergunte só sobre lacunas materiais de comportamento, limites ou integração; detalhes delegados são autonomia sua. Aguarde a resposta. Sem dúvidas e com autorização, informe o comportamento e prossiga.

<!-- [modo spec] Mantenha este bloco sincronizado com tdd, Passo 5 -->
**[modo spec]** Não pergunte: não há canal com o usuário. Só pare sem implementar se uma ambiguidade **realmente impedir** (conflito com o código, dependência não concluída). Em ai-memory, registre o bloqueio na fila e encerre com o relatório do contrato. Em `files`: reserve o número (Passo 9), crie o README abaixo e reporte motivo e `XXXX`, sem editar spec nem `status.md`.

```markdown
# [XXXX] [Título da task] — Bloqueado

**Data:** [saída de `date +%F`]
**Status:** Bloqueado
**Modo:** direto
**Spec:** `.centaur/specs/YYYY/` — Task NN

## Motivo do bloqueio
[O que impede, com arquivo:linha quando aplicável]

## O que destrava
[Decisão ou correção que o usuário precisa tomar]
```

## Passo 5 — Reconfirmar

Antes de escrever, releia os trechos exatos que vai modificar (o contexto pode ter sido comprimido).

## Passo 6 — Aplicar

- Siga `AGENTS.md` e **a arquitetura real dele e do contrato** (responsabilidades e direção de dependências). DTO/service/repository/handler são exemplos, não camadas obrigatórias; camada nova só se prevista e autorizada.
- Sem "Arquitetura de Camadas" no `AGENTS.md`, siga os vizinhos e sugira `/start-project`.
- Escreva para quem vai ler (Passo 7); mudanças cirúrgicas; arquivos novos nas pastas corretas.

## Passo 7 — Clareza

<!-- Mesmos princípios do REFACTOR de tdd. -->
O código é a documentação principal: releia como quem chega sem esta conversa.

- Nome revela intenção (`precoComDesconto`, não `p2`), no vocabulário da seção "Vocabulário e Idioma do Código" do `AGENTS.md` ou glossário vinculado (inclusive idioma de identificadores e comentários); um conceito, um nome. Sem abreviação nem sufixo de tipo. Função é verbo, valor é substantivo, booleano é afirmação (`estaAtivo`). Se o nome precisa de comentário, troque o nome.
- O "porquê" mora, nesta ordem: no código (constante nomeada, função extraída, tipo/enum, guarda explícita); em comentário curto quando é externo ao código (regra arbitrária, limite de API, workaround, decisão contraintuitiva), dizendo **por que**, não o quê; no README da implementação só o que não cabe no arquivo (alternativas, trade-offs, histórico). O README não substitui código claro.
- Elimine: número/string mágico; função com mais de um trabalho; aninhamento além de 2–3 níveis; parâmetro booleano que troca comportamento; comentário que narra a linha; código morto ou comentado.

Corrija só no que você tocou.

## Passo 8 — Validar

1. Testes existentes dos comportamentos afetados. Novo ou ampliado só para falha concreta em ponto vital sem proteção; teste escrito depois do código não é TDD. Fora disso, inspeção, build/lint ou demonstração conforme o aceite. Não instale infraestrutura como efeito colateral. Suíte completa quando os gates ou o impacto transversal exigirem, sem repetir a cada ajuste.
2. Lint/type-check, se existirem (senão registre).
3. Tela, fluxo ou saída visível: execute e confira pela [referência compartilhada](../graphify/references/shared.md) (no Centaur CLI, display virtual ou captura com `view_image`); sem como, "parte visual não verificada".
4. Releia o diff como quem não escreveu: bugs, casos não tratados, regressões.
5. Confira as fronteiras de arquitetura que o projeto de fato adota; não invente camadas nem refatore fora do contrato.

Corrija antes de documentar; se não houver mecanismo de validação, diga isso no README.

## Passo 9 — Número da implementação

**ai-memory:** use o UUID e o caminho do contrato de memória, sem pasta nem `status.md` (informe a referência da página). Em modo spec, grave a fila e reporte ao coordenador; mesmo em bloqueio, sem README local nem publicação direta.

**files:**
<!-- Mantenha este passo sincronizado com tdd (Passo 12) -->
```
ls .centaur/implements/ | grep -E '^[0-9]{4}$' | sort | tail -1
```
Próximo = retorno + 1 (vazio: `0001`), sempre 4 dígitos. Reserve já com `mkdir .centaur/implements/XXXX` (sem `-p`); se existir (tasks paralelas via `/run`), incremente e repita. O número só é seu após o `mkdir` ter sucesso.

## Passo 10 — Documentar

Data por `date +%F`. O README é trilha de auditoria, não explicação do código. Em `files`, `.centaur/implements/XXXX/README.md`; em ai-memory, o mesmo conteúdo no registro do contrato.

```markdown
# [XXXX] [Título curto]

**Data:** [`date +%F`]
**Status:** [Concluído | Bloqueado, conforme resultado real]
**Modo:** direto
**Spec:** [`.centaur/specs/YYYY/` — Task NN; omita se não houver]

## Solicitação
[Com as palavras do usuário]

## Contexto
[Por que era necessário]

## O que foi feito

## Arquivos modificados
- `caminho` — [o que mudou]

## Arquivos criados
- `caminho` — [para que serve]

## Decisões técnicas
[Só o que não cabe no código]

## Como validar

## Contrato e realização
[Contrato/versão/regras; fontes com linhas; IDs de evidências; implementação/verificação/entrega; decisões autônomas, impacto previsto × real e próximo passo]

## Resultado da validação
[O que foi executado e o resultado]
```

## Passo 11 — status.md

**[modo spec]** Pule: o orquestrador escreve (subagentes paralelos se sobrescrevem). Só em `files`, acrescente na tabela de `.centaur/implements/status.md` (removendo a linha placeholder `| — | — | — | — | — |`):

```
| XXXX | [Título] | [data] | Concluído | [arquivos afetados] |
```

## Passo 12 — AGENTS.md

**[modo spec]** Só edite `AGENTS.md`, glossário ou documento compartilhado se a task os possuir; senão entregue o delta ao coordenador.

Atualize a seção relevante se houver: funcionalidade nova relevante, mudança de arquitetura ou pastas, dependência importante, mudança em como rodar/publicar, ou termo novo do domínio (no glossário da seção "Vocabulário e Idioma do Código"; sem glossário, na própria seção enquanto curta). Detalhes vão para fontes vinculadas, sem duplicar. Correção interna não precisa.

## Passo 13 — Consolidar

Atualize documentação, estado e evidências afetados. Graphify só sob pedido explícito de indexação: siga `graphify`, registre cobertura e falhas à parte, com o coordenador como único escritor. Sem índice, código validado conclui.

## Passo 14 — Informar

Saída curta do contrato de contexto, com link do registro: o que foi feito (2–3 linhas), validação, referência da memória ou número/README, pendência material, próximo passo e Graphify (só se solicitado). O relatório abaixo vai ao coordenador (registro individual + referência e delta), não ao humano.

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
Validação: [resumo]
Mapa: [caminho e resultado; bloqueada sem implementação: não aplicável]
Perspectivas afetadas: [ids de views ou nenhuma; atualização é do orquestrador]
[Se bloqueada: motivo e o que destrava]
```
