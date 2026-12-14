# ADR-0009 — Runtime do Aether Host: Python 3.15 no Windows 10 Pro 22H2

Links: [[HOME]] · [[06_DECISIONS/ADR-INDEX]] · [[06_DECISIONS/INITIAL-DECISIONS]] · [[03_ENGINEERING/STAGE-3-HOST-PLAN]] · [[04_OPERATIONS/ENVIRONMENT-INVENTORY]]

- **Status:** Accepted
- **Data:** 2026-12-03
- **Responsável:** Projeto / Responsável pelo Project Aether

## Contexto

O Aether Host executará inicialmente em Windows 10 Pro 22H2 (build 19045, x64). A proposta anterior (ADR-0007) considerava C#/.NET, mas políticas oficiais Microsoft consultadas em 2026-12-02/2026-12-03 mostram que `.NET 8` e `.NET 9` encerraram suporte em 2026-11-10 e `.NET 10`/`.NET 11` restringem suporte Windows 10 às edições LTSC e Enterprise.

## Opções consideradas

1. **Python 3.15** (já instalado como `3.15.2`, suportado oficialmente no Windows 10+) utilizando apenas biblioteca padrão e `ctypes` no núcleo inicial.
2. **C#/.NET 10** (exige mudança de SO/edição para Windows 11 ou Windows 10 Enterprise/LTSC).
3. **Go** (exige instalar novo toolchain não presente no ambiente).

## Decisão

Adotar **Python 3.15** (`D3.1`) utilizando inicialmente apenas a biblioteca padrão e `ctypes` para Win32/ConPTY/IPC, sem instalar dependências desnecessárias. Substitui a proposta pendente ADR-0007 enquanto o host permanecer no Windows 10 Pro 22H2.

## Justificativa

- Compatibilidade oficial do CPython 3.15 com Windows 10+.
- Runtime `3.15.2` (x64) já presente no ambiente, mantendo custo zero de ferramentas.
- Acesso direto às APIs Win32 (`CreatePseudoConsole`, Named Pipes, Job Objects, DACL/SID) via `ctypes` sem dependências externas.

## Consequências positivas

- Início imediato da PoC isolada sem instalar SDKs ou alterar sistema.
- Redução da superfície de dependências de terceiros e cadeia de suprimentos.

## Consequências negativas e riscos

- Necessidade de gerenciar manualmente `ctypes`, handles Win32, pipes síncronos em threads dedicadas e códigos de erro do Windows.
- Empacotamento e atualização futura (`3.15-embed` ou ambiente isolado) deverão ser resolvidos antes da distribuição do Host definitivo.

## Evidências e referências

- [Python 3.15 — Using Python on Windows](https://docs.python.org/3.15/using/windows.html#supported-windows-versions)
- [Microsoft — Install .NET on Windows](https://learn.microsoft.com/en-us/dotnet/core/install/windows)
- [Microsoft — .NET Support Policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)

## Plano de revisão

Reavaliar caso haja migração aprovada para Windows 11 (ou edição suportada) ou se testes da PoC demonstrarem limitação estrutural insuperável em Python + `ctypes`.
