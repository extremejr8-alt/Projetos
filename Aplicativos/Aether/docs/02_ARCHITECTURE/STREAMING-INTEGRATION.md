# Streaming Integration — Sunshine + Moonlight

Links: [[HOME]] · [[02_ARCHITECTURE/SYSTEM-ARCHITECTURE]] · [[02_ARCHITECTURE/ANDROID-ARCHITECTURE]] · [[03_ENGINEERING/TEST-STRATEGY]] · [[06_DECISIONS/ADR-INDEX]]

> Streaming é uma das modalidades do Aether, não o mecanismo universal para todos os aplicativos. Integração e licença ainda precisam ser validadas.

## Objetivo

Fornecer streaming interativo de jogos e aplicativos gráficos do PC para Aether Mobile, mantendo a experiência de console. Desktop completo também deve estar disponível como alternativa.

## Papéis pretendidos

- Sunshine: servidor/captura/codificação no Windows, sujeito a compatibilidade.
- Moonlight: cliente/protocolo e referência de streaming, sujeito a integração e licença.
- Aether Mobile: experiência de console e apresentação do stream.
- Aether Host/Core: catálogo, autorização, estado e coordenação; não presumir APIs Sunshine não documentadas.

## Estratégia de validação

1. Verificar requisitos oficiais da versão Sunshine pretendida e compatibilidade com Windows disponível.
2. Mapear documentação, API e fluxo de pairing.
3. Inspecionar repositórios oficiais e licença da versão exata.
4. Avaliar incorporação no Aether versus cliente separado.
5. Avaliar obrigações GPL-3.0 e distribuição antes de decidir.
6. Construir prova de conceito isolada somente após aprovação de etapa.
7. Testar vídeo, áudio, input, decoder, gamepad e lifecycle em Android real.
8. Medir latência, estabilidade e consumo.
9. Documentar commit/tag, versão e configuração reproduzível.

## Não presumir

- Que existe SDK independente estável.
- Que integração é apenas chamar uma função.
- Que Sunshine atual é compatível com o Windows instalado.
- Que qualquer decoder suporta todos os codecs/resoluções.
- Que a licença permite distribuir binário fechado sem obrigações.
- Que streaming é adequado para terminais ou interfaces web.

## Métricas

Resolução, FPS, bitrate, frame drops, latência de rede, encode/decode, A/V sync, uso CPU/GPU, estabilidade e comportamento após interrupção.

## Referências oficiais a verificar

- https://github.com/moonlight-stream/moonlight-android
- https://github.com/LizardByte/Sunshine
- https://moonlight-stream.org/
- https://docs.lizardbyte.dev/projects/sunshine/

Registrar data de consulta, commit/tag, versão e licença efetivamente aplicável.
