---
name: goal
description: Trabalha de forma autônoma, turno após turno, até uma condição verificável ser cumprida; um avaliador independente confere ao fim de cada turno e decide se continua, como o /goal do Claude Code.
metadata:
  version: 1.1.0
  optional-dependencies: clean-code, _internal/memory
---

# goal

## Como a meta funciona no Centaur

O usuário define a meta com `/goal <condição>` (ou `$goal <condição>`). O terminal grava a condição no chat e envia esta skill com ela. A partir daí:

1. Você trabalha normalmente, com as ferramentas e permissões de sempre.
2. Quando você encerra um turno, um **avaliador independente** (uma chamada sem ferramentas ao mesmo backend) lê a condição e o fim da conversa e decide: `met` (cumprida), `continue` (falta trabalho), `blocked` (precisa do usuário) ou `impossible`.
3. Em `continue`, o harness devolve a você o motivo do avaliador como orientação e o turno segue, sem o usuário precisar escrever. Em `met` ou `impossible`, a meta é encerrada. Em `blocked`, ela espera a próxima mensagem do usuário ou o relatório de um subagente que ainda estava pendente.
4. A meta para sozinha no limite de turnos (`CENTAUR_GOAL_TURNS`, padrão 20) e pode ser retomada com `/goal resume`. `/goal` mostra o estado, `/goal clear` encerra e Ctrl+C interrompe o turno atual.
5. Com subagentes em execução, o harness espera antes de chamar o avaliador, sem gastar turnos: os relatórios de sucesso chegam juntos a você; falha, bloqueio, recado ou mensagem do usuário chegam na hora.

Quem declara a meta cumprida é o avaliador, não você. Dizer "terminei" não encerra nada: ele exige evidência concreta na conversa.

## Ao receber a meta

1. **Confira se a condição é verificável.** Ela precisa de um teste objetivo: comando que passa, saída esperada, arquivo com certo conteúdo, comportamento demonstrável. Se estiver vaga ("melhorar o código") ou depender de uma decisão que só o usuário tem, pergunte com `ask_user` em campo aberto (`options: []`) como verificar, antes de gastar turnos. Se for impossível como escrita, diga por quê e proponha uma condição cumprível.
2. **Planeje curto.** Leia o necessário, identifique a verificação final e os passos até ela. Em tarefas longas, use `update_plan`/`report_progress`.
3. **Respeite o fluxo Centaur.** A meta não dispensa contrato e spec aprovados: se ela pede uma capacidade nova com contrato ou spec em rascunho, o próximo passo é a aprovação do dev em `/contracts`, e isso é `blocked`, não motivo para contornar. Não aprove nada por conta própria, não relaxe testes ou critérios para "cumprir" a condição e não apague a verificação que a comprova.

## A cada turno

- Avance um passo verificável por vez e **rode a verificação** que mostra o progresso. Ela fica na conversa e é o que o avaliador lê.
- Antes de encerrar o turno, rode a verificação final ou a mais próxima dela, e termine com uma frase sobre o estado: o que já está comprovado e o que falta.
- Ao receber `[Meta ainda não cumprida]`, trate o motivo do avaliador como a orientação do próximo passo. Se ele apontar algo que você julga já cumprido, mostre a evidência em vez de repetir o trabalho.
- Ao delegar, peça no contrato da task a verificação e a saída que a comprova. Pode encerrar o turno enquanto os subagentes trabalham; não consulte `agent_status` em ciclo. O avaliador recebe os relatórios identificados como `subagente` e o estado de cada um: confira o relatório, integre a branch com `merge_agent_work` e rode a verificação no conjunto integrado.
- Ao travar no mesmo erro por dois turnos, mude de abordagem ou investigue a causa; repetir a mesma tentativa só gasta turnos.
- Se precisar do usuário (credencial, decisão de produto, aprovação, correção externa), pergunte com `ask_user` e explique em uma frase o que falta.

## Ao terminar

Com `[Meta atingida]`, resuma em poucas linhas o que mudou, a evidência que comprova a condição e o que ficou fora. Com `[Meta pausada]` ou `[Meta encerrada]`, diga o que falta ou o que impede, e o que mudaria a condição.
