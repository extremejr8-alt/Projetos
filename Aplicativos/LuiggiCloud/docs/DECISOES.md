# Decisões técnicas v1.2

## 2026-12-19 — J4 host e POCO cliente

O agente Termux do J4 fornece os dados e o POCO consulta a API. O dashboard não recorre ao coletor local Android para preencher leituras ausentes. O histórico local legado é preservado; dados remotos ainda aguardam tabela separada.

## 2026-12-19 — HMAC e leitura somente

Cada GET assina timestamp, nonce, método e caminho; nonce é limitado contra repetição. A resposta assina o corpo. Nenhuma credencial é enviada como bearer e não existem endpoints de controle. HTTP não cifra o conteúdo, portanto o agente deve ficar em rede privada ou túnel cifrado opcional; não se abre acesso público.

## 2026-12-19 — Chave do cliente

A chave pareada é cifrada com AES/GCM por chave gerada e mantida no Android Keystore. A identidade recebida fica vinculada até desvinculação manual, evitando trocar silenciosamente de host.

## 2026-12-19 — Compatibilidade e limites

Mantidos minSdk 28, package `com.luiggi.cloud` e ABIs ARMv7, ARM64 e x86_64. O agente é Python stdlib; Termux:API é opcional. Métrica inacessível retorna null.
