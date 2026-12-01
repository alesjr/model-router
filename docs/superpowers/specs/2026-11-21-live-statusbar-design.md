# Barra com estado atual do runtime

Este refinamento substitui a fonte histórica e a semântica de contagem da barra descrita no design de 2026-10-26. Dashboard, autorização de coleta, encaminhamento do Codex e instalação preservam seus contratos existentes. Implementação local entregue para GREEN e revisão; não representa verificação concluída.

## Fonte e escopo

`runtime_status.RuntimeStatusClient.snapshot(project, session_id=None)` conecta ao socket Unix de controle do Codex existente. O caminho é `$CODEX_HOME/app-server-control/app-server-control.sock`, com `~/.codex` como padrão. Não cria servidor, socket, banco ou processo auxiliar. O transporte usa WebSocket RFC 6455, frames de cliente mascarados, handshake validado, tratamento de ping/close e prazo total por consulta.

Somente `initialize`, `initialized`, `thread/list` e `thread/read` são permitidos. A inicialização habilita `experimentalApi` apenas para essa conexão. Listagens usam `useStateDbOnly:true`, todos os provedores e paginação completa; leituras usam `includeTurns:false`. Não há comandos de configuração, assinatura, início, retomada, fork ou execução de turnos. `thread/loaded/list` não é suportado no runtime observado e não é utilizado.

Sem ID explícito, a seleção enumera raízes `cli`, `vscode`, `exec` e `appServer` do projeto e consulta seus descendentes com `ancestorThreadId`. Isso inclui filhos em outro diretório, raízes ociosas com filhos ativos e múltiplas sessões do mesmo projeto. Cada ID entra uma vez. Metadados atuais prevalecem sobre modelo de resumo; parentesco precisa formar uma árvore verificável, sem ciclos ou conflitos. Resumos `notLoaded` com parentesco suficiente dispensam leitura adicional; candidatos carregados são relidos para obter modelo e estado atuais.

`resolve_status_scope(argv, env)` aceita `CODEX_SESSION_ID` como UUID canônico ou um `resume UUID` inequívoco. Não escolhe sessão pela idade, arquivos abertos ou picker. Um ID explícito limita a consulta àquela thread e seus descendentes. O JSON mantém `scope.kind`, `scope.id` e `scope.project` para tornar essa seleção verificável.

## Contagem e apresentação

Somente estado runtime `active` entra nos totais atuais, incluindo o coordenador. Flags `waitingOnApproval` e `waitingOnUserInput` separam `aguardando` de `Rodando`. `idle`, `notLoaded` e `systemError` não contam; o último permanece visível no JSON, incluindo o total `system_errors`. Estado desconhecido ou malformado, árvore incompleta, desconexão, erro de API, prazo excedido ou paginação truncada deixam o snapshot indisponível. Não há fallback para históricos, modelo solicitado ou nome de provedor.

Modelos são agrupados pelas versões reportadas das threads ativas, inclusive as que aguardam; `model_verified` continua falso. Modelo ausente aparece explicitamente. A contagem vem primeiro; largura é medida no cliente tmux. Layout compacto pode remover somente o prefixo redundante `gpt-`; versões distintas continuam separadas e grupos omitidos têm indicador. Caracteres de controle e introdução de formato tmux são removidos. O tema neutro escuro afeta somente o servidor tmux privado, iniciado com `-f /dev/null`.

`codex-status status --project PATH [--session UUID] [--json]` oferece a mesma consulta atual sem iniciar Codex. Respeita opt-in/vetos, retorna 1 quando indisponível e não sincroniza logs. `telemetry.py status` continua consultando o snapshot histórico, com sua própria informação de frescor.

## Ciclo de vida e limites

A thread de runtime consulta aproximadamente a cada segundo, com prazo de dois segundos por snapshot. A coleta histórica roda separadamente, aproximadamente a cada dois segundos; lentidão ou falha da sincronização não substitui o estado atual. Ambos os ciclos verificam autorização, e o resultado de uma consulta em andamento é descartado se houver revogação antes da publicação. Com monitoramento desativado não se inicia consulta ao socket.

Os limites atuais são 100 páginas, 10 mil registros, 128 níveis de parentesco, dois MiB por mensagem e 16 MiB recebidos por conexão. Exceder limite significa indisponibilidade, sem declarar cobertura completa. Os únicos dados expostos são metadados tipados de estado/identidade/modelo e motivos estáveis de falha. Mensagens de erro do servidor e conteúdo de conversas não são persistidos ou exibidos.

O snapshot representa leituras sequenciais de um runtime mutável, não uma transação atômica. Mudanças entre listagem e leitura podem produzir indisponibilidade temporária; o ciclo seguinte consulta novamente. Um zero exige sucesso de toda a seleção.

No histórico, apenas observações não terminais antigas viram `stale`. Conclusões `completed` e `failed` permanecem terminais. Essa correção não transforma logs em comprovação de processo vivo.

O novo módulo acompanha os manifests da skill e do bundle da barra. Atualizar arquivos não recarrega o Python de um launcher aberto: a próxima sessão carrega a nova versão. Não se encerra uma tarefa em execução nem se altera configuração global para aplicar a correção. Verificação e atualização gerenciada têm contratos separados no [plano](../plans/2026-11-21-live-statusbar.md).
