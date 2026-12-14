# Guia de Contribuição

Obrigado por contribuir com o ecossistema Aether!

## Como Contribuir

1. **Leia o AGENTS.md** — Regras globais e do projeto específico
2. **Crie uma branch** — `git checkout -b feature/nome-da-feature`
3. **Faça alterações pequenas e focadas** — Um commit por mudança lógica
4. **Teste localmente** — Rode os testes do projeto afetado
5. **Abra um Pull Request** — Descreva o que mudou e por quê

## Estrutura de Commits

```
tipo(escopo): descrição curta

Descrição longa se necessário

Refs: #issue-number
```

Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`

## Projetos Isolados

Cada pasta em `Aplicativos/` é um projeto independente:
- Não modifique outros projetos sem necessidade
- Cada projeto tem seu próprio `AGENTS.md`, `README.md`, build system
- Dependências compartilhadas ficam em `Aplicativos/Aether/core/`

## Testes

```bash
# Aether Host
cd Aplicativos/Aether/host
python -m pytest tests/

# Aether Mobile
cd Aplicativos/Aether/mobile/android
./gradlew test
```

## Código de Conduta

- Seja respeitoso e construtivo
- Foque no código, não na pessoa
- Documente decisões técnicas em `DECISOES.md`