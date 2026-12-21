# Roadmap

## v1.2 — Base de monitoramento remoto

- [x] Implementar agente Termux read-only, identidade de host e autenticação HMAC.
- [x] Configurar conexão do app e cifrar chave local com Android Keystore.
- [x] Impedir que o dashboard use dados do POCO como métricas do J4.
- [x] Converter os 25 SVG em VectorDrawable.
- [x] Validar build e testes unitários de agente/Kotlin.
- [x] Persistência remota e histórico Room por dispositivo, com migração de schema preservadora.
- [x] Personalização persistente de cartões/seções, reordenação por botões e restauração padrão.
- [x] Polling remoto em foreground e recuperação periódica WorkManager quando monitoramento estiver ativo.
- [ ] Alertas calculados a partir das métricas remotas do J4.
- [x] Aplicar vetores na navegação e cartões de métricas.
- [ ] Validar em Galaxy J4 e POCO M5s físicos.

Itens concluídos indicam somente o escopo descrito em `STATUS.md`.
