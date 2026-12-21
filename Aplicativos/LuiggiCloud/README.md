# Luiggi Cloud v1.4

Aplicativo Android nativo para usar o POCO M5s como cliente e o Galaxy J4 Plus como host Termux, preservando API 28+, package `com.luiggi.cloud`, ARMv7/ARM64/x86_64. Kotlin, Compose, Material 3, Room e WorkManager.

## Conexão

Em Ajustes, use **Descobrir agente na rede** para localizar o anúncio mDNS, ou preencha IP/porta manualmente. A descoberta nunca anuncia nem substitui a chave de autenticação; pareamento HMAC continua obrigatório. Host ausente ou falha de descoberta mantém a alternativa manual.

O guia de instalação e API está em [`docs/AGENTE_J4.md`](docs/AGENTE_J4.md); descoberta, catálogo e limitações em [`docs/DESCOBERTA_CATALOGO.md`](docs/DESCOBERTA_CATALOGO.md). O guia inclui o comando para baixar o agente diretamente ao `$HOME` do Termux, instalar `zeroconf`, manter o processo em `tmux` e iniciá-lo após reinicialização. Uma porta fixa pode ser usada com `--port 8787`.

## Catálogo e limites v1.3

O endpoint de serviços enumera processos visíveis do UID Termux e pacotes instalados. A tela oferece pesquisa, filtros e detalhes básicos. Isso não é inventário completo do Android: permissões do sandbox escondem processos de outros UIDs. Fixar/remover cartões individuais desconhecidos ainda segue pendente.

## Desempenho

O polling da Activity foi movido para IO para não bloquear a thread principal durante HTTP e autenticação. Uma mutex evita requests simultâneos. Não há medição de frame-time ou benchmark físico nesta rodada; veja [`docs/STATUS.md`](docs/STATUS.md).

## Build e testes

Com JDK 17 e Android SDK 35:

```powershell
.\gradlew.bat testDebugUnitTest assembleDebug assembleDebugAndroidTest
cd agent-j4
python -m unittest -v
```

APK: `app/build/outputs/apk/debug/LuiggiCloud-v1.4-debug.apk`. Os testes instrumentados precisam de emulador/aparelho online. Não foi realizado teste físico no J4 nesta sessão.
