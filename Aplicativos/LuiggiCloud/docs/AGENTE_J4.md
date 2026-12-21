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

## Execução em segundo plano com tmux

Use uma porta fixa para facilitar a configuração manual no POCO. Se o agente antigo estiver rodando, interrompa-o com `Ctrl-C` na janela do tmux antes de iniciar a versão atualizada:

```sh
termux-wake-lock
tmux new-window -n luiggi-cloud
python -u ~/luiggi_cloud_agent.py --bind 0.0.0.0 --port 8787
```

Deixe o processo nessa janela e pressione `Ctrl-b` seguido de `d` para sair do tmux sem encerrar o agente. Para voltar depois, use `tmux attach -t luiggi-cloud` (ou `tmux ls` para conferir o nome). Não abra uma segunda cópia na mesma porta. O `termux-wake-lock` evita que o aparelho suspenda a CPU enquanto a sessão estiver ativa; ao parar definitivamente, execute `termux-wake-unlock`.

No Android, abra **Configurações → Aplicativos → Termux → Bateria**, permita atividade em segundo plano e selecione **Sem restrições** ou desative a otimização de bateria. Se o J4 tiver a opção de aplicativos em suspensão, coloque o Termux na lista de não suspender. Para iniciar automaticamente após reinicializar, instale o aplicativo Termux:Boot da mesma fonte do Termux e crie este arquivo:

```sh
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/luiggi-cloud-agent.sh <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
tmux has-session -t luiggi-cloud 2>/dev/null || tmux new-session -d -s luiggi-cloud "python -u ~/luiggi_cloud_agent.py --bind 0.0.0.0 --port 8787 >> ~/luiggi-cloud-agent.log 2>&1"
EOF
chmod 700 ~/.termux/boot/luiggi-cloud-agent.sh
```

Depois de reiniciar, abra o Termux uma vez e confirme com `tmux ls` e `tail -n 30 ~/luiggi-cloud-agent.log`.

Para descobrir o IP do J4 na rede local, use `ip route get 1.1.1.1` e anote o endereço depois de `src`. No POCO, em Ajustes, informe esse IP, porta `8787` e a chave exibida em `cat ~/.config/luiggi-cloud/agent.key`, ou use **Descobrir agente na rede** se o mDNS estiver disponível. Um teste local sem chave deve responder `401`, o que confirma que o servidor está ouvindo:

```sh
curl -i http://127.0.0.1:8787/api/v1/health
```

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
