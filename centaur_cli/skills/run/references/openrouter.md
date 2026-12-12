# run · escolha de modelos no OpenRouter

Leia só quando o backend conectado for OpenRouter; com Codex ou Claude, vale o catálogo de `delegate_task`.

Use `model: openrouter/auto` por padrão. O [Auto Router](https://openrouter.ai/docs/guides/routing/routers/auto-router)
classifica o trabalho e seleciona modelos conforme o tipo de task, capacidade, suporte às
ferramentas e faixa de custo. Não escolha nomes comerciais fixos por familiaridade. Modelo
explícito é reservado a uma instrução do usuário ou da própria task.

Defina `cost_tier` conforme o trabalho: `low` para leitura/ajuste simples; `medium` para
implementação comum; `high` para investigação difícil ou maior risco; `xhigh`/`max` somente
quando a complexidade justificar e o limite configurado permitir. Essa é uma faixa de
roteamento, não um teto de gasto em dinheiro. O padrão do CLI permite até `high`;
`--max-subagent-tier` ajusta o máximo. Não aumente a faixa só porque existem créditos.
