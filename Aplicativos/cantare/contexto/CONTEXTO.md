# CONTEXTO.md — Cantare

## Nome e Propósito

**Cantare** — Aplicativo de acompanhamento vocal inteligente para cantores.

**Propósito:** Permitir que cantores se apresentem sem preocupação com virar páginas ou acompanhar letras manualmente. O aplicativo "escuta" a voz da cantora via microfone e sincroniza automaticamente o texto exibido, acompanhando variações naturais da performance.

## Problema que Pretende Resolver

Durante apresentações ao vivo, cantores enfrentam:
- Necessidade de virar páginas de partituras/letras manualmente.
- Dependência de terceiros para operar telões ou aplicativos.
- Perda de foco na performance para acompanhar texto estático.
- Impossibilidade de lidar com improvisações, repetições ou mudanças de tempo espontâneas.

O Cantare resolve isso tornando o acompanhamento **automático, reativo e resiliente a variações**.

## Público-Alvo

- Cantores solos (profissionais e amadores).
- Vocalistas em bandas, corais, musicais.
- Professores de canto e alunos em prática de performance.
- Qualquer pessoa que cante com acompanhamento de letra em apresentações.

## Visão Geral do Funcionamento

1. **Importação:** Usuário importa letras (arquivo de texto, PDF, formatos padrão como ChordPro, MusicXML).
2. **Biblioteca:** Músicas organizadas com metadados (título, artista, tom, andamento, estrutura).
3. **Modo Apresentação:** Tela cheia com letra grande, alto contraste.
4. **Acompanhamento:** Microfone captura áudio → Processamento local → Identifica posição na letra → Atualiza exibição (scroll, destaque, página).
5. **Resiliência:** Sistema detecta e adapta a repetições, saltos, prolongamentos, improvisações, ruído de instrumentos.

## Objetivos do Projeto

1. **Confiabilidade** — Acompanhamento preciso em condições reais de palco.
2. **Funcionamento offline** — Zero dependência de internet durante apresentação.
3. **Latência imperceptível** — Atualização visual sincronizada com a voz (< 200ms).
4. **Usabilidade** — Interface simples, foco na performance, configuração mínima.
5. **Portabilidade** — Dispositivos móveis comuns (smartphones, tablets).

## Restrições Conhecidas

| Restrição | Impacto |
|-----------|---------|
| Reconhecimento de fala **cantada** é significativamente mais difícil que fala falada | Melodia, vibrato, prolongamentos, ataques suaves confundem ASR convencional |
| Latência de processamento em dispositivo móvel | Deve rodar em CPU/GPU de smartphones sem server |
| Ruído ambiente (banda, plateia, monitor de palco) | Microfone capta mais que a voz da cantora |
| Variação individual de voz, dicção, técnica | Calibração ou adaptação pode ser necessária |
| Diferentes idiomas, sotaques, estilos musicais | Modelo deve generalizar ou ser configurável |
| Bateria e aquecimento em uso contínuo | Processamento eficiente obrigatório |

## Estado Atual do Desenvolvimento

- **Fase:** Planejamento inicial / Preparação da infraestrutura.
- **Estrutura de diretórios:** Criada.
- **Documentação de contexto:** Criada (este arquivo + STATUS, ROADMAP, REQUISITOS, ARQUITETURA, DECISOES, PENDENCIAS).
- **Código:** Nenhum.
- **Prova de conceito:** Não iniciada.
- **Tecnologias definidas:** Nenhuma (em avaliação).
- **Próximo marco:** Validação técnica de reconhecimento vocal cantado.