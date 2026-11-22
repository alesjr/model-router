# Model Router: fronteira entre núcleo gratuito e adicionais pagos

Estado: serviço privado aprovado pelo usuário em 2026-11-06. Implementação local em andamento; publicação, implantação e cobrança automática não foram autorizadas como ações externas.

## Requisito atualizado

O núcleo do Model Router será distribuído gratuitamente. Decisions será o primeiro adicional pago, integrado à mesma skill, com implementação comercial privada. Adicionais futuros deverão depender de contratos de extensão estáveis, sem acoplar cobrança, marketplace ou SDKs ao roteador determinístico.

Esta decisão de produto substitui a premissa anterior de distribuir a implementação completa de Decisions na pasta pública `model-router/`. O trabalho anterior permanece preservado localmente, sem estar validado como entrega final. Este documento não autoriza publicação, instalação global, criação de contas, contratação de serviços ou alteração da licença atual.

## Estado encontrado

- Existem quatro módulos Decisions em desenvolvimento na árvore instalável: engine, adaptador oficial, provider OpenAI e estado persistente.
- `router.py` ganhou entradas de workflow e passou a importar Decisions ao validar a configuração opcional.
- `telemetry_core.py` passou a importar tipos e validadores de Decisions.
- `install.sh` copia a pasta `model-router/` inteira. O instalador da barra também copia scripts da skill. Ignorar arquivos no Git não os exclui dessas cópias.
- A implementação anterior ainda precisa de verificação completa. A última execução anterior registrou 94 testes legados aprovados e RED dos módulos então ausentes; isso não comprova o estado atual.

## Alternativas reais

### Serviço privado com conector público — escolhido

A skill gratuita contém contratos, validações locais e um conector pequeno. A lógica comercial de seleção e avaliação, as perguntas enviadas à OpenAI e o adaptador do provedor ficam em um serviço com código mantido em repositório privado separado. O serviço autentica o cliente e verifica autorização para cada capacidade antes de executar a operação paga.

Vantagem: a distribuição pública não entrega a implementação premium. Cancelamento e limites de uso podem ser aplicados no servidor. Custo: exige operação de serviço, definição de credenciais e política de consumo. Nada disso será apresentado como já implementado.

### Pacote local distribuído após compra

A implementação fica em repositório e artefato privados, distribuídos separadamente da skill gratuita. A skill descobre apenas extensões explicitamente instaladas e compatíveis.

Vantagem: operação local e menor necessidade de infraestrutura. Limite: compradores recebem código ou um artefato inspecionável; uma verificação local de licença pode ser removida. Essa alternativa restringe distribuição inicial, mas não mantém a implementação secreta para quem a recebe.

## Fronteiras propostas

| Componente | Responsabilidade | Distribuição |
| --- | --- | --- |
| Roteador determinístico | Resolver modelo, esforço, responsabilidade e limites de escopo | Núcleo gratuito |
| Contrato de estratégia | Descrever candidatos autorizados e receber recomendação tipada e versionada | Núcleo gratuito |
| Validação local | Validar candidatos, dependências, permissões, evidências e política de custo | Núcleo gratuito |
| Estratégia determinística | Continuar operação básica sem rede ou adicional instalado | Núcleo gratuito |
| Estado de execução | Reservas, deduplicação, tentativas e prevenção de conclusão prematura | Núcleo gratuito, sem conceitos específicos da OpenAI |
| Conector de adicional | Transportar solicitação mínima e receber recomendação; nunca executar comandos remotos | Público ou distribuído separadamente, conforme produto escolhido |
| Estratégia Decisions | Preparar perguntas, consultar endpoint oficial e interpretar respostas | Implementação comercial privada |
| Direitos de acesso | Autorizar capacidades por cliente e aplicar limites do serviço | Serviço privado, se escolhido |
| Cobrança | Receber eventos de provedor comercial e atualizar direitos de acesso | Adaptador privado separado |
| Marketplace | Distribuir a skill básica ou encaminhar aquisição/ativação | Adaptador independente; disponibilidade ainda não confirmada |

Separar apenas a chamada HTTP não basta: prompts, regras comerciais e interpretação específica da API também pertencem ao adicional. Por outro lado, decisões de segurança e custo precisam continuar locais, disponíveis mesmo quando o adicional estiver ausente.

## Contrato de extensão

A interface deve transportar uma versão de protocolo, um identificador idempotente de solicitação, contexto mínimo autorizado e candidatos já filtrados localmente. O resultado pode recomendar um candidato e incluir metadados observados. Não pode criar um novo contrato, alterar permissões, escolher qualquer modelo, enviar comandos ou declarar aceitação funcional.

O núcleo valida a resposta como dados não confiáveis e resolve o contrato selecionado novamente pela política local. O contrato público não deve usar tipos do SDK OpenAI, nomes de modelos do provedor comercial, campos de assinatura de um processador de pagamentos ou identificadores de marketplace.

O carregamento deve ser explícito, versionado e restrito a mecanismos suportados. Configuração não deve permitir importar um caminho arbitrário ou executar comandos de instalação. Adicional ausente, incompatível ou desabilitado mantém o núcleo básico operacional.

## Autoridade e acesso

O servidor autoriza a chamada comercial; o cliente autoriza a execução local. Essas verificações resolvem problemas diferentes. Uma resposta positiva do serviço não amplia o escopo do trabalhador. Um fallback local não autentica o usuário no serviço nem libera uma capacidade paga.

Flags como `enabled = true`, arquivos `.license` ou código ofuscado não devem ser descritos como garantia de sigilo. Um usuário pode modificar o núcleo local ou escrever sua própria estratégia; isso não lhe concede acesso ao serviço privado.

Credenciais OpenAI, caso pertencentes ao operador do serviço, permanecem exclusivamente no servidor. A escolha entre chave do operador e chave fornecida pelo cliente continua pendente. Nenhuma chave será persistida em arquivos versionados ou enviada à telemetria.

## Distribuição e desenvolvimento

O código comercial deve ficar fora da árvore pública e dos artefatos gratuitos. Um diretório ignorado no mesmo repositório pode ajudar durante experimentos, mas não representa controle de acesso e não será tratado como solução final de privacidade.

Instaladores precisam usar um manifesto explícito dos arquivos públicos e ter testes que detectem inclusão acidental de módulos comerciais, exemplos privados, credenciais e artefatos locais. O instalador da skill e o bundle da barra precisam aplicar a mesma fronteira.

O desenvolvimento pode usar implementação local privada e transporte falso para testes, sem habilitar acesso comercial por uma variável de produção. Um modo de desenvolvimento não pode ser aceito pelo serviço como prova de assinatura.

## Sequência de implementação após a escolha

1. Fixar fronteira pública/privada e localização do código comercial, preservando os arquivos já produzidos.
2. Escrever e executar testes separados para instalação gratuita, ausência do adicional, compatibilidade dos contratos e rejeição de recomendações inválidas.
3. Extrair a interface genérica, remover dependências de OpenAI do núcleo e desacoplar telemetria.
4. Restringir ambos os instaladores ao manifesto público e verificar o artefato instalado.
5. Conectar Decisions através da extensão privada escolhida e validar a suíte existente e a nova.
6. Definir autenticação, direitos de acesso e limites do serviço, se essa alternativa for escolhida.
7. Integrar cobrança e marketplace somente após confirmar provedor e contrato reais. Não declarar funcionalidades comerciais concluídas com mocks ou verificações locais.

## Critérios de aceitação

- A distribuição gratuita funciona sem arquivos, imports, credenciais ou rede do adicional.
- Nenhum instalador gratuito inclui implementação comercial.
- A mesma skill pode consumir extensões compatíveis sem alterar o roteador determinístico.
- Testes e operações continuam em `economy/low`; nenhum adicional amplia permissões ou escala modelos por falha.
- Ausência de assinatura não impede uso básico nem concede acesso premium.
- Telemetria usa eventos genéricos e whitelist, sem importar implementação privada.
- Limitações de sigilo do código instalado e de operação do serviço são comunicadas com precisão.
- Não há afirmação de cobrança, autenticação comercial ou integração com marketplace sem evidência de funcionamento real.

## Questões pendentes

Serviço privado foi escolhido explicitamente. Permanecem pendentes provedor de autenticação/cobrança comercial, origem exata da distribuição e política comercial do núcleo. Na primeira implementação, o serviço usa credenciais opacas e permissões mantidas pelo operador, com validade, revogação, cotas e idempotência. A chave OpenAI fica no ambiente do servidor. Isso prepara controle de acesso ao adicional; não representa uma integração de pagamento ou verificação real de compra. A licença atual permanece inalterada até uma decisão explícita.

O desenvolvimento privado fica no diretório irmão `model-router-private`, fora desta árvore pública. Esse repositório local não terá remoto criado automaticamente. Preservação inicial usa inventário de hashes antes de retirar código comercial da árvore pública; não se trata de publicação nem de garantia de acesso no sistema operacional.
