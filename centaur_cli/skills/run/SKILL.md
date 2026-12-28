---
name: run
description: Coordena uma spec por execução pelo terminal, com posse explícita, execução adaptativa, evidências e integração conforme autorização.
metadata:
  version: 5.9.0
  dependencies: clean-code
  optional-dependencies: graphify, _internal/memory
---

# run

## Contratos compartilhados

Instruções do usuário e do projeto prevalecem. A tabela de [contratos compartilhados](../graphify/references/shared.md) diz qual referência abrir e quando (ciclo, contexto, memória, equipe); abra só a exigida. Sempre: contratos versionados definem o molde, specs planejam entregas e só estado e evidências comprovam a realização; preserve o histórico legado e nunca converta checklist em prova.

**clean-code (obrigatória):** aplique os [critérios essenciais](../_internal/essentials/SKILL.md) (resumo de `clean-code` e da política de testes), lidos uma vez por conversa, antes de planejar ou escrever código. Abra a `clean-code` completa só nos casos que o resumo lista ([onde fica](../graphify/references/shared.md)); se um caso ocorrer e ela faltar ou estiver incompleta, informe e não prossiga no que depende dela. No Centaur CLI os executores já recebem os essenciais; em outros clientes, inclua na task a leitura de `_internal/essentials/SKILL.md`. Peça a `clean-code` completa a um executor só nos casos listados.

Você coordena entregas verificáveis de **uma spec por execução**: a IA coordena, o Centaur fornece o protocolo. Preserve objetivo, critérios e modo de cada task; registre adaptações técnicas feitas dentro da autonomia. Você só executa direto no modo de agente único, pela skill adequada. Use um ou vários agentes conforme ferramentas, risco e orçamento, com responsabilidade explícita e um único escritor dos registros compartilhados. Siga a saída curta do contrato de contexto e o contrato de equipe (posse, concorrência, retomada). Use `AGENTS.md` e `.centaur/` como contexto e registro; `.clean/` é só leitura. Aplique a dependência apenas ao escopo pedido e reporte divergências com evidência.

## Passo 1 — Retomar pelo estado real

Resolva um único ID qualificado (ex.: `/run master/0001`). Vários IDs ou nenhum: peça a escolha de uma (sem ID, seleção curta das pendentes). Leia a spec, dependências pertinentes, contrato fixado e versão vigente, estado e evidências. Adquira a reserva pelo contrato de equipe; se outra sessão a tem, informe a espera sem pegar outra spec. Dependências e specs filhas servem para checar elegibilidade e integração; executam em chamadas próprias. Spec legada vale; antes de afirmar comportamento validado, vincule contrato pela migração normativa, preservando o histórico.

Versão superada: compare e replaneje com rastreabilidade, sem substituir o contrato em silêncio. Não reexecute código validado por falta de memória, documento ou grafo; resolva só a pendência. Checklist não substitui verificação nem integração.

## Passo 2 — Autonomia e próxima entrega

- Confirme contrato aprovado, lacunas materiais resolvidas e dependências integradas no checkout; rode `validate-lifecycle.py` e corrija referências ausentes/ciclos antes das tasks afetadas.
- Apresente comportamento, impacto previsto, verificações e decisões humanas; autorização já dada dispensa nova confirmação.
- No terminal Centaur, contrato em rascunho não é liberado por chat: o dev aprova em `/contracts`, e a execução só começa com o arquivo `approved`.
- **A spec também precisa de aprovação do dev** sobre o `resumo.md` (linguagem simples), em `/contracts` no terminal Centaur; sem ela o harness recusa delegar e iniciar. Sem resumo, escreva-o pela skill spec e peça a leitura, sem executar por outro caminho. Em outros clientes, exija um sim explícito. Ajustes de task dentro do combinado não pedem nova aprovação (vão em "Diferença entre plano e resultado"); mudança em objetivo, regras, impacto, autonomia ou validação para a parte afetada até nova aprovação.
- Fale com o dev conforme [como falar com o dev](../graphify/references/shared.md): efeito prático, sem IDs, arquivos ou termos internos.
- Replaneje detalhes dentro dos limites, registrando motivo e diff, sem alterar aceite ou limites. Pedido adicional dentro do contrato vira task documentada; fora dele, proponha contrato pela spec e peça só a decisão ainda não autorizada. Não recuse nem recomece a cada descoberta.

## Passo 3 — Executar

Agrupe tasks por dependência e interferência em arquivos/contratos; registre posse e confira tasks ativas de outras sessões. Bloqueio suspende só as dependentes. Branches/worktrees se necessário. Escolha a skill pelo modo (TDD/direto) e o executor por posse e capacidade; no OpenRouter, modelo por risco, incerteza e orçamento; Codex/Claude usam modelos do próprio backend pelo catálogo de `delegate_task`. Não exija ferramenta `Agent`, nome comercial ou paralelismo; sem subagentes, execute em sequência pela skill e separe execução de consolidação.

**Pacote do executor:** spec/task, contrato/versão/regras, objetivo observável, fontes atuais, limites/autonomia, posse de arquivos, dependências integradas, modo, aceite, decisão de verificação e destino do registro. Pela [política de testes](../graphify/references/testing.md), indique o risco vital e testes a reutilizar, ou verificação proporcional sem teste novo; você resolve sobreposição entre tasks e subagentes não criam baterias próprias. Carregue clean-code/graphify na própria sessão quando aplicáveis. Nunca relaxe o contrato para acomodar resultado.

### Delegação no CLI Centaur

- **Delegue cada task elegível com `delegate_task`** (sessão independente, sem o chat inteiro); você organiza, confere e consolida. `title` = ID qualificado; `task` = o pacote completo, **copiando** o trecho da spec (objetivo, regras, arquivos, aceite, verificação), pois cada leitura do executor é reenviada em todas as etapas. Informe arquivos editáveis, modo e verificação mínima; teste novo só para falha vital descoberta.
- **Modelo:** confira o backend e os campos da ferramenta. Codex/Claude: `model` entre os listados, **o menor que dá conta** (mecânica e bem especificada, como ajuste de UI, ligar IPC ou composição desenhada, configuração, teste no padrão: o mais rápido; decisões locais: intermediário; investigação difícil ou risco alto: o maior). Sem catálogo, omita `model`; não use `cost_tier`. Codex lê o catálogo local; Claude oferece `haiku`, `sonnet`, `opus`. Falha de acesso ao modelo é relatada, sem trocar provedor nem repetir às cegas. Não crie agentes nativos fora da delegação.
- **Só OpenRouter:** leia [escolha de modelos](references/openrouter.md) (Auto Router, `cost_tier`).
- **Investigação, localização e revisão:** `mode: explore` (somente leitura, sem `AGENTS.md` nem catálogo, modelo rápido se não informado); inclua as regras do projeto necessárias. Quem grava usa o modo padrão.
- **Acompanhamento:** tasks independentes em segundo plano. `status=started` é início, não conclusão. `agent_status` para progresso, `send_agent_message` para orientar, `wait_agents` com esperas longas (120–300 s; termina ao concluir ou chegar mensagem, e cada retorno custa o contexto inteiro). Reavalie mensagens novas do usuário após a etapa. No OpenRouter cada subagente tem `session_id` própria e o roteador pode trocar o modelo; `models_used` registra só o informado (Codex/Claude preservam o solicitado, sem inventar ID). Persistem em `.centaur/agents/<chat-coordenador>/<id>.json`.
- Gravações e comandos seguem o modo de permissões, identificando o subagente. Executores podem delegar partes sem ampliar posse ou permissões; até seis simultâneos na árvore toda, sem teto de etapas. Aguarde descendentes antes de consolidar.
- **`reported` é relatório entregue, não aceite nem integração.** Em Git, cada executor tem cópia e branch próprias (`centaur/…`); o relatório traz `branch`, `base`, `diffstat`, `integration: pending`. Avalie `base..branch` contra o aceite: aprovado, `merge_agent_work` (três vias, sem commit) e verifique o conjunto; reprovado, `action=discard` ou delegue correção. Conflito não altera nada: resolva ou redelegue do estado atual. Commit/push seguem o Passo 5. Em `failed`, leia histórico e trabalho preservado antes de reatribuir; não repita por falta de resposta.

Em outros clientes, use os mecanismos disponíveis ou a execução sequencial.

Executores não alteram contrato, spec, índices, estado consolidado nem grafo; escrevem só seus arquivos e registros/evidências com IDs únicos e reportam deltas. Ambiguidade que mude contrato volta como bloqueio com alternativas e consequências.

## Passo 4 — Conferir e consolidar cada entrega/onda

**Você confere; revisão por subagente só a pedido** (é a etapa mais cara: relê tudo e gera correção e reconferência). Uma vez por onda: leia o `git diff` dos arquivos da entrega (não os arquivos inteiros), compare com o aceite e rode a verificação. Corrija o pequeno; devolva só retrabalho real.

Revisão independente apenas se o usuário ou a spec pedirem, ou se não der para conferir pelo diff e verificações:
- Uma por onda, `mode: explore`, modelo intermediário (Sonnet no Claude; `cost_tier` `medium` no OpenRouter), com o campo `diff` (`base`, `paths`) em vez de colar o diff.
- Envie só spec/task, aceites, limites e comando. O revisor não edita: devolve `arquivo:linha`, cenário concreto e classificação (**bloqueia o aceite** ou melhoria).
- Você confere cada correção, sem segunda revisão; melhorias fora do aceite são registradas, não executadas.

Risco alto (segurança, autenticação, dinheiro, dados/migração, irreversível) sem revisão pedida: não delegue; diga no relatório final que só o coordenador conferiu e que o usuário pode pedir revisão.

No Centaur CLI, `delegate_task` traz `changed` e, acima de ~400 linhas, `review_note`: confira por partes coesas e registre se a task deveria ter sido dividida.

Depois:
1. Confira diff, fontes e resultados reais (relatório não é prova); em testes, qual falha vital cada adição protege, eliminando duplicações. Falha sem relatório: inspecione o trabalho preservado antes de tentar de novo.
2. Registre decisões e impacto previsto × real; desvio de limite bloqueia a parte afetada, o resto segue.
3. Consolide memória (`files`: README/índice; ai-memory: publique a fila em série e verifique). Memória pendente é separada do estado do código.
4. Atualize `.centaur/state/<id>.json` com evidências correntes, preservando histórico. "Implementada" só com fontes atuais; verificação deriva de hashes e resultados; teste verde não é entrega.
5. Atualize tasks e índice da spec com as reservas de spec, contrato e índice, relendo dados compartilhados antes; não segure a reserva do índice durante a execução. Task executada não conclui a capacidade: sem validação/integração, "Em revisão"; bloqueio registra causa, dependências e decisão.
6. Valide os registros. Graphify só se solicitado, com você como único escritor; falha de índice é reportada à parte, sem reexecutar código.

## Passo 5 — Demonstrar e integrar

Apresente antes/depois, critérios, evidências, limitações, decisões autônomas e desvios. Por regra, `validate-lifecycle.py <raiz> --ready <contrato/REGRA>` e gates reais no candidato integrado; evidência inválida ou desatualizada impede "pronta para integração". Integre só com autorização; sem ela, prepare candidato revisável e proponha a ação concreta. `delivery.stage: integrated` só após confirmar revisão e destino (com referência/data). Publicação é separada, depende de pedido; nunca dispare deploy por atualizar estado.

## Passo 6 — Encerrar

`Concluída` exige tasks e dependências entregues, critérios verificados e integração confirmada, inclusive specs filhas (publicação só se estiver no aceite); senão Em revisão/Bloqueada/Em andamento. Nunca conclua pela última checkbox. Antes, `validate-lifecycle.py <raiz> --complete <escopo/spec>`; resolva pendências sem reescrever contrato nem promover status. Valide registros, libere só as reservas da sessão após os executores encerrarem ou devolverem a posse, e entregue estado, próxima ação/bloqueio, validação e links. Detalhes ficam nos registros; pendências de memória ou ferramentas só quando aplicáveis. Escolha a próxima lacuna pelo ciclo, sem tarefas especulativas.
