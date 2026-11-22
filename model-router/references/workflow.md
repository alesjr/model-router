# Workflow e estratégia remota opcional

O workflow pertence ao núcleo gratuito da mesma skill Model Router. Valida contratos, dependências, capacidades reais do cliente, reservas e evidências. O roteador determinístico continua sendo a autoridade sobre modelo, esforço e escopo; testes e operações permanecem em `economy/low`. Uma recomendação remota seleciona somente um candidato elegível, sem criar tarefas, comandos ou permissões.

Decisions é um adicional cujo código fica em serviço privado separado. A distribuição pública inclui somente protocolo neutro, conector e fallback. Este pacote não instala nem implanta esse serviço. Ativar a opção local não concede acesso pago. Agents.ai é a plataforma de pagamento/distribuição pretendida, mas sua integração ainda depende de um contrato oficial de API/eventos; compra e assinatura não são verificadas por esta versão.

## Configuração e ativação

A política padrão inclui:

```toml
[strategy]
enabled = false
provider = "remote"
timeout_seconds = 8
minimum_confidence = 0.65
fail_mode = "fallback"
max_decisions_per_task = 12
max_retries_per_stage = 2
max_transitions = 24
```

O operador do serviço fornece origem HTTPS e token opaco. Configure `MODEL_ROUTER_SERVICE_URL` com a origem, como `https://service.example`, e `MODEL_ROUTER_SERVICE_TOKEN` em ambiente protegido. Não versione nem cole tokens em contratos ou comandos compartilhados. A origem não aceita usuário, senha, caminho além de `/`, query ou fragmento. O conector acrescenta `/v1/recommendations`; também aceita `endpoint` explícito na tabela `strategy`. A credencial do provedor upstream permanece exclusivamente no servidor; não é necessária ao núcleo gratuito.

`--strategy` e `--no-strategy` sobrepõem somente ativação do workflow. `--decisions` e `--no-decisions` continuam aliases. Políticas antigas contendo apenas as três tabelas de roteamento funcionam. `[decisions]` é aceito como configuração legada; seu campo `model` é um hint obsoleto ignorado e nunca altera modelo de trabalhador. As tabelas `strategy` e `decisions` simultâneas são recusadas.

`route` e `run --task` permanecem sem chamadas à estratégia, mesmo com configuração habilitada. Workflow desabilitado usa seleção determinística e conserva estado operacional. `--dry-run` não usa rede, não inicia trabalhadores, não grava estado nem telemetria. Credenciais ausentes ou falha no serviço resultam em fallback gratuito; não representam liberação do serviço privado.

## Contrato e privacidade

Copie [workflow.json](workflow.json) e adapte somente ao trabalho autorizado. O objetivo é um resumo explicitamente aprovado para envio externo; não inclua instruções, arquivos, logs, caminhos ou credenciais. O plano aceita até 2.000 caracteres para esse resumo, mas sanitização local transmite no máximo 1.000, remove padrões de segredo/caminhos e rejeita conteúdos inseguros. Sanitização não substitui revisão do coordenador.

O protocolo v1 transmite somente `version`, UUID `request_id`, capacidade `decisions.next_step`, contexto resumido e até 100 candidatos opacos indexados. Contexto inclui contagens de resultados, tentativas e necessidade de avaliação. Cada candidato contém apenas estágio, responsabilidade, complexidade e mecanismo. Contratos completos, prompts de trabalhadores, critérios, IDs reais de agentes, evidências brutas e credenciais não são enviados.

A resposta deve repetir versão, UUID e capacidade, selecionar candidato existente e conter somente confiança, avaliação, uso observado e custo nulo. Tipos, campos extras, números não finitos, booleanos numéricos, métricas fora de intervalo e totais inconsistentes são rejeitados. Confiança é observação do serviço, não probabilidade calibrada ou prova de aceitação. O conector usa TLS, bloqueia redirects e proxies implícitos, limita corpos a 64 KiB e realiza uma tentativa HTTP, sem retry automático.

## Seleção, despacho e evidência

O catálogo de agentes deve refletir ferramentas realmente disponíveis, incluindo seleção explícita de modelo/esforço e suporte ao contexto. Nome de papel não comprova capacidades. Candidatos são pares etapa/agente com dependências aceitas; a lista é limitada deterministicamente aos primeiros 100 pares elegíveis. Essa limitação restringe a recomendação atual e não apaga etapas do plano. Uma única opção inicial não usa rede. Falha/rejeição evidenciada de etapa não operacional pode justificar avaliação da tentativa seguinte, dentro dos limites.

Para prévia ou seleção nativa:

```sh
rtk proxy python3 model-router/scripts/router.py decide --workflow workflow.json --state workflow.sqlite3 --strategy --dry-run
rtk proxy python3 model-router/scripts/router.py decide --workflow workflow.json --state workflow.sqlite3 --strategy
```

`ready` contém contrato resolvido e `dispatch.worker_prompt` com `MODEL_ROUTER_WORKER` e escopo. O coordenador despacha **uma vez** com mecanismo, modelo, esforço e `fork_turns` declarados. `requested` registra solicitação; `verified` permanece nulo e `model_verified=false` até evidência independente. Contexto `all` exige suporte nativo compatível com modelo/esforço explícitos. Nunca execute tarefa nativa no pai ou faça fallback CLI silencioso.

Para alternativa CLI autorizada, com equivalência de acesso e permissões comprovada:

```sh
rtk proxy python3 model-router/scripts/router.py run --workflow workflow.json --state workflow.sqlite3 --cwd . --strategy --dry-run
```

Remover `--dry-run` permite uma execução real e pode consumir recursos pagos. A seleção restringe candidatos a CLI antes da reserva. Retorno continua `pending` com resultado em `execution`; retorno zero não aceita critérios nem inicia a próxima etapa. Se não houver agente CLI elegível, retorna bloqueio. Reserva nativa existente não é convertida em CLI.

Reserva e orçamento HTTP são persistidos antes da chamada externa. Repetir `decide` ou `run` com reserva pendente retorna `pending`, sem novo despacho ou consulta. Uma interrupção durante seleção deixa a reserva pendente: o coordenador deve reconciliar a evidência, sem presumir que nada foi executado. Não apague estado para contornar orçamento.

Depois de avaliar a saída contra todos os critérios, registre resultado em arquivo local:

```json
{
  "step_id": "inspect",
  "reservation": "UUID retornado pela seleção",
  "status": "accepted",
  "criteria_met": [true],
  "evidence": true,
  "tests_passed": null
}
```

```sh
rtk proxy python3 model-router/scripts/router.py outcome --workflow workflow.json --state workflow.sqlite3 --result outcome.json
```

`accepted` exige evidência e todos os critérios verdadeiros. Em `test_execution`, `tests_passed=true` significa que **o resultado esperado no contrato** foi comprovado, incluindo RED esperado; não significa necessariamente que os testes passaram. Reserva ainda em seleção não pode ser aceita como trabalho despachado. `failed` e `rejected` exigem evidência, mantêm contrato/agente e permitem somente tentativas limitadas. `authorization_blocked` persiste bloqueio local; falha de autorização do serviço, por outro lado, permite somente fallback determinístico gratuito.

Há uma tentativa inicial e até `max_retries_per_stage` adicionais por etapa. `max_transitions` limita todas as reservas; `max_decisions_per_task` limita chamadas em todo workflow. Esgotar chamadas mantém fallback sem remover limites de execução. `finish` exige todos os resultados aceitos. O SQLite vincula plano e política efetiva por digest; mudar contratos, catálogo, dependências ou limites exige novo plano autorizado e avaliação do estado anterior. Somente ativação pode variar no mesmo estado. O diretório pai precisa existir. Não versione SQLite nem logs.

## Diagnóstico e telemetria

| Código | Interpretação |
| --- | --- |
| `disabled`, `dry_run`, `unique_candidate` | Seleção local esperada, sem consulta |
| `missing_endpoint`, `missing_service_token` | Serviço não configurado; núcleo gratuito disponível |
| `authentication_failed`, `entitlement_denied` | Token ou direito recusado pelo servidor; ativação local não corrige acesso |
| `quota_exceeded`, `request_conflict` | Cota encerrada ou reserva remota pendente/conflitante; sem retry automático |
| `provider_timeout`, `transport_error`, `http_error` | Resultado remoto indisponível; orçamento pode ter sido consumido |
| `invalid_response`, `low_confidence`, `continuation_not_recommended` | Recomendação recusada localmente |
| `decision_limit` | Orçamento de consultas encerrado; limites locais continuam |
| `retry_limit`, `transition_limit`, `authorization_blocked` | Workflow bloqueado; não escalar modelo nem contornar autorização |

Telemetria permanece opt-in e usa whitelist de identificadores, estágios, resultado da recomendação, códigos estáveis, provider genérico, latência, contador e uso observado. Não inclui tokens de autenticação, payload, prompts, respostas brutas ou texto de exceções. A tabela e o campo de resumo históricos `decisions` são mantidos por compatibilidade; representam observações de estratégia separadas dos trabalhadores. Custos e modelo remoto não verificados ficam nulos. Não some uso da estratégia aos totais de trabalhadores. Chamadas interrompidas podem faltar na observação local.

`status` e `summary` consultam snapshots e não sincronizam fontes nem provam processo vivo. Use `sync`/`watch` somente quando autorizado para atualizar publicação. Resumos filtrados por sessão mantêm estratégia nula quando não há associação comprovada. Ativação não modifica coleta global.

## Distribuição

`public-manifest.json` lista arquivos permitidos e subconjunto da barra. Ambos os instaladores usam `public_package.py`, rejeitam caminhos inválidos e symlinks selecionados e incluem a licença pública existente. Arquivos desconhecidos não são copiados. A lista explícita é a fronteira do artefato; `.gitignore` não é controle de distribuição. O serviço não é outra skill, não é incluído nesses artefatos e precisa de operação privada separada.
