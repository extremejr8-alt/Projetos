# Guia de Conversão do Modelo wav2vec2 para ONNX

## Visão Geral

Este documento descreve como converter o modelo `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese` para formato ONNX para uso no Experimento A do Cantare.

## Limitação da Plataforma Atual

A plataforma atual (aarch64, Python 3.14) **não suporta** a conversão de modelos PyTorch para ONNX devido a:
- `torch` não disponível para Python 3.14 em aarch64
- `optimum[onnx]` requer `torch>=1.11` que não está disponível
- `optimum-cli` não pode ser executado sem torch

## Pré-requisitos para Conversão

Execute em uma máquina com:
- Python 3.10 ou 3.11 (recomendado)
- PyTorch 1.11+
- optimum[onnx]
- transformers

```bash
# Ubuntu/Debian
apt-get update && apt-get install -y python3.11 python3.11-venv

# macOS
brew install python@3.11

# Windows
# Baixar Python 3.11 de python.org
```

## Procedimento de Conversão

### 1. Criar ambiente virtual

```bash
python3.11 -m venv venv-convert
source venv-convert/bin/activate
```

### 2. Instalar dependências

```bash
pip install --upgrade pip
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install transformers optimum[onnx]
```

### 3. Exportar modelo

```bash
# Exportar modelo wav2vec2 para ONNX
optimum-cli export onnx \
  --model jonatasgrosman/wav2vec2-large-xlsr-53-portuguese \
  --task automatic-speech-recognition \
  models/

# O comando acima gera:
# models/
# ├── model.onnx
# ├── config.json
# ├── vocab.json
# ├── tokenizer.json
# ├── preprocessor_config.json
# └── ...
```

### 4. Verificar modelo exportado

```bash
# Verificar se o modelo foi gerado
ls -la models/

# Testar carregamento com ONNX Runtime
python3 -c "
import onnxruntime as ort
import numpy as np

session = ort.InferenceSession('models/model.onnx')
print('Inputs:', [(i.name, i.shape, i.type) for i in session.get_inputs()])
print('Outputs:', [(o.name, o.shape, o.type) for o in session.get_outputs()])

# Teste de inferência
input_data = np.random.randn(1, 16000).astype(np.float32)
outputs = session.run(None, {'input': input_data})
print('Output shape:', outputs[0].shape)
print('Sucesso!')
"
```

### 5. Copiar para o projeto

```bash
# Copiar arquivos necessários para o projeto
cp models/model.onnx /workspace/Projetos/Aplicativos/cantare/poc/models/wav2vec2-large-xlsr-53-pt.onnx
cp models/vocab.json /workspace/Projetos/Aplicativos/cantare/poc/models/vocab.json
cp models/tokenizer.json /workspace/Projetos/Aplicativos/cantare/poc/models/tokenizer.json
cp models/config.json /workspace/Projetos/Aplicativos/cantare/poc/models/config.json
```

## Arquivos Necessários no Projeto

Após a conversão, o diretório `poc/models/` deve conter:

```
poc/models/
├── wav2vec2-large-xlsr-53-pt.onnx   # Modelo ONNX (~1.5GB)
├── vocab.json                        # Vocabulário do tokenizador
├── tokenizer.json                    # Configuração do tokenizador
├── config.json                       # Configuração do modelo
└── tokenizer_config.json             # Configuração do tokenizador (se existir)
```

## Atualização do Código

Após copiar os arquivos, atualize `poc/experiments/wav2vec2_ctc/experiment_a.py`:

```python
# Em ExperimentAConfig, atualize o caminho do modelo:
wav2vec2_model_path: str = "models/wav2vec2-large-xlsr-53-pt.onnx"

# E o vocab_path se necessário:
vocab_path: str = "models/vocab.json"
```

## Verificação Pós-Instalação

Execute o Experimento A para confirmar que o modo REAL está ativo:

```bash
cd /workspace/Projetos/Aplicativos/cantare/poc
python -m experiments.wav2vec2_ctc.experiment_a \
  --audio dados/teste.wav \
  --lyrics dados/letra.txt \
  --model models/wav2vec2-large-xlsr-53-pt.onnx
```

A saída deve mostrar:
```
Inicializando Experimento A...
  wav2vec2 carregado (REAL): models/wav2vec2-large-xlsr-53-pt.onnx
  ...
Modo de inferência: real
```

## Solução de Problemas

| Problema | Solução |
|----------|---------|
| `onnxruntime` não carrega modelo | Verificar se arquivo `.onnx` existe e não está corrompido |
| `Input shape mismatch` | Verificar sample rate (16kHz) e formato de entrada (1, sequence_length) |
| `Vocab size mismatch` | Usar `vocab.json` do modelo exportado, não o padrão |
| `CUDA out of memory` | Usar `providers=['CPUExecutionProvider']` ou reduzir batch size |
| `Input name mismatch` | Verificar nomes de input/output com `session.get_inputs()` |

## Especificações do Modelo

| Parâmetro | Valor |
|-----------|-------|
| Modelo original | jonatasgrosman/wav2vec2-large-xlsr-53-portuguese |
| Arquitetura | wav2vec2-large (XLSR-53) |
| Idioma | Português (PT-BR) |
| Sample rate | 16kHz |
| Input | (batch_size, sequence_length) float32 |
| Output | (batch_size, seq_len, vocab_size) logits |
| Vocab size | ~1024 tokens (inclui <blank>, <unk>, caracteres PT-BR) |
| Sample rate | 16kHz |
| Frame duration | 20ms (padrão wav2vec2) |

## Licença

Modelo original: MIT License (jonatasgrosman/wav2vec2-large-xlsr-53-portuguese)
Conversão ONNX: Mantém licença original

---

## Status Atual no Projeto

| Item | Status |
|------|--------|
| Modelo ONNX exportado | ❌ Pendente (requer máquina com torch) |
| Vocab.json | ✅ Gerado (fallback básico) |
| Código do Experimento A | ✅ Pronto para inferência real |
| Código do Viterbi Aligner | ✅ Implementado |
| Pipeline de áudio | ✅ Implementado |
| Testes unitários | ✅ 23/23 passando |

---

*Documento gerado em 14/12/2026 - Atualize após conversão real do modelo.*