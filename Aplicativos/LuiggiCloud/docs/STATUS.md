# Status v1.4

## Alterações desta rodada

- Serviços descobertos agora têm o controle “Mostrar na tela inicial”; a escolha é persistida e a seção inicial mostra somente os selecionados.
- O agente faz duas leituras de `/proc/stat` na primeira requisição quando necessário, evitando que a CPU fique indisponível apenas por falta da amostra anterior.
- Histórico e alertas foram convertidos para `LazyColumn`, com listas principais preenchendo a área de conteúdo para reduzir travamentos durante a rolagem.
- Guia do J4 documenta execução persistente com `tmux`, `termux-wake-lock`, porta fixa e Termux:Boot opcional.
- Guia do Termux agora tem comando de download verificável para colocar o agente em `~/luiggi_cloud_agent.py`, corrigindo a causa do erro de arquivo ausente.
- Busca manual/foreground agora chama repositório suspenso em `Dispatchers.IO`; uma `Mutex` compartilhada evita consultas simultâneas entre Activity, foreground service e WorkManager.
- NSD no app descobre agentes DNS-SD `_luiggi-cloud._tcp` por janela curta e preenche IP/porta; a chave HMAC continua necessária e não é anunciada.
- Agente usa porta efêmera quando `--port` não é informado e anuncia ID/nome/versão/porta via zeroconf/mDNS. Instalar `agent-j4/requirements.txt` habilita descoberta; sem a biblioteca, a API segue disponível para configuração manual.
- Catálogo da API agora inclui processos do UID Termux visíveis e pacotes `dpkg` instalados, separados por origem; varredura tem cache de 15 s. A UI mostra catálogo recebido com busca, filtro ativo/inativo e detalhes básicos.
- App versionCode 5/versionName 1.4.0; minSdk 28, package e ABIs preservados.

## Desempenho: evidência e limite

O caminho manual anterior chamava `HttpURLConnection` síncrono dentro de coroutine Compose (Main), permitindo bloquear a interface até o timeout configurado. O polling do repositório já era IO. A consulta foi movida ao contexto IO e protegida contra concorrência. Não há perfil comparável antes/depois no aparelho real; ADB estava sem dispositivo. O teste de build não equivale a benchmark.

## Validação

- Gradle: `testDebugUnitTest` e `assembleDebug` passaram com JDK 17; o APK debug foi recompilado.
- Agente: 8 testes Python passam, incluindo formato do catálogo e cache. Não há teste automatizado de NSD físico ou visibilidade real de processos Android.
- Não testado fisicamente no J4 nesta sessão; é necessário baixar o script atualizado e reiniciar o agente para aplicar a correção de CPU.

## Pendências

- A seleção de serviços está disponível para os itens que o catálogo devolve; descoberta de serviços que o sandbox do Termux não consegue enxergar continua limitada.
- Catálogo de inativos é limitado a pacotes Termux instalados; descoberta por diretórios/scripts/configuração, sockets associados e health checks desconhecidos ainda precisa ser completada.
- Comparação de desempenho e reconexão/discovery mDNS em rede do J4/POCO requer teste físico.
- Polling pode ser pulado quando outra consulta já está em andamento; não enfileira requests redundantes.
