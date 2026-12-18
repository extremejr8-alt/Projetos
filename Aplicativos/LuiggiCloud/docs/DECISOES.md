# Decisões técnicas

## 2026-12-16 — Estrutura inicial isolada

- **Decisão:** manter Luiggi Cloud em `Aplicativos/LuiggiCloud/`, como projeto Android independente dentro do repositório existente.
- **Motivo:** isolamento de dependências e ciclos de build sem alterar Aether, Cantare ou FlowEngine.

## 2026-12-16 — Compose, Android 9 e ARMv7

- **Decisão:** Kotlin, Jetpack Compose, Material 3, `minSdk = 28`, ABI `armeabi-v7a` e `x86_64`.
- **Motivo:** executar no Galaxy J4 Plus e também no emulador x86_64 deste computador; o código do app continua multiplataforma e não usa APIs dependentes de uma ABI.

## 2026-12-16 — Coleta local e limites honestos

- **Decisão:** coletar apenas leituras locais disponíveis por API do Android ou interfaces locais acessíveis; mostrar campos sem acesso como indisponíveis. Verificações de n8n/SSH são localhost configurável e Termux mostra instalação sem alegar estado do processo.
- **Motivo:** não apresentar dados fictícios nem implicar acesso a métricas protegidas. Tailscale e root não são necessários.

## 2026-12-16 — Segundo plano e histórico

- **Decisão:** salvar métricas em Room, oferecer serviço em primeiro plano opt-in e WorkManager periódico como recuperação.
- **Motivo:** histórico e coleta contínua precisam sobreviver à navegação e às interrupções comuns; limites do Android e fabricante continuam aplicáveis.

## 2026-12-16 — Acesso remoto fica para definição futura

- **Decisão:** não escolher nem implementar um canal de acesso remoto nesta preparação.
- **Motivo:** a conversa de produto deixou em aberto se a visualização será pelo navegador de outro celular ou também por um app cliente. Essa escolha exige definir autenticação e segurança antes de abrir serviços no dispositivo.
