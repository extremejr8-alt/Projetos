# Agente Termux do J4

## Instalação

No Galaxy J4 Plus, instale Termux de uma fonte confiável e execute:

```sh
pkg update
pkg install python curl
# Opcional: instale também Termux:API (app Android) e o pacote abaixo
pkg install termux-api
```

Baixe o script diretamente para a pasta inicial do Termux. Assim, o caminho usado ao iniciar o agente já existe:

```sh
cd ~
curl -fL 'https://raw.githubusercontent.com/extremejr8-alt/Projetos/feature/luiggi-cloud-initial/Aplicativos/LuiggiCloud/agent-j4/luiggi_cloud_agent.py' -o ~/luiggi_cloud_agent.py
ls -l ~/luiggi_cloud_agent.py
python -m pip install zeroconf
python ~/luiggi_cloud_agent.py --bind 0.0.0.0
```

Se preferir transferir o arquivo manualmente, salve-o exatamente como `luiggi_cloud_agent.py` dentro de `$HOME` no Termux. O erro `can't open file .../home/luiggi_cloud_agent.py` significa que esse arquivo ainda não está nesse caminho.

Sem `--port`, o agente pede ao sistema uma porta efêmera livre e anuncia a porta vinculada por mDNS. Se mDNS/zeroconf não iniciar, use host/porta manual; uma porta explícita ocupada gera erro de bind. Na primeira execução o agente grava uma chave aleatória em `~/.config/luiggi-cloud/agent.key` com permissão privada. Em uma segunda sessão local do Termux, leia a chave com `cat ~/.config/luiggi-cloud/agent.key` e digite-a em Ajustes no POCO; não cole a chave em conversas nem a compartilhe. O app a mantém cifrada no Android Keystore.

## API v1

Todas as rotas requerem assinatura HMAC-SHA256 e respondem com JSON identificando `source=android-host`, `device.id`, `device.name`, `device.agentVersion` e `collectedAt` (epoch milliseconds).

| Método | Caminho | Conteúdo |
|---|---|---|
| GET | `/api/v1/health` | Identidade e estado do agente |
| GET | `/api/v1/metrics` | Métricas, sistema e serviços |
| GET | `/api/v1/services` | Verificações de n8n/SSH/Agente |
| GET | `/api/v1/system` | Uptime, IP e conectividade disponível |

Solicitação: `X-Luiggi-Timestamp` em segundos, nonce hexadecimal exclusivo e `X-Luiggi-Signature = HMAC(key, timestamp + LF + nonce + LF + method + LF + path)`. A resposta assina timestamp, nonce e SHA-256 do corpo. A chave nunca é enviada diretamente. Requisições repetidas e timestamps fora da janela são rejeitados. Não há rotas de controle.

## Limites e segurança

Use somente em LAN confiável ou em túnel cifrado privado opcional. O conteúdo HTTP não é cifrado: não redirecione a porta 8787 para a Internet. HMAC autentica e protege integridade, mas não esconde as métricas no transporte. CPU e sensores inacessíveis pelo Android aparecem como `null`; bateria e Wi-Fi dependem opcionalmente do Termux:API. Não requer root nem Tailscale. O teste da API no computador não substitui validação física no J4.
