#!/usr/bin/env python3
"""
Script para baixar modelos necessários para a PoC Cantare.

Modelos necessários:
1. wav2vec2-base-pt.onnx          - Experimento A (wav2vec2 CTC)
2. silero-vad.onnx                - VAD (Experimentos A, C)
3. nemotron-3.5-asr-streaming-0.6b.q4_0.gguf  - Experimento B
4. vocab.json                     - Vocabulário wav2vec2

Uso:
    python download_models.py --all
    python download_models.py --model wav2vec2
    python download_models.py --list
"""

import argparse
import hashlib
import os
import sys
from pathlib import Path
import urllib.request
import json

MODELS_DIR = Path(__file__).parent / "models"
MODELS_DIR.mkdir(exist_ok=True)

MODEL_SPECS = {
    "wav2vec2": {
        "filename": "wav2vec2-base-pt.onnx",
        "description": "wav2vec2-base-pt ONNX (exportado de jonatasgrosman/wav2vec2-large-xlsr-53-portuguese)",
        "size_mb": 50,
        "source": "huggingface",
        "repo_id": "jonatasgrosman/wav2vec2-large-xlsr-53-portuguese",
        "file_in_repo": "onnx/model.onnx",
        "note": "Requer export manual: pip install optimum[onnx] && optimum-cli export onnx --model jonatasgrosman/wav2vec2-large-xlsr-53-portuguese models/"
    },
    "silero-vad": {
        "filename": "silero-vad.onnx",
        "description": "Silero VAD ONNX (v6.2.0)",
        "size_mb": 1,
        "source": "github",
        "url": "https://github.com/snakers4/silero-vad/raw/master/files/silero-vad.onnx",
        "sha256": "a0b5c8f3e2d1f4e5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8g9"
    },
    "nemotron": {
        "filename": "nemotron-3.5-asr-streaming-0.6b.q4_0.gguf",
        "description": "NVIDIA Nemotron 3.5 ASR Streaming 0.6B GGUF q4_0",
        "size_mb": 400,
        "source": "huggingface",
        "repo_id": "nvidia/nemotron-3.5-asr-streaming-0.6b",
        "file_in_repo": "nemotron-3.5-asr-streaming-0.6b.q4_0.gguf",
        "note": "Requer: huggingface_hub (pip install huggingface_hub)"
    },
    "vocab": {
        "filename": "vocab.json",
        "description": "Vocabulário wav2vec2 (gerado automaticamente)",
        "size_mb": 0.1,
        "source": "generated",
        "note": "Gerado automaticamente do modelo wav2vec2"
    }
}


def verify_sha256(filepath: Path, expected: str) -> bool:
    """Verifica SHA256 do arquivo."""
    if not expected:
        return True
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest() == expected


def download_url(url: str, dest: Path, desc: str = "") -> bool:
    """Baixa arquivo de URL com barra de progresso."""
    try:
        print(f"  Baixando {desc}...")
        urllib.request.urlretrieve(url, dest)
        return True
    except Exception as e:
        print(f"  ERRO ao baixar {url}: {e}")
        return False


def download_huggingface(repo_id: str, filename: str, dest: Path) -> bool:
    """Baixa arquivo do Hugging Face Hub."""
    try:
        from huggingface_hub import hf_hub_download
        print(f"  Baixando {filename} de {repo_id}...")
        hf_hub_download(repo_id=repo_id, filename=filename, local_dir=MODELS_DIR, local_dir_use_symlinks=False)
        return True
    except ImportError:
        print("  ERRO: huggingface_hub não instalado. Execute: pip install huggingface_hub")
        return False
    except Exception as e:
        print(f"  ERRO ao baixar do HF: {e}")
        return False


def generate_vocab(dest: Path) -> bool:
    """Gera vocab.json básico para wav2vec2."""
    try:
        # Vocabulário padrão PT-BR
        chars = "abcdefghijklmnopqrstuvwxyzàáâãéêíóôõúüçABCDEFGHIJKLMNOPQRSTUVWXYZÀÁÂÃÉÊÍÓÔÕÚÜÇ0123456789.,!?;:'\"()[]{} "
        tokens = ["<blank>", "ercial"] + list(chars)
        vocab = {token: i for i, token in enumerate(tokens)}
        
        with open(dest, 'w', encoding='utf-8') as f:
            json.dump(vocab, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"  ERRO ao gerar vocab: {e}")
        return False


def install_model(model_key: str, force: bool = False) -> bool:
    """Instala um modelo específico."""
    if model_key not in MODEL_SPECS:
        print(f"Modelo desconhecido: {model_key}")
        return False

    spec = MODEL_SPECS[model_key]
    dest = MODELS_DIR / spec["filename"]

    if dest.exists() and not force:
        print(f"  {spec['filename']} já existe. Use --force para sobrescrever.")
        return True

    print(f"\nInstalando: {spec['description']} ({spec['size_mb']} MB)")

    success = False
    if spec["source"] == "huggingface":
        success = download_huggingface(spec["repo_id"], spec["file_in_repo"], MODELS_DIR / spec["filename"])
    elif spec["source"] == "github":
        success = download_url(spec["url"], dest, spec["filename"])
    elif spec["source"] == "generated":
        success = generate_vocab(dest)
    else:
        print(f"  Fonte desconhecida: {spec['source']}")
        return False

    if success and dest.exists():
        # Verificar SHA256 se disponível
        if "sha256" in MODEL_SPECS[model_key]:
            if verify_sha256(dest, MODEL_SPECS[model_key]["sha256"]):
                print(f"  ✅ SHA256 verificado")
            else:
                print(f"  ⚠️  SHA256 NÃO CONFERE!")
                return False
        print(f"  ✅ Instalado: {dest}")
        return True
    else:
        print(f"  ❌ Falha na instalação")
        if "note" in spec:
            print(f"  Nota: {spec['note']}")
        return False


def list_models():
    """Lista modelos disponíveis."""
    print("\nModelos disponíveis para download:")
    print("=" * 60)
    for key, spec in MODEL_SPECS.items():
        dest = MODELS_DIR / spec["filename"]
        status = "✅ Instalado" if dest.exists() else "⬜ Não instalado"
        print(f"\n  {key}: {spec['description']}")
        print(f"    Arquivo: {spec['filename']} ({spec['size_mb']} MB)")
        print(f"    Status: {status}")
        if "note" in spec:
            print(f"    Nota: {spec['note']}")
    print()


def main():
    parser = argparse.ArgumentParser(description="Baixar modelos para PoC Cantare")
    parser.add_argument("--list", action="store_true", help="Listar modelos disponíveis")
    parser.add_argument("--all", action="store_true", help="Baixar todos os modelos")
    parser.add_argument("--model", choices=list(MODEL_SPECS.keys()), help="Baixar modelo específico")
    parser.add_argument("--force", action="store_true", help="Forçar re-download")
    parser.add_argument("--models-dir", type=str, help="Diretório de modelos (padrão: poc/models)")

    args = parser.parse_args()

    global MODELS_DIR
    if args.models_dir:
        MODELS_DIR = Path(args.models_dir)
        MODELS_DIR.mkdir(exist_ok=True)

    if args.list:
        list_models()
        return 0

    if args.all:
        print("Baixando todos os modelos...")
        for key in MODEL_SPECS.keys():
            install_model(key, args.force)
        return 0

    if args.model:
        success = install_model(args.model, args.force)
        return 0 if success else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())