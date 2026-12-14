# Relatório de Onboarding Técnico — Project Aether

**Data da pesquisa:** 2026-11-10  
**Escopo:** imersão de produto, arquitetura, dependências técnicas, riscos e plano de validação.  
**Status:** estudo documental histórico; propostas não aprovadas permanecem propostas. Nenhum código, instalação ou teste de ambiente foi realizado. A numeração de etapas deste relatório é histórica; a sequência atual está em [[00_CORE/MASTER-DEVELOPMENT-PLAN]].

Links: [[HOME]] · [[00_CORE/PROJECT-IDENTITY]] · [[00_CORE/CURRENT-STATE]] · [[00_CORE/NEXT-STEPS]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[02_ARCHITECTURE/ANDROID-ARCHITECTURE]] · [[02_ARCHITECTURE/WINDOWS-HOST-ARCHITECTURE]] · [[02_ARCHITECTURE/STREAMING-INTEGRATION]] · [[02_ARCHITECTURE/NETWORKING-AND-WOL]] · [[06_DECISIONS/ADR-INDEX]]

## 1. Resumo executivo

Project Aether pretende transformar um celular ou tablet Android em um console remoto para jogos executados no PC Windows do usuário. O Aether Mobile deve coordenar descoberta/estado do host, inicialização opcional por Wake-on-LAN (WoL), biblioteca, lançamento do jogo, streaming interativo e controles; o computador executa o jogo e fornece a codificação de vídeo/áudio. O streaming não é execução local no Android nem cloud gaming.

Direção documental existente: Android primeiro; Kotlin + Jetpack Compose como stack proposta; Sunshine como servidor pretendido; Moonlight Android como possível base para o cliente; WoL como mecanismo pretendido; Aether Host como agente futuro. O onboarding não transforma estas propostas em decisões aceitas. A integração do Moonlight e suas consequências GPL, a fronteira de segurança do Host, o contrato com Sunshine, a sessão Android e o catálogo continuam pendentes.

A etapa imediata continua sendo a auditoria do ambiente Windows e o registro de evidências. Não iniciar implementação antes do critério de saída da preparação e de autorização explícita.

## 2. Produto e limites

### Experiência pretendida

1. Abrir Aether Mobile e localizar/verificar o PC.
2. Solicitar WoL quando o PC estiver desligado e o hardware/rede suportarem.
3. Aguardar Windows e o serviço Sunshine ficarem disponíveis.
4. Parear/autenticar com segurança e apresentar uma biblioteca conhecida.
5. Solicitar a inicialização do jogo no PC.
6. Exibir vídeo e áudio do PC no Android, enviando controles com baixa latência.
7. Encerrar a sessão e voltar à biblioteca; desligamento/suspensão do PC é opcional.

Cada etapa depende de componentes externos e deve ter estado, timeout, erro recuperável e indicação ao usuário. “PC acordado” não implica “Windows pronto”, e “Sunshine acessível” não implica jogo inicializado ou stream saudável.

### Não objetivos e limites

- Não executar jogos exigentes no Android nem substituir CPU/GPU do PC.
- Não prometer suporte universal a jogos, launchers, TVs, redes ou dispositivos Android.
- Não presumir que um pendrive isolado execute Aether numa TV.
- Não prometer acesso remoto pela internet na primeira versão. Não expor Sunshine diretamente à internet.
- Não declarar baixa latência, WoL, compatibilidade ou orçamento zero sem medições/evidências.

## 3. Mapa de componentes

| Componente | Papel pretendido | Estado/evidência |
|---|---|---|
| Aether Mobile | UI, pareamento, catálogo, comandos do host, cliente de streaming e controles | Planejado; ainda não implementado |
| Aether Host | Serviço/agente Windows para inventário permitido, estado e início controlado de jogos | Planejado; stack C#/.NET é hipótese documental |
| Sunshine | Captura/codificação e servidor GameStream no PC | Pretendido; não instalado nem configurado conforme estado documental |
| Moonlight Android / common-c | Cliente de protocolo/streaming potencialmente reutilizado | Direção a estudar; integração e obrigações de licença não validadas |
| Aether Core | Contratos/lógica comum, se houver necessidade concreta | Nome planejado; evitar criar módulo vazio |
| Rede/WoL | Descoberta, transporte de comandos e despertar do PC | Suporte real desconhecido |

A proposta inicial para o Host não deve conceder execução arbitrária de comandos, caminhos ou argumentos enviados pelo telefone. O streaming e o controle de jogos devem ser avaliados separadamente do plano de controle do Aether.

## 4. Fluxo fim a fim: PC desligado até jogar

1. **Preparação do PC:** BIOS/UEFI, NIC, driver, energia standby e configuração do sistema operacional precisam permitir WoL. Sunshine/Host devem iniciar automaticamente de modo previsível e seguro.
2. **Descoberta:** Aether Mobile tenta encontrar o host na LAN ou usa endereço configurado. Descoberta multicast/broadcast pode falhar em VLANs, Wi-Fi guest, isolamento de cliente ou roteadores diferentes; prever cadastro/configuração local como alternativa, sem assumir endpoint fixo ainda.
3. **WoL:** o telefone envia magic packet ao MAC/endereço de broadcast apropriado, normalmente na mesma LAN. WoL não é autenticação e não prova que o PC iniciou. Wake a partir de S5/desligamento depende do firmware, NIC, fonte/energia e configuração; VPN e sub-redes diferentes podem impedir broadcast.
4. **Readiness:** sondar host/serviço com limite de tentativas e backoff. Separar estados “acordando”, “Windows pronto”, “Host disponível” e “Sunshine disponível”. Não manter polling agressivo indefinidamente.
5. **Pairing/autorização:** usuário aprova o vínculo, confirma identidade do host e estabelece credenciais/tokens com armazenamento protegido. A interface HTTPS local do Sunshine e o PIN de pairing documentado não equivalem, por si só, a um contrato de integração externa estável.
6. **Catálogo:** recuperar apenas títulos explicitamente permitidos/cadastrados no início. Resolver launcher, caminho e argumentos no lado Host por identificadores validados; nunca aceitar execução arbitrária do cliente.
7. **Lançamento:** solicitar jogo por ID de catálogo; confirmar estado/erro e impedir duplicação acidental. É preciso decidir se Aether Host inicia diretamente, usa a lista do Sunshine ou coordena os dois.
8. **Streaming:** negociar sessão com o host/cliente, decodificar vídeo no Android, reproduzir áudio e encaminhar input. Codec, resolução, FPS, HDR, áudio, controle e latência variam por hardware, driver, rede e versão.
9. **Recuperação/encerramento:** tratar rotação, interrupção, perda de rede, pausa, troca de app, processo encerrado e reconexão. Encerrar sessão e comandos de energia exigem confirmação clara e sem encerrar o PC inesperadamente.

## 5. Arquitetura Android: opções e direção

### Opções

- **Compose + Kotlin (direção existente):** UI declarativa e state-driven; facilita estados explícitos e adaptação de layout. É uma proposta coerente com app Android novo, mas requer confirmação de ambiente, SDK mínimo, dispositivos-alvo e equipe.
- **Views/XML:** opção nativa madura, com integração ampla e exemplos existentes, mas não é a direção atual documentada. Não trocar sem motivo e autorização.
- **Reutilização de cliente Moonlight:** pode reduzir o trabalho de implementar o protocolo e decodificação; traz acoplamento, integração de build/NDK, manutenção upstream e análise GPL. Não há SDK independente de integração confirmado nas fontes consultadas.

### Organização mínima sugerida, não aprovada

Manter uma Activity e fluxo unidirecional de estado (UDF/SSOT), separar UI e acesso a dados/serviços por repositórios; adicionar camada de domínio só quando regra de negócio justificar. ViewModel e coletores lifecycle-aware podem apoiar estado de tela. Persistência local via Room/DataStore e segredos via Android Keystore são possibilidades, a escolher conforme os dados reais. Não criar módulos vazios nem abstrações antecipadas.

A tela de streaming precisa responder ao ciclo de vida e às interrupções do processo. Um serviço em foreground não deve ser tratado como garantia de processo imortal; seu uso exige justificativa, notificação visível e aderência às restrições da versão Android. Para streaming iniciado explicitamente pelo usuário, avaliar se a atividade/sessão visível cobre o caso antes de propor serviço em background. A documentação do Android classifica reprodução contínua de áudio/vídeo como `mediaPlayback`; captura/projeção de tela do dispositivo segue `mediaProjection` com consentimento do usuário. O Aether recebe stream do PC, então não presumir que `mediaProjection` se aplica.

Compose Material 3 Adaptive/window size classes pode ajudar em celular/tablet; controles e teclado devem ser testados além do toque. Bluetooth gamepads podem aparecer como dispositivos de input; Game Controller Library/Paddleboat é opção C++/NDK e não deve ser adicionada sem necessidade demonstrada.

## 6. Streaming: Sunshine e Moonlight

### Sunshine

As páginas oficiais consultadas descrevem configuração inicial por interface web HTTPS local em `localhost:47990`, pairing via PIN e configuração/gestão de aplicações. O README do projeto lista Windows 11+ e mínimo indicado de 4 GB RAM; tais requisitos não garantem desempenho, compatibilidade com o PC informado nem folga ao executar jogo + Windows + streaming. As tabelas de requisitos são descritas pelo próprio projeto como sujeitas a evolução.

A recuperação das páginas não confirmou uma API pública e estável do Sunshine para agente externo, seus contratos de autenticação, compatibilidade de versões ou modelo de integração automatizada. Não desenhar o Aether Host contra endpoints supostos. Próxima validação documental deve inspecionar documentação/API oficial da versão pretendida e confirmar se o Aether precisa chamar Sunshine, usar seu catálogo ou apenas delegar a sessão ao cliente.

### Moonlight Android e `moonlight-common-c`

O repositório Android é código aberto sob GPL-3.0 e documenta build Android Studio/NDK e inicialização recursiva de submodules. A inspeção de metadados/build recuperada mostrou, entre outros, NDK `29.0.14206865`, Java compatibility 17 e dependências de rede/codec; isso é fotografia do repositório consultado, não recomendação de pin para o futuro Aether.

`moonlight-common-c` é uma biblioteca C compartilhada usada por clientes Moonlight, também GPL-3.0; o README alerta sobre correspondência da versão do submodule ENet. Nenhum SDK independente/documentado de integração foi confirmado. Inserir o cliente no mesmo app pode envolver Gradle, NDK, JNI, builds/ABIs, dependências nativas, decoder, áudio, input e atualizações upstream. A alternativa é manter o cliente separado e abrir/transferir a sessão, mas isso pode contrariar a experiência integrada e não resolve automaticamente questões jurídicas.

O arquivo LICENSE do repositório Android aponta obrigações GPLv3, incluindo preservar avisos/licença, marcar modificações e disponibilizar o código-fonte correspondente ao distribuir object code. Se Aether incorpora ou deriva do cliente, a aplicabilidade e o alcance precisam de análise especializada; separar processos ou usar IPC não é garantia automática de separação jurídica. Não é parecer jurídico. Decisão de integração e plano de conformidade devem preceder distribuição.

## 7. Wake-on-LAN e rede

WoL é uma função de firmware/NIC/rede, não apenas do aplicativo. Confirmar modelo de placa-mãe/NIC, opção UEFI/BIOS, estado de energia aceito, driver e comportamento após desligamento; testar primeiro na LAN. Broadcast geralmente não atravessa roteadores. Uma VPN pode dar acesso remoto seguro, mas não necessariamente transportar magic packet; pode ser necessário relay/host sempre ligado ou solução suportada pelo roteador. Isso gera custo/disponibilidade e deve ficar fora da promessa inicial até prova.

O plano de controle deve permanecer restrito à rede confiável; autenticação, autorização por dispositivo, proteção de segredos, atualização e limites de comandos são requisitos. Não expor portas de administração/streaming à internet nem usar credenciais padrão.

## 8. Hardware conhecido e incertezas

A Vault registra como informações fornecidas, ainda não verificadas: Intel Core i3-10100F, RTX 3050 6 GB, 8 GB RAM, SSD NVMe 512 GB + SSD 250 GB e Windows sem versão confirmada. Não há placa-mãe, NIC, modelo de roteador, topologia, taxa de rede nem dispositivo Android documentados.

O Sunshine README consultado indica Windows 11+ e 4 GB como mínimo publicado, mas 8 GB totais podem deixar pouca margem com Windows, jogo e serviços; nenhuma conclusão de desempenho é possível sem teste. A RTX 3050 pode oferecer codificação por hardware conforme suporte de driver/configuração, mas resolução, FPS, codec, qualidade e latência precisam de ensaio. O sufixo “F” do i3-10100F significa que não se deve presumir iGPU/Quick Sync disponível. Hardware real e Windows devem ser verificados antes de planejar compatibilidade.

## 9. Segurança, privacidade e confiabilidade

- Pareamento explícito, identidade verificável do host e revogação de dispositivos.
- Transporte autenticado e proteção contra replay; segredo no Android Keystore quando adequado.
- Host com allowlist de aplicativos/IDs, validação de argumentos e privilégios mínimos; sem shell arbitrário ou path traversal.
- Não expor interface Sunshine à internet; limitar administração à LAN confiável.
- Atualizações assinadas/seguras e versões compatíveis entre app, Host, Sunshine e cliente.
- Logs sem PIN, tokens, caminhos privados ou dados desnecessários.
- Timeout, cancelamento, reconexão controlada e tratamento seguro de indisponibilidade.
- Considerar o PC compartilhado: autorização para iniciar jogos, interromper sessões ou desligar máquina.

## 10. Compatibilidade e estratégia de teste

Compatibilidade depende de codec/decode por dispositivo Android, GPU/driver do PC, áudio, input, orientação/resize, Wi-Fi/Ethernet, congestionamento e distância. Não selecionar resolução/FPS/codec por suposição. Primeiro coletar matriz real: modelos Android e versões de sistema, gamepads, rede, GPU/driver, Sunshine e cliente.

Sequência de provas após preparação e autorização:
1. Verificar ambiente e versionamento; registrar Windows, SDKs e dispositivos.
2. Validar Sunshine + Moonlight sem Aether na LAN, com jogo de teste não destrutivo; medir latência/estabilidade e registrar configurações.
3. Validar WoL separadamente, incluindo estado de energia e ciclo de desligamento.
4. Só então aprovar prova de integração/licença e contratos.
5. Depois de aprovação de desenvolvimento, testar Host/API, autorização, catálogo, lifecycle, codecs, áudio, gamepad, reconexão e encerramento.

Sem estas provas, não declarar funcionamento, métricas, cobertura ou compatibilidade.

## 11. Licenciamento, custo e operação

Moonlight Android e `moonlight-common-c` consultados usam GPL-3.0; integração/distribuição pode impor disponibilização de fonte correspondente, licença/avisos e obrigações adicionais. Auditar licenças de toda a árvore transitiva e versões/submodules; não tratar licença de uma dependência isolada como licença do produto completo. Procurar orientação jurídica antes de distribuição fechada/comercial.

R$ 0 é preferência, não garantia: hardware e controles, rede/roteador, armazenamento, trabalho de integração/conformidade, eventual relay/VPN/hosting, assinatura/distribuição e suporte podem custar. Sunshine/Moonlight serem projetos públicos não elimina custo operacional nem risco de manutenção.

## 12. Roadmap proposto — sujeito a aprovação

| Fase | Objetivo e saída verificável | Bloqueio/decisão |
|---|---|---|
| 0. Preparação | Inventário real de ambiente, Git/Vault, hardware, rede e Android; critérios/documentos atualizados | Próxima etapa registrada; ainda pendente |
| 1. Prova Sunshine/Moonlight | Stream manual na LAN; log de versão, codec, áudio, input e métricas em dispositivos reais | Não exige Aether; usuário autoriza instalação/teste antes de executar |
| 2. WoL isolado | Repetível a partir dos estados de energia pretendidos; registrar limitações | BIOS/NIC/roteador e segurança |
| 3. Decisões/ADR | Aprovar cliente/licença, Sunshine/Host API, pairing, catálogo, sessão e alvo Android | Responsável pelo projeto |
| 4. Protótipo mínimo | UX de conexão e estado; sem escopo além do aprovado | Autorização explícita para desenvolvimento |
| 5. Plano de controle | Host autenticado e catálogo restrito; testes de abuso e falha | Contrato/API e modelo de privilégios aprovados |
| 6. Streaming integrado | Cliente/integração escolhida, session lifecycle, codecs/input/áudio | Licença e compatibilidade comprovadas |
| 7. Endurecimento | Segurança, recuperação, matriz de testes e distribuição | Revisão técnica/jurídica e aceite de critérios |
| 8. Expansões | Acesso remoto, Android TV, portable ou launchers adicionais | Evidência de valor e decisão separada |

A tabela não autoriza trabalho futuro; explicita dependências para decisão.

## 13. Decisões que exigem aprovação

1. **Moonlight:** incorporar no mesmo app, manter como app/processo externo, ou adotar outro cliente/protocolo? Quais condições GPL e de distribuição são aceitáveis?
2. **Sunshine/Host:** Aether Host precisa gerenciar catálogo/lançamento ou Sunshine já cobre o necessário? Qual API/contrato oficial suportado pela versão escolhida?
3. **Pairing e segurança:** como identificar host, aprovar/revogar telefone, armazenar credenciais e limitar comandos?
4. **Catálogo:** cadastro manual validado inicial ou integração específica com launcher; quais launchers entram no escopo?
5. **Sessão Android:** qual comportamento ao bloquear tela, alternar app, rotacionar ou perder rede? Há necessidade comprovada de serviço em foreground?
6. **Compatibilidade:** Windows mínimo, Android minSdk/alvos, codecs, resolução/FPS e dispositivos de referência.
7. **Rede remota:** LAN apenas no MVP ou acesso remoto; se remoto, qual solução/ameaças/custo e como WoL atravessará a rede?
8. **Orçamento/licenciamento:** limites de custo e modelo de distribuição compatível com dependências GPL.

Registrar respostas como ADRs com contexto, alternativas, evidência e consequências. Até aprovação, manter os itens como pendentes.

## 14. Pendências e limitações desta pesquisa

- Nenhum hardware, Windows, SDK, Android Studio, Git, Sunshine, WoL, dispositivo ou rede foi inspecionado/testado durante este onboarding.
- O estado da Vault não comprova que todos os fatos anteriormente informados continuam atuais.
- A recuperação automática de algumas páginas de Sunshine não revelou detalhes de API/autenticação; detalhes internos de Moonlight (decoder, áudio e ciclo completo de sessão) também não ficaram confirmados. Não inferir contratos a partir disso.
- O conteúdo pesquisado não é análise jurídica, benchmark nem teste de compatibilidade.
- Os números de versão/dependência abaixo são os observados nas fontes no dia indicado; verificar novamente antes de uso.

## Fontes oficiais consultadas — 2026-11-10

### Projectos e licenças
- [Sunshine — repositório oficial](https://github.com/LizardByte/Sunshine) — requisitos e projeto; README declara Windows 11+ e requisito mínimo publicado, sujeitos a mudança.
- [Sunshine — Getting Started](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2getting_started.html) — interface web local, pairing e configuração consultados.
- [Moonlight Android — repositório oficial](https://github.com/moonlight-stream/moonlight-android) — cliente, build e licença.
- [Moonlight Android — build.gradle](https://github.com/moonlight-stream/moonlight-android/blob/master/app/build.gradle) — metadados do build/dependências observados, não especificação da integração Aether.
- [Moonlight common C — repositório oficial](https://github.com/moonlight-stream/moonlight-common-c) — biblioteca C, GPL-3.0 e nota do submodule ENet.
- [Moonlight Android — LICENSE.txt](https://github.com/moonlight-stream/moonlight-android/blob/master/LICENSE.txt) — texto de licença consultado; não substitui aconselhamento jurídico.

### Android oficial
- [Android architecture guide](https://developer.android.com/topic/architecture) — camadas, UDF, SSOT e repositórios.
- [Jetpack Compose](https://developer.android.com/compose) e [Compose state](https://developer.android.com/develop/ui/compose/state) — UI declarativa e estado.
- [Adaptive layouts](https://developer.android.com/develop/ui/compose/layouts/adaptive) — layouts para classes de tamanho/janelas.
- [Activity lifecycle](https://developer.android.com/guide/components/activities/activity-lifecycle) — ciclo de vida.
- [Foreground service types](https://developer.android.com/develop/background-work/services/fgs/service-types) — requisitos por tipo; Android 14/API 34 exige declarar tipo e permissão apropriada para foreground services. `mediaPlayback` serve para continuação de playback; `mediaProjection` é captura/projeção de tela com consentimento e não deve ser confundida com receber stream remoto.
- [NDK guides](https://developer.android.com/ndk/guides) e [ABI guide](https://developer.android.com/ndk/guides/abis) — integração nativa e ABIs.
- [Android media formats/codecs](https://developer.android.com/guide/topics/media/media-formats) — formatos e suporte de codecs.
- [Game Controller Library](https://developer.android.com/games/sdk/game-controller) — opção de integração de controle via C++/NDK.

### Obsidian
- [Internal links](https://help.obsidian.md/links) — links internos.
- [Graph View](https://help.obsidian.md/plugins/graph) — grafo de notas/links.
- [Properties](https://obsidian.md/help/Editing+and+formatting/Properties) — propriedades YAML.

**Registro final:** onboarding técnico documentado em 2026-11-10. A fase do produto permanece preparação/pré-implementação; nenhuma implementação, instalação ou validação de ambiente foi realizada por este relatório.
