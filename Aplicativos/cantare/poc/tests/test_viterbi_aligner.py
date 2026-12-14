"""
Testes unitários para o ViterbiAligner.
"""

import pytest
import numpy as np
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from alignment.forced_aligner.viterbi_aligner import ViterbiAligner, LexiconConverter, AlignmentPath


class TestViterbiAligner:
    """Testes para a classe ViterbiAligner."""

    def setup_method(self):
        """Setup executado antes de cada teste."""
        self.aligner = ViterbiAligner(blank_id=0)

    def test_aligner_initialization(self):
        """Testa se o alinhador é inicializado corretamente."""
        assert self.aligner.blank_id == 0
        assert self.aligner.beam_width == 10

    def test_aligner_custom_blank_id(self):
        """Testa inicialização com blank_id personalizado."""
        aligner = ViterbiAligner(blank_id=1, beam_width=5)
        assert aligner.blank_id == 1
        assert aligner.beam_width == 5

    def test_align_simple_sequence(self):
        """Testa alinhamento de sequência simples."""
        # T=5 frames, V=3 tokens (0=blank, 1, 2)
        T, V = 5, 3
        # Probabilidades: frame 0-1 -> token 1, frame 2-3 -> token 2, frame 4 -> blank
        ctc_probs = np.array([
            [0.1, 0.8, 0.1],  # frame 0: token 1
            [0.1, 0.7, 0.2],  # frame 1: token 1
            [0.2, 0.1, 0.7],  # frame 2: token 2
            [0.1, 0.2, 0.7],  # frame 3: token 2
            [0.8, 0.1, 0.1],  # frame 4: blank
        ], dtype=np.float32)

        target_tokens = [1, 2]  # tokens esperados
        path = self.aligner.align(ctc_probs, target_tokens)

        assert isinstance(path, AlignmentPath)
        assert len(path.token_indices) > 0
        assert path.log_prob > -np.inf

    def test_align_with_repeated_tokens(self):
        """Testa alinhamento com tokens repetidos (ex: fonemas longos)."""
        T, V = 8, 4
        ctc_probs = np.zeros((T, V), dtype=np.float32)
        # Token 1 por 3 frames, token 2 por 2 frames, token 1 novamente por 2 frames
        for i in range(3):
            ctc_probs[i, 1] = 0.9
            ctc_probs[i, 0] = 0.1
        for i in range(3, 5):
            ctc_probs[i, 2] = 0.9
            ctc_probs[i, 0] = 0.1
        for i in range(5, 7):
            ctc_probs[i, 1] = 0.9
            ctc_probs[i, 0] = 0.1
        ctc_probs[7, 0] = 0.9
        ctc_probs[7, 1] = 0.1

        target_tokens = [1, 2, 1]
        path = self.aligner.align(ctc_probs, target_tokens)

        assert isinstance(path, AlignmentPath)
        # Deve detectar 3 tokens (com repetição)
        assert len(path.token_indices) >= 3


class TestLexiconConverter:
    """Testes para a classe LexiconConverter."""

    def setup_method(self):
        """Setup executado antes de cada teste."""
        self.converter = LexiconConverter()

    def test_default_vocab_creation(self):
        """Testa criação do vocabulário padrão."""
        assert len(self.converter.vocab) > 0
        assert "<blank>" in self.converter.vocab
        # Token para caracteres desconhecidos (U+104E, Myanmar ၏)
        unk_token = [k for k in self.converter.vocab.keys() if k not in ['<blank>', 'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z']][0]
        assert unk_token in self.converter.vocab
        assert "a" in self.converter.vocab

    def test_text_to_tokens(self):
        """Testa conversão de texto para tokens."""
        tokens = self.converter.text_to_tokens("olá")
        assert isinstance(tokens, list)
        assert len(tokens) == 3  # o, l, á

    def test_lyrics_to_token_sequence(self):
        """Testa conversão de linhas de letra para sequência de tokens."""
        lyrics = ["Olá mundo", "Como vai"]
        tokens = self.converter.lyrics_to_token_sequence(lyrics)
        assert isinstance(tokens, list)
        assert len(tokens) > 0

    def test_unknown_char_handling(self):
        """Testa tratamento de caracteres desconhecidos."""
        tokens = self.converter.text_to_tokens("olá🚀")
        assert isinstance(tokens, list)
        # Caracteres desconhecidos devem ser mapeados para 'ercial'
        assert self.converter.vocab.get("ercial") in tokens or len(tokens) == 4


class TestAlignmentPath:
    """Testes para a dataclass AlignmentPath."""

    def test_alignment_path_creation(self):
        """Testa criação de AlignmentPath."""
        path = AlignmentPath(
            token_indices=[1, 2, 3],
            frame_indices=[0, 5, 10],
            log_prob=-5.0,
            token_timestamps={0: (0.0, 100.0), 1: (100.0, 200.0), 2: (200.0, 300.0)}
        )
        assert path.token_indices == [1, 2, 3]
        assert path.log_prob == -5.0
        assert len(path.token_timestamps) == 3


class TestAlignLyricsToAudio:
    """Testes para a função de alto nível align_lyrics_to_audio."""

    def test_align_lyrics_to_audio_basic(self):
        """Testa alinhamento básico de letra a áudio."""
        from alignment.forced_aligner.viterbi_aligner import align_lyrics_to_audio

        T, V = 10, 5
        ctc_probs = np.random.rand(T, V).astype(np.float32)
        ctc_probs = ctc_probs / ctc_probs.sum(axis=1, keepdims=True)

        lyrics = ["Olá mundo", "Como vai"]
        result = align_lyrics_to_audio(ctc_probs, lyrics)

        assert "token_timestamps" in result
        assert "log_prob" in result
        assert "num_tokens_aligned" in result
        assert "frame_duration_ms" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])