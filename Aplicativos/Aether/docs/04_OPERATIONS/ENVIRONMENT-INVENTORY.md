# Environment Inventory

Links: [[HOME]] · [[00_CORE/CURRENT-STATE]] · [[00_CORE/NEXT-STEPS]] · [[05_HANDOFF/HANDOFF-CURRENT]]

**Data do levantamento inicial:** 2026-11-10  
**Revalidação read-only:** 2026-12-02  
**Método:** consultas locais PowerShell/CIM, leitura de metadados locais e versões CLI. Nenhuma configuração foi alterada. IP/gateway, SSID, MACs, número de série e credenciais foram omitidos.

## Host Windows

- **Edição/versão/build/arquitetura:** Windows 10 Pro, build 19045, 64 bits/x64; revalidado em 2026-12-02. Versão 22H2 consta no levantamento anterior.
- **CPU:** Intel Core i3-10100F @ 3.60 GHz; revalidado.
- **Placa-mãe:** DUEX H510, Ver:1.00; revalidada. Configuração BIOS/UEFI não inspecionada.
- **GPU:** NVIDIA GeForce RTX 3050; nome revalidado. VRAM de 6144 MiB consta apenas do levantamento anterior.
- **RAM:** 16 GiB conforme inventário de 2026-11-10; não revalidada nesta execução.
- **Discos físicos:** NX-512 e KTROK SSD 256GB conforme levantamento de 2026-11-10; não revalidados nesta execução.
- **Espaço livre em volumes lógicos (2026-12-02):** C: 71,9 GiB; D: 205,7 GiB; E: 68,5 GiB. Valores arredondados reportados por `Win32_LogicalDisk`; associação com discos físicos não confirmada.
- **Ethernet:** Realtek PCIe GbE Family Controller presente e desconectado; revalidado. Ethernet não será utilizada na conectividade atual conforme contexto do responsável.
- **Wi-Fi:** Realtek 8811CU Wireless LAN 802.11ac USB NIC, ativo; revalidado. Driver `rtwlanu.sys`, versão 1030.52.1216.2025, data reportada 2026-01-09, conforme consulta anterior de 2026-12-01. Esta etapa não reconsultou propriedades do driver.
- **Energia:** nenhuma configuração de BIOS/UEFI, Windows ou adaptador foi alterada ou investigada nesta etapa.

## Desenvolvimento e ferramentas

| Ferramenta | Estado verificado em 2026-12-02 |
|---|---|
| Android Studio | Presente no caminho conhecido. `product-info.json`: versão/build `AI-262.10968.63.2622.16730706`. Não foi aberto nem usado para build. |
| Runtime Java incluído | JBR `25.0.4`, arquitetura x86_64; metadados locais. Não se declara compatibilidade de build sem projeto. |
| Android SDK | `platform-tools`, `build-tools`, `cmdline-tools`, `emulator`, `platforms`, `system-images` presentes. Plataformas `android-36.1`, `android-37.0`; Build Tools `36.0.0`, `36.1.0`; NDK `36.0.0`, `36.1.0`; `cmdline-tools/latest`. Presença de diretórios não comprova instalação funcional ou compatibilidade com projeto. |
| ADB | Android Debug Bridge 1.0.41, versão 37.0.1-15733141. `adb version` apenas; `adb devices` não executado nesta etapa para evitar iniciar daemon. |
| Git | Git 2.56.0.windows.4; `git --version` executado. A Vault continua fora de repositório Git conforme verificação anterior. Nenhuma configuração ou credencial foi inspecionada. |
| .NET SDK | `dotnet` não encontrado via resolução de comandos no PATH; SDK não identificado. Não instalado. |
| Gradle CLI / Kotlin CLI | `gradle` e `kotlinc` não encontrados via resolução de comandos no PATH. Wrapper/projeto Aether não existem no escopo conhecido. Ausência no PATH não prova ausência em outros diretórios. |
| Python / Node.js | Python 3.15.2 e Node.js 26.13.0; revalidados pelas versões CLI. Relevância ao stack Aether não aprovada. |
| Dispositivos / J4 | Nenhuma consulta, conexão, pareamento ou ação foi realizada nesta etapa. |
| Tailscale, rede, firewall | Nenhuma consulta operacional, conexão, alteração ou autenticação realizada nesta etapa. |

**Android não comprovado para build:** não há projeto Android, Gradle Wrapper nem Android Gradle Plugin declarados. Portanto, a combinação JDK/Gradle/AGP e a capacidade de compilar/testar o Aether permanecem não validadas.

**Host não decidido:** C#/.NET e Python são candidatos, não decisões aprovadas. Documentação oficial Microsoft consultada em 2026-12-02/2026-12-03 mostra que `.NET 8` e `.NET 9` encerraram suporte em 2026-11-10 (`Out of support`) e que `.NET 10`/`.NET 11` limitam o suporte de Windows 10 às edições LTSC/Enterprise; o host identificado é Windows 10 Pro (build 19045). Portanto, nenhuma versão moderna em suporte do .NET cobre oficialmente este SO/edição sem migração aprovada. Documentação oficial do CPython 3.15 informa Windows 10 ou posterior, e `CreatePseudoConsole` (`Kernel32.dll`) exige no mínimo Windows 10 1809 (build 17763). Fontes: [Microsoft — Install .NET on Windows](https://learn.microsoft.com/en-us/dotnet/core/install/windows), [Microsoft — .NET Support Policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core), [Microsoft — CreatePseudoConsole](https://learn.microsoft.com/en-us/windows/console/createpseudoconsole), [Python docs — Using Python on Windows](https://docs.python.org/3.15/using/windows.html#supported-windows-versions). Nenhum SDK .NET foi instalado.

## Métodos de verificação desta revalidação

Comandos de leitura utilizados:

- `Get-CimInstance Win32_OperatingSystem` para edição, build e arquitetura.
- `Get-CimInstance Win32_Processor` e `Win32_VideoController` para CPU/GPU.
- `Get-CimInstance Win32_BaseBoard` e `Win32_BIOS` para identificação reportada da placa/BIOS.
- `Get-CimInstance Win32_LogicalDisk` e `Get-PSDrive` para espaço livre em volumes.
- `Get-NetAdapter` para presença/estado das interfaces (sem exibir identificadores de rede no relatório).
- `Get-Command` para resolução dos comandos instalados no PATH.
- `git --version`, `adb version`, `python --version`, `node --version`.
- Leitura de `product-info.json`, `jbr/release` e nomes de diretórios do SDK Android.

Uma consulta inicial de inventário combinada falhou por erro de parsing do shell; foi refeita em consultas simples. Nenhuma alteração ocorreu por causa da falha.

## Limitações e pendências

- Não há build Android validado: falta projeto e versão escolhida de AGP/Gradle.
- A instalação/configuração Android não foi testada por execução de IDE, build, download ou daemon.
- C#/.NET bloqueado como escolha até resolver suporte no Windows 10 Pro; não instalado.
- Tailscale, acesso externo, J4/Termux, dispositivos Android, SSH, firewall e conectividade não foram verificados nesta etapa por restrição explícita.
- WoL e inicialização remota não foram testados; pertencem à **Etapa 12 — Wake-on-LAN e inicialização remota** do [[00_CORE/MASTER-DEVELOPMENT-PLAN]]. O PC será ligado manualmente até essa etapa.
- Ausência de ferramentas no PATH não prova inexistência global.
- Nenhuma instalação, atualização, configuração, projeto ou código foi criado nesta etapa.

Preencher somente com valores verificados. Não incluir senhas, tokens, endereços de rede ou identificadores sensíveis.
