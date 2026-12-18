# Instruções do Luiggi Cloud

## Escopo

- Projeto Android nativo em Kotlin, Compose e Material 3.
- Compatibilidade mínima Android 9 (API 28) e alvo inicial Samsung Galaxy J4 Plus ARMv7.
- Preserve o isolamento deste diretório; não altere outras aplicações do repositório.
- Não adicione Tailscale, root, serviços de rede externos ou métricas fictícias.

## Regras de desenvolvimento

- Leia `README.md` e os documentos em `docs/` antes de mudanças relevantes.
- Registre decisões em `docs/DECISOES.md`, etapas verificadas em `docs/STATUS.md` e dúvidas em `docs/PENDENCIAS.md`.
- Execute `gradlew.bat testDebugUnitTest` e `gradlew.bat assembleDebug` quando o ambiente permitir.
- Nunca inclua credenciais, chaves privadas, tokens, arquivos locais ou bancos de dados no Git.
- O proprietário autorizou commits e pushes automáticos ao concluir solicitações; publique em branch apropriada, sem force push.
