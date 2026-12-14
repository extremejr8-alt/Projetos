# Investigação de desconexões Sunshine/Moonlight

Links: [[HOME]] · [[00_CORE/CURRENT-STATE]] · [[04_OPERATIONS/ENVIRONMENT-INVENTORY]] · [[02_ARCHITECTURE/STREAMING-INTEGRATION]] · [[04_OPERATIONS/CHANGELOG]]

**Data:** 2026-11-12 (auditoria administrativa read-only)  
**Escopo:** diagnóstico somente de leitura. Nenhuma regra/perfil/firewall/rede/driver/registro/BIOS foi alterado; nenhuma regra criada ou porta exposta à internet.

## 1. Resumo executivo

A evidência mais direta é uma sequência intensa de falhas `WSASendMsg() failed: 10022` no `sunshine.log`, ocorrendo em 2026-11-11 às 21:10:25.127–21:10:25.207, com intervalos de aproximadamente 10 ms. O trecho disponível mostra sessão iniciada em 21:08:55.785 e `CLIENT DISCONNECTED` em 21:09:30.270; mensagens `WSASendMsg() failed: 10022` ocorrem desde 21:08:56.481 e novamente às 21:10:24–21:10:25. O pedido de desktop da captura, por sua vez, foi relatado sem horário, portanto sua relação temporal com esta sessão permanece desconhecida. O log mostra inicialização do Sunshine e criação de codificadores H.264/HEVC; falhas de AV1 durante enumeração estão explicitamente no contexto de teste e não provam falha da sessão.

**Hipótese principal para desconexões em sessão:** falha de envio/estado de socket e/ou transporte, confiança **baixa a moderada**. Nova evidência separada aponta para erro de inicialização do app Desktop (`error 0`) com indicação do Moonlight para TCP 47984/47989; Sunsh­ine estava escutando nessas duas portas no momento da coleta, processo PID 732. Isso não exclui bloqueio por regra/perfil/firewall e não prova que captura e falhas de streaming sejam o mesmo evento. A interface Wi-Fi estava classificada como **Public**; Windows Defender constava no Security Center. Regras concretas e software de segurança bloqueador não puderam ser determinados sem acesso administrativo ou logs específicos. Confiança de causa comum: **baixa**; podem coexistir falha de lançamento do Desktop e problema de streaming. O erro Winsock 10022 sozinho não identifica a causa inicial. Há evento WER separado (`ntdll.dll`, `0xc0000005`) sem correlação temporal.

## 2. Ambiente analisado

- Host: Windows 10 Pro 22H2, build 19045; Core i3-10100F; NVIDIA GeForce RTX 3050 6 GB; RAM 16 GiB. Fonte: [[04_OPERATIONS/ENVIRONMENT-INVENTORY]].
- Adaptador ativo reportado no inventário: Realtek 8811CU Wireless LAN 802.11ac USB NIC; link então reportado 90 Mbps. Registro anterior da conversa citava 390 Mbps/88%/canal 40, divergindo do inventário mais recente; não tratar esses valores como condição atual confirmada.
- Ethernet Realtek PCIe GbE estava desconectada no inventário.
- Sunshine 2026.914.233613, commit `63d35f702ee9e362e43263742981836ec0710384`, em `D:\Programas\Sunshine\config\sunshine.log`.
- Log observado: 2026-11-11 21:07:18–21:10:25 (horário local conforme log).
- Sessão relatada: Moonlight Android, jogo Ghost Recon Wildlands; alerta “slow connection”, seguido de “Connection Terminated — Error Code: -1”. Modelo/versão exatos do Android/Moonlight e parâmetros da sessão não disponíveis.
- Nova captura relatada: “Falha ao iniciar Desktop (error 0)” e recomendação de verificar TCP 47984/47989.
- Consulta local read-only: TCP 47984 e 47989 estavam em LISTEN em `0.0.0.0`, ambos pertencentes ao processo 732. É um retrato pontual da máquina, não teste de conexão a partir do Android.
- Perfil Wi-Fi atual consultado como `Public`. Perfis Windows Defender Firewall Domain, Private e Public aparecem habilitados; ações inbound reportadas `NotConfigured` (resultado isolado não determina política efetiva).
- Auditoria administrativa read-only (2026-11-12): duas regras inbound `Sunshine`, ambas Enabled=True, Action=Allow, Profile=Any, policy source Local/PersistentStore; uma TCP e outra UDP, LocalPort/RemotePort=Any, LocalAddress/RemoteAddress=Any. Campo Program vazio. São regras amplas por protocolo, não regras específicas para 47984/47989; saída não mostrou regra restrita a essas portas.
- Perfis efetivos Domain/Private/Public: Firewall ligado; DefaultInboundAction=Block; DefaultOutboundAction=Allow; AllowInboundRules=True; AllowLocalFirewallRules=True. A regra Sunshine Allow/Profile Any pode permitir conexões inbound correspondentes inclusive no perfil Public, mas isso não comprova o caminho completo nem a autorização efetiva no socket.
- `gpresult /scope computer /r`: estação autônoma, domínio local, nenhum GPO aplicado; política local consta filtrada/vazia. `netsh advfirewall` exibe `LocalFirewallRules: N/D (apenas repositório GPO)`, divergente do ActiveStore que identifica as regras Sunshine como Local/PersistentStore; registrar divergência, não inferir GPO prevalente.
- Log de bloqueios: LogBlocked/LogDroppedConnections desabilitado nos três perfis. Não há evidência de logging habilitado para o período. Arquivo `pfirewall.log` não apresentou dados na consulta; não foi ativado logging.
- Teste TCP local em 127.0.0.1:47984 e :47989 retornou `TcpTestSucceeded=True`. Prova somente conexão loopback ao listener local; não prova alcance pela LAN, tráfego aceito pelo Firewall de interface Wi-Fi, conexão Android ou sucesso de iniciar Desktop.
- Consulta inicial de regras foi negada com Windows System Error 5; depois houve coleta elevada somente para leitura. Windows Security Center lista Windows Defender como antivírus; não prova bloqueio nem ausência de produtos/filtros terceiros.
- `apps.json` contém a entrada Desktop; isso confirma configuração da entrada, não sucesso de lançamento via cliente.

## 3. Linha do tempo

| Horário | Evidência | Interpretação |
|---|---|---|
| 21:07:18 | Sunshine registra versão e inicia. | Processo inicializa. |
| 21:07:43–21:07:50 | Enumera codificadores; cria H.264/HEVC NVENC. | Codificação disponível durante enumeração. |
| 21:08:49 | AV1 não suportado pela GPU; `NV_ENC_ERR_DEVICE_NOT_EXIST` em chamada de unregister. | O log enquadra isso como teste de codificadores; H.264/HEVC são enumerados novamente. Não comprova falha da sessão. |
| 21:08:48–21:08:51 | Sunshine informa reenumeração de encoders e configuração de display desativada/revertida. | Evento de inicialização/enumeração; não há evidência ligando-o à desconexão. |
| 21:08:53.456 | `Executing [Desktop]`; sessão de streaming iniciou às 21:08:55.785. | Sunshine iniciou a sessão Desktop nesse momento. |
| 21:08:56.481 | Rajada inicial de `WSASendMsg() failed: 10022`, continuando repetidamente. | O erro ocorreu dentro de ~1 s da sessão iniciada; sinaliza envio/socket, sem determinar causa. |
| 21:09:30.270 | `CLIENT DISCONNECTED`. | Confirma desconexão de cliente na sessão observada; não revela motivo. |
| 21:10:24.977–21:10:25.307 | Nova rajada `WSASendMsg() failed: 10022`. | Rajada posterior; contexto exato de sessão não estabelecido. |
| Coleta posterior, horário não preservado | Portas TCP 47984/47989 em LISTEN pelo PID 732; Wi-Fi `Public`; regras inbound protegidas negadas por erro de acesso. | Indica listener local ativo na consulta; não prova alcance do cliente nem autorização pelo Firewall. |
| Desconhecido | Captura Moonlight: “Falha ao iniciar Desktop (error 0)”; usuário relata também aviso “slow connection”/código -1 em jogo. | Sem horário e log Android, não dá para afirmar que sejam uma única sessão ou mesmo modo de falha. |

## 4. Análise dos erros

- **Winsock 10022 / `WSAEINVAL`:** parâmetro inválido para a operação ou contexto/socket não aceitável. O texto não significa especificamente “Wi-Fi caiu” e não determina se o cliente, driver, socket ou estado de encerramento iniciou a falha.
- **Rajada repetida:** repetição em intervalos muito curtos é consistente com caminho de envio que continua tentando após erro; pode explicar degradação/encerramento, mas não prova que seja a primeira falha.
- **Moonlight `Error Code: -1`:** código genérico/sem causa conclusiva no material fornecido; necessita log detalhado do cliente para interpretação específica da versão.
- **NVENC AV1:** GPU não aceita formato AV1; aviso ocorreu durante enumeração de capacidades. H.264/HEVC foram criados. Não é explicação sustentada para queda de rede.
- **Crash WER:** registro anterior de `Sunshine.exe` em `ntdll.dll`, exception `0xc0000005`, Event ID 1000. Não há timestamp/relatório WER completo neste conjunto para correlacionar com a sessão observada.
- **Ping timeout:** nenhum `Ping Timeout`/`Initial Ping Timeout` aparece no trecho Sunshine consultado; ambos foram citados na evidência histórica do usuário, ainda sem log original e horários. `CLIENT DISCONNECTED` está confirmado às 21:09:30.270. Não atribuir motivo à desconexão sem evidência adicional.
- **Desktop `error 0` / TCP 47984, 47989:** ambas as portas estavam escutando localmente. Listener não garante que o firewall aceite entrada da rede, que o app Moonlight consiga alcançar host, nem que outras portas/protocolos da sessão de streaming estejam liberadas.
- **Wi-Fi Public:** perfil público pode impor política de entrada mais restritiva, mas não prova bloqueio. Regras específicas não foram consultáveis por falta de privilégio. O aviso do cliente menciona TCP ports; pode indicar falha no plano de controle/lançamento do Desktop, mas captura isolada não localiza o componente que falhou.
- **Outros aplicativos:** log confirma `Executing [Desktop]` e uma sessão iniciada; nenhuma tentativa/sucesso de outro app Moonlight está documentada. Não é possível responder se falha em todos os apps.
- **Software de segurança:** Windows Defender listado como antivírus. Nenhum log de bloqueio, produto terceiro ou alerta de segurança disponível; bloqueio não confirmado.

## 5. Causas possíveis

1. **Perda/intermitência de transporte Wi-Fi ou contenção/jitter — plausibilidade moderada, confiança baixa.** Compatível com aviso de conexão lenta e adaptador USB Wi-Fi; sem métricas de perda, jitter ou teste Ethernet, não confirmada.
2. **Falha de estado/ciclo de vida do socket UDP no Sunshine — plausibilidade moderada.** Compatível com 10022; sem stack trace/log detalhado, não distingue bug interno de erro após perda de conexão.
3. **Crash/instabilidade do processo Sunshine — plausibilidade baixa a moderada.** Existe evento WER separado; falta correlação temporal.
4. **Limitação de encode/carga GPU ou bitrate — plausibilidade baixa com evidência atual.** H.264/HEVC inicializaram; não há telemetria de carga/atraso nem parâmetros de bitrate da sessão.
5. **Incompatibilidade específica de Moonlight Android, decoder ou versão — possível, não avaliada.** Faltam modelo, versão, decoder escolhido e log do cliente.
6. **Regra de firewall/perfil de rede afetando o lançamento Desktop — plausível, não confirmada.** TCP listeners existem, mas Wi-Fi está em perfil Public e regra inbound efetiva não pôde ser inspecionada; não se sabe se tráfego está bloqueado.
7. **Falha no fluxo de lançamento Desktop independente da transmissão — plausível.** `error 0` é reportado pelo Moonlight ao iniciar Desktop; sem log Moonlight e teste de outros apps não se diferencia falha de inicialização, controle TCP ou setup da sessão de streaming.

## 6. Causas descartadas

“Descartadas” aqui significa sem suporte como explicação principal neste registro, não impossibilidade absoluta:

- **AV1 indisponível:** não explica por si só a sessão, pois Sunshine enumerou H.264/HEVC; erro aconteceu durante teste de capacidades.
- **Falha geral de inicialização NVENC:** enfraquecida pela criação bem-sucedida de encoders H.264 e HEVC.
- **Falha comprovada da internet/roteador/Android:** não demonstrada; streaming é descrito como local.
- **Bloqueio pelo Windows Defender Firewall:** não confirmado nem descartado; regra específica indisponível por permissão. Listener ativo não equivale a conexão permitida.
- **Causa comum entre `error 0` e desconexão durante jogo:** não determinada. Podem compartilhar um problema de rede/firewall, ou representar falhas independentes (lançamento de app versus transporte durante streaming). Confiança em causa comum: baixa.
- **Natureza exclusivamente de lançamento vs streaming:** não determinada. Moonlight reporta erro ao iniciar Desktop, mas o Sunshine registra Desktop iniciado e uma sessão ativa; a captura pode corresponder a outra tentativa/horário. `CLIENT DISCONNECTED` e erros de envio confirmam também uma sessão encerrada, não o motivo do `error 0`.
- **Outros aplicativos:** não testados/documentados; nenhuma generalização possível.

## 7. Dados ausentes

- Horário preciso da desconexão, duração da sessão e repetibilidade.
- Log completo do Sunshine em nível detalhado abrangendo antes/depois do evento e log Moonlight Android da mesma tentativa.
- Estatísticas do cliente: perda de pacotes, jitter, RTT, bitrate, frames perdidos, atraso de rede/decodificação.
- Versões exatas do Moonlight, Android e firmware; decoder H.264/HEVC escolhido; resolução/FPS/bitrate.
- WER completo e eventos do Windows (Aplicação/Sistema) no horário exato.
- Identidade do socket/interface associada à falha, estado do adaptador e associação temporal com a sessão.
- Comparação controlada com host Ethernet ou outra rede; não realizada.
- Divergência de velocidade Wi-Fi: inventário registra 90 Mbps; informação anterior registrava 390 Mbps. Medição/horário atual não disponível.
- Log detalhado do cliente Moonlight para a tentativa `error 0`; horário da captura e da falha.
- Resultado de iniciar outros apps (por exemplo, jogo definido no Sunshine) versus Desktop, mantendo host/cliente e rede iguais.
- Resultado de teste de alcance TCP 47984/47989 a partir da LAN e confirmação do serviço/porta requerido para cada fluxo; não executado.
- Conectividade TCP das portas 47984/47989 a partir de outro dispositivo LAN/Android; nenhum teste remoto executado. O teste loopback não substitui esse requisito.
- Eventuais bloqueios por produto de segurança terceiro, filtros WFP ou política fora das regras observadas; nenhum log desse tipo foi coletado.
- GPO não apareceu aplicado no `gpresult`; divergência entre relatório netsh (`LocalFirewallRules: N/D`) e regras Local/PersistentStore no ActiveStore merece contexto administrativo adicional se necessário.
- Software de segurança além do produto listado no Security Center e seus logs/quarentena; estado/política efetiva do Defender Firewall; não verificados.
- Se `Initial Ping Timeout`/`Ping Timeout` e código -1 são do mesmo horário/sessão de `CLIENT DISCONNECTED`; evidência do usuário sem timestamps/logs.

## 8. Plano de diagnóstico

Somente após autorização para novas coletas/testes:

1. Coletar logs sincronizados do Sunshine e Moonlight para sessão reproduzível; registrar horário, versões, codec, resolução, FPS, bitrate e estatísticas de rede/decodificação.
2. Com privilégio administrativo autorizado, consultar regras inbound efetivas apenas em leitura: portas/protocolos, enabled, action, perfis, escopo e origem de política; não criar regra nem desativar firewall.
3. Sem alterar firewall, realizar teste autorizado de conectividade TCP da LAN às portas necessárias; distinguir alcance de lançamento do app e mídia de streaming.
4. Comparar iniciar Desktop e um app/jogo listado, na mesma configuração, para identificar se falha é específica à ação Desktop.
5. Correlacionar `WSASendMsg`, `CLIENT DISCONNECTED`, ping timeouts, processo Sunshine e eventos WER; manter cópias protegidas e redigir identificadores antes de compartilhar.
6. Comparar, em sessões separadas e sem outras mudanças, Wi-Fi versus host Ethernet se disponível; persistência só por Wi-Fi com perda/jitter apoiaria hipótese de transporte. Persistência por Ethernet/crash correlacionado direcionaria à análise Sunshine/driver.
7. Só propor ajustes após evidência e autorização específica; nenhuma mudança faz parte deste relatório.

## 9. Correção recomendada

**Não aplicar correção ainda.** Primeiro, coletar logs sincronizados e estatísticas do Moonlight e executar comparação controlada de transporte, se autorizada. Com os dados atuais, trocar codec/bitrate, alterar firewall/energia USB/driver, ou ajustar Sunshine seria tentativa sem causalidade demonstrada. Não alterar Windows, rede, firewall, drivers, registro ou BIOS/UEFI nesta investigação.

## 10. Critérios de aprovação

Diagnóstico considerado suficientemente sustentado quando:

- uma sessão reproduzível possui logs Sunshine e Moonlight com relógios correlacionáveis;
- regras inbound efetivas e conectividade TCP necessárias foram verificadas sem desativar firewall ou abrir portas à internet;
- Desktop e pelo menos um app/jogo foram comparados, permitindo separar falha de lançamento de falha de mídia streaming;
- a sequência da primeira falha (rede, socket, processo, encoder ou cliente) está identificada, não apenas erros posteriores;
- métricas demonstram ou refutam perda/jitter como fator; comparação controlada mantém parâmetros iguais;
- eventual correção é proposta com evidência, risco e reversão, e só executada após autorização;
- após autorização de correção, pelo menos três sessões consecutivas, cada uma de 30 minutos ou mais (incluindo Ghost Recon Wildlands), terminam sem alerta de conexão lenta, desconexão, rajada persistente de 10022 ou crash correlacionado; codec/resolução/FPS/bitrate e métricas ficam registrados.

O critério final acima é proposto para validação futura, não um teste realizado.

## 11. Auditoria administrativa do Firewall — 2026-11-12

Coleta elevada e somente de leitura. Nenhuma configuração foi alterada.

| Verificação | Resultado observado | O que comprova / não comprova |
|---|---|---|
| Regras de entrada Sunshine | Duas regras `Sunshine` no ActiveStore: TCP e UDP, Enabled=True, Allow, Profile=Any, Local/PersistentStore. Portas locais/remotas e endereços locais/remotos=Any; campo Program vazio. | Existem regras amplas habilitadas. Não são limitadas às portas 47984/47989; protocolo permitido não prova conexão de cliente bem-sucedida. |
| Regras explícitas 47984/47989 | Consulta de regras filtradas por portas locais não retornou regras explícitas correspondentes. | Nenhuma regra específica por porta apareceu na consulta; regras Sunshine abrangentes podem cobrir essas portas. |
| Política efetiva | Domain/Private/Public ligados; DefaultInbound=Block, DefaultOutbound=Allow; AllowInboundRules=True; AllowLocalFirewallRules=True. Wi-Fi segue em Public. | Perfil Public tem bloqueio inbound padrão, com exceções aplicáveis; regra Sunshine Profile=Any é uma exceção observada. |
| GPO | `gpresult /scope computer /r`: estação autônoma, domínio local, sem GPO aplicado; política local reportada como filtrada/vazia. | Não foi identificada política GPO aplicada pelo gpresult. `netsh advfirewall` retorna `LocalFirewallRules: N/D (apenas repositório GPO)` em cada perfil, divergindo do ActiveStore que identifica regras locais; discrepância anotada, sem concluir que há GPO ativo. |
| Logs de bloqueio | `LogBlocked=False`/`LogDroppedConnections Desabilitar` nos três perfis; arquivo indicado `pfirewall.log` sem conteúdo exibido na consulta. | Logging de bloqueios não estava habilitado na coleta; ausência de eventos no arquivo não prova ausência de bloqueios. Logging não foi ligado. |
| TCP loopback no host | `Test-NetConnection 127.0.0.1 -Port 47984` e `:47989`: `TcpTestSucceeded=True`; listeners em `0.0.0.0` foram previamente observados no PID 732. | Prova conexão TCP local ao listener. **Não** prova tráfego LAN, decisão de firewall na interface Wi-Fi, alcance pelo Android ou início bem-sucedido do Desktop. |
| TCP vindo da LAN | Não executado nesta máquina. | Acessibilidade pela LAN permanece desconhecida. |
| Inicialização Desktop | A captura reporta `error 0`; o log Sunshine registra `Executing [Desktop]` e sessão ativa numa ocasião anterior. | Houve ao menos uma inicialização de sessão Desktop no log, mas não há evidência de que a mesma tentativa da captura tenha iniciado com sucesso. O teste TCP não valida lançamento da aplicação. |
| Outros apps / segurança | Nenhum teste comparativo de app foi executado. Security Center lista Windows Defender como antivírus. | Não confirma bloqueio por Defender nem exclui filtro ou software de terceiros. |

### Teste remoto opcional, sem alterar configurações

O inventário anterior não tinha Android conectado ao ADB, e esta auditoria não conseguiu executar comandos no Android. Para testar de outro computador Windows na mesma LAN, obtenha no host o IPv4 Wi-Fi local (não compartilhe esse endereço publicamente) e rode em PowerShell no outro PC:

```powershell
Test-NetConnection -ComputerName <IP-WIFI-DO-HOST> -Port 47984
Test-NetConnection -ComputerName <IP-WIFI-DO-HOST> -Port 47989
```

`TcpTestSucceeded=True` verifica apenas handshake TCP daquela origem e porta; ainda não comprova Moonlight/Desktop. Para Android, usar uma ferramenta de teste TCP já instalada que aceite host/porta, apontando para o IPv4 local do host; não instalar ferramenta nem mudar rede/firewall sem autorização. Um resultado de outro dispositivo é necessário para avaliar caminho LAN; não substituir pelo teste em `127.0.0.1`.

### Conclusão revisada

A causa mais provável do `Desktop error 0` no estado atual é falha no caminho de inicialização/conexão do cliente Moonlight, possivelmente compatível com política/alcance de rede, mas **bloqueio pelo Firewall não é a hipótese dominante confirmada**: existem regras Sunshine Allow habilitadas para TCP/UDP em todos os perfis, incluindo Public. A regra é ampla e o perfil tem inbound default Block, portanto erro de regra/escopo efetivo, roteamento/AP isolation, outro filtro de segurança ou causa no cliente ainda são possíveis. O handshake só foi confirmado por loopback.

As desconexões de streaming permanecem evidência distinta: Sunshine registrou `WSASendMsg() failed: 10022` e `CLIENT DISCONNECTED`. Um defeito de conectividade pode ser fator comum, mas, sem horários/logs Moonlight correlacionados e teste LAN remoto, causa comum segue **baixa confiança**; lançamento Desktop e transporte durante streaming também podem ser problemas independentes.

**Comprovado:** regras Sunshine TCP/UDP habilitadas e Allow/Profile Any; política inbound padrão Block com Firewall ligado; Wi-Fi Public; nenhum GPO aplicado reportado; logs de drop desativados; TCP local funciona; Sunshine iniciou sessão Desktop em uma ocorrência registrada.  
**Desconhecido:** reachability pelas portas a partir da LAN/Android; se regra efetiva deixa passar conexão Wi-Fi da tentativa específica; bloqueios de filtros externos; sucesso do Desktop na tentativa da captura; comportamento de outros apps; causalidade entre `error 0`, 10022, `CLIENT DISCONNECTED`, timeouts e código -1.  
**Recomendação:** obter teste TCP de outro dispositivo e logs Sunshine/Moonlight da mesma tentativa, depois comparar Desktop com um app de jogo. Não alterar regra, perfil ou firewall até a evidência apontar a necessidade e o usuário autorizar.
