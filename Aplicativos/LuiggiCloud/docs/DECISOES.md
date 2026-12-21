# Decisões técnicas v1.2

## 2026-12-20 — Serviços selecionáveis e coleta inicial de CPU

A tela de Serviços passa a persistir, por serviço, se o cartão aparece na tela inicial. A ordem conhecida (`n8n`, `ssh`, `termux-agent`) é mantida no layout para que a seleção não dependa de uma resposta transitória do catálogo. O agente faz uma segunda leitura de `/proc/stat` após 80 ms quando ainda não existe amostra anterior; o valor continua sendo um delta real e não um dado estimado.

## 2026-12-20 — Rolagem com listas lazy

Histórico e alertas usam `LazyColumn`, e as telas de conteúdo principal ocupam explicitamente o espaço disponível. Isso evita compor dezenas de alertas e todos os cartões de histórico durante cada gesto de rolagem.

## 2026-12-19 — Descoberta v1.3 e porta

O agente anuncia DNS-SD `_luiggi-cloud._tcp.local.` por zeroconf e usa porta efêmera quando não configurada; o app usa Android NSD para preencher host/porta. O anúncio não inclui chave. HMAC e ID fixado continuam protegendo o pareamento; configuração manual segue disponível. Porta ocupada explicitamente informada resulta em falha de bind sem encerrar outro processo.

## 2026-12-19 — Catálogo limitado ao escopo Termux

O inventário lista processos e pacotes visíveis do UID Termux; não acessa conteúdo de configuração nem processos de outros UIDs. A Activity faz chamadas de rede em IO, e um mutex evita polls concorrentes. Não se afirma benchmark físico nem inventário completo do Android.

## 2026-12-19 — J4 host e POCO cliente

O agente Termux do J4 fornece os dados e o POCO consulta a API. O dashboard não recorre ao coletor local Android para preencher leituras ausentes. O histórico local legado é preservado; dados remotos ainda aguardam tabela separada.

## 2026-12-19 — HMAC e leitura somente

Cada GET assina timestamp, nonce, método e caminho; nonce é limitado contra repetição. A resposta assina o corpo. Nenhuma credencial é enviada como bearer e não existem endpoints de controle. HTTP não cifra o conteúdo, portanto o agente deve ficar em rede privada ou túnel cifrado opcional; não se abre acesso público.

## 2026-12-19 — Chave do cliente

A chave pareada é cifrada com AES/GCM por chave gerada e mantida no Android Keystore. A identidade recebida fica vinculada até desvinculação manual, evitando trocar silenciosamente de host.

## 2026-12-19 — Compatibilidade e limites

Mantidos minSdk 28, package `com.luiggi.cloud` e ABIs ARMv7, ARM64 e x86_64. O agente é Python stdlib; Termux:API é opcional. Métrica inacessível retorna null.

## 2026-12-19 — Origem e persistência

Room v2 acrescenta `sourceDeviceId` às amostras e verificações. A migração preenche registros v1 com `client`, e consultas do J4 usam somente o ID autenticado e fixado após pareamento. Assim, histórico local não passa a representar o servidor.

## 2026-12-19 — Layout editável

Visibilidade e ordem de métricas/seções ficam em SharedPreferences. Setas permitem reordenar sem gesto de arrastar. O indicador de conexão do host é fixo no topo e não pode ser ocultado.

## 2026-12-19 — Coleta em segundo plano

O polling remoto roda junto ao serviço foreground existente e pelo WorkManager como recuperação quando monitoramento está ligado. Dados são persistidos com sourceDeviceId do host; o coletor POCO continua separado.
