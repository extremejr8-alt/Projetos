# Revisão da Vault Obsidian — Project Aether 2.0

**Data:** 2026-12-01  
**Escopo:** revisão documental da Vault enviada em `aether.zip` e alinhamento com as decisões de produto consolidadas em 2026-12-01.  
**Tipo de trabalho:** documentação; nenhum código de produto, configuração do Windows, rede, BIOS/UEFI ou dispositivo foi alterado.

## Diagnóstico

A Vault já tinha uma estrutura organizada e documentação técnica relevante: identidade, estado, próximos passos, requisitos, arquitetura Android/Windows, rede/WoL, streaming, engenharia, inventário, handoff, decisões e uma investigação extensa de desconexões.

O principal problema era a divergência de escopo: a documentação descrevia o Aether principalmente como um console remoto de jogos, enquanto a direção atual aprovada inclui uma biblioteca de aplicativos e experiências remotas diferentes por tipo de conteúdo. Também faltava registrar de forma normativa o protocolo solicitado pelo responsável: cada etapa começa com um plano para aprovação; implementação só depois de aprovação explícita.

## Alterações realizadas

- Atualizada a identidade do produto para console remoto unificado de jogos e aplicativos.
- Atualizados requisitos funcionais e arquitetura conceitual.
- Registrado o fluxo de inicialização condicional e os estados de falha.
- Registrado o J4 como relay opcional, não dependência obrigatória.
- Documentadas as experiências de terminal persistente, interface web, streaming gráfico/jogos e desktop remoto.
- Criado plano mestre de desenvolvimento em 12 etapas.
- Reforçado o protocolo de plano/aprovação/execução/testes/relatório.
- Atualizados README, HOME, CLAUDE.md, manual de IA, estado, próximos passos e handoff.
- Criado ADR-0008 para a direção de produto unificada.
- Mantidos relatórios técnicos históricos e a investigação de streaming; não foram apagados nem reescritos como fatos atuais.
- Preservado o inventário de ambiente como fotografia datada de 2026-11-10; seus dados devem ser revalidados quando necessário.

## Limites

- O ZIP continha a Vault Obsidian, não o repositório de código do aplicativo. Não foi possível auditar código-fonte do Aether nesta tarefa.
- Não foi executada auditoria nova no Windows.
- Não foram instalados nem configurados Sunshine, Moonlight, Tailscale, J4 ou SDKs.
- Wake-on-LAN, streaming, sessões persistentes e integrações Claude/Codex/9Router continuam não validados.
- As tecnologias candidatas continuam sujeitas a prova de conceito e aprovação técnica.

## Próxima ação

Aguardar o responsável iniciar a Etapa 1. A IA deve apresentar um plano detalhado de auditoria do repositório e ambiente, aguardar aprovação e só então executar.
