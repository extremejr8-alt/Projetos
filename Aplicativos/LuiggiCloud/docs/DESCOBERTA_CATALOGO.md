# Descoberta e catálogo v1.3

## Descoberta de rede

O app usa Android NSD para procurar `_luiggi-cloud._tcp.local.` por cerca de cinco segundos. O anúncio traz somente ID persistente, nome, versão e porta; a chave de pareamento não sai do Termux. Após descoberta, o app preenche host/porta e ainda exige a chave HMAC pareada. Também é possível informar host/porta manualmente.

No Termux:

```sh
pkg install python
python -m pip install -r requirements.txt
python luiggi_cloud_agent.py --bind 0.0.0.0
```

Sem `--port`, o sistema escolhe uma porta efêmera livre e o agente anuncia a porta ligada. Se for informada uma porta ocupada, o bind falha sem interferir no processo existente. mDNS é link-local; roteadores com isolamento de clientes, VLANs e redes diferentes podem bloquear descoberta. A chave continua disponível em `~/.config/luiggi-cloud/agent.key` para configuração manual.

## Catálogo inicial

`/api/v1/services` retorna registros com ID, nome, categoria, estado, origem, PID/caminho quando visíveis, porta/campos de consumo reservados e horário. Nesta implementação foram acrescentados processos observáveis do UID Termux e pacotes instalados via `dpkg-query`, além do próprio agente. Pacote instalado sem processo observável é marcado inativo. Android pode ocultar processos de outros UIDs; o agente não usa root. Nenhum conteúdo de arquivo de configuração, ambiente de processo, senha ou token é retornado.

Ainda faltam descoberta de scripts/configuração, sockets e health checks dinâmicos; a UI já tem busca, filtros e detalhes básicos, mas ainda não permite fixar/remover cartões individuais desconhecidos do dashboard. Não alegamos descoberta universal nem inventário do J4 físico.

## Travamentos e medição

A consulta HTTP da Activity era síncrona dentro de coroutine executada em Main e podia ocupar a interface até o timeout. Agora a consulta ocorre em IO e uma mutex compartilhada ignora polling concorrente. O serviço mantém varredura orientada a pedido, não contínua. A validação do PC comprova build e lógica existente, mas sem perfil de CPU/frame-time ou medição antes/depois no POCO/J4 não há número de melhoria a reportar.
