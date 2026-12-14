"""
Implementação de referência do Forced Alignment via Viterbi.

Este módulo implementa o algoritmo Viterbi para alinhamento forçado
de uma sequência de tokens/fonemas conhecida (letra) a probabilidades
CTC emitidas por um modelo acústico (wav2vec2).

Uso:
    - Modelo acústico emite logits/probs por frame (T x V)
    - Lexicon converte letra em sequência de tokens alvo
    - Viterbi encontra o melhor caminho no grafo de alinhamento
"""

import numpy as np
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
import json


@dataclass
class AlignmentPath:
    """Caminho de alinhamento resultante do Viterbi."""
    token_indices: List[int]          # Índice do token alvo por frame
    frame_indices: List[int]          # Frame de áudio correspondente
    log_prob: float                   # Log-probabilidade do caminho
    token_timestamps: Dict[int, Tuple[float, float]]  # token_idx -> (inicio_ms, fim_ms)


class ViterbiAligner:
    """
    Alinhador forçado via algoritmo Viterbi para CTC.
    
    Grafo: estados = tokens da letra (incluindo blank)
    Transições: ficar no mesmo token, avançar para próximo, pular blank
    Emissão: probabilidade CTC do modelo acústico
    """

    def __init__(self, blank_id: int = 0, beam_width: int = 10):
        self.blank_id = blank_id
        self.beam_width = beam_width

    def align(self,
              ctc_probs: np.ndarray,           # (T, V) - probabilidades por frame
              target_tokens: List[int],        # Sequência de tokens da letra
              frame_duration_ms: float = 20.0  # Duração de cada frame em ms
              ) -> AlignmentPath:
        """
        Executa alinhamento Viterbi.
        
        Args:
            ctc_probs: Probabilidades CTC (T frames x V vocab)
            target_tokens: Tokens da letra (sem blanks)
            frame_duration_ms: Duração de cada frame CTC
            
        Returns:
            AlignmentPath com timestamps por token
        """
        T, V = ctc_probs.shape
        N = len(target_tokens)

        # Estados: 0 = blank, 1..N = tokens alvo
        # Permitir repetições de tokens (para fonemas longos)
        # Grafo expandido: cada token pode ser repetido
        
        # Construir sequência expandida com blanks entre tokens
        # Ex: [t1, t2, t3] -> [blank, t1, blank, t2, blank, t3, blank]
        expanded_tokens = [self.blank_id]
        for t in target_tokens:
            expanded_tokens.append(t)
            expanded_tokens.append(self.blank_id)
        
        S = len(expanded_tokens)  # Número de estados no grafo expandido

        # Log-probabilidades para estabilidade numérica
        log_probs = np.log(ctc_probs + 1e-10)  # (T, V)

        # DP table: dp[t][s] = max log-prob de estar no estado s no frame t
        dp = np.full((T, S), -np.inf)
        backptr = np.full((T, S), -1, dtype=int)

        # Inicialização (frame 0)
        for s in range(S):
            token = expanded_tokens[s]
            if token < V:
                dp[0, s] = log_probs[0, token]

        # Transições permitidas no grafo expandido:
        # - Ficar no mesmo estado (self-loop)
        # - Avançar para próximo estado
        # - Pular um estado (para permitir duração variável)
        for t in range(1, T):
            for s in range(S):
                token = expanded_tokens[s]
                if token >= V:
                    continue

                # Melhor transição para estado s
                best_prev = -np.inf
                best_prev_s = -1

                # Self-loop
                if dp[t-1, s] > best_prev:
                    best_prev = dp[t-1, s]
                    best_prev_s = s

                # Avançar de s-1
                if s > 0 and dp[t-1, s-1] > best_prev:
                    best_prev = dp[t-1, s-1]
                    best_prev_s = s-1

                # Pular de s-2 (permite pular blank)
                if s > 1 and dp[t-1, s-2] > best_prev:
                    best_prev = dp[t-1, s-2]
                    best_prev_s = s-2

                if best_prev > -np.inf:
                    dp[t, s] = best_prev + log_probs[t, token]
                    backptr[t, s] = best_prev_s

        # Encontrar melhor estado final
        best_final_s = np.argmax(dp[T-1, :])
        best_log_prob = dp[T-1, best_final_s]

        # Backtrack
        path_states = [best_final_s]
        for t in range(T-1, 0, -1):
            prev_s = backptr[t, path_states[-1]]
            if prev_s >= 0:
                path_states.append(prev_s)
            else:
                path_states.append(path_states[-1])  # fallback
        path_states.reverse()

        # Converter estados para tokens alvo e timestamps
        token_indices = []
        frame_indices = []
        for t, s in enumerate(path_states):
            token = expanded_tokens[s]
            if token != self.blank_id:
                token_indices.append(token)
                frame_indices.append(t)

        # Agrupar frames consecutivos do mesmo token
        token_timestamps = {}
        if token_indices:
            current_token = token_indices[0]
            start_frame = frame_indices[0]
            token_count = 0

            for i in range(1, len(token_indices)):
                if token_indices[i] != current_token:
                    # Finalizar token anterior
                    end_frame = frame_indices[i-1]
                    token_timestamps[token_count] = (
                        start_frame * frame_duration_ms,
                        (end_frame + 1) * frame_duration_ms
                    )
                    # Iniciar novo token
                    current_token = token_indices[i]
                    start_frame = frame_indices[i]
                    token_count += 1

            # Último token
            end_frame = frame_indices[-1]
            token_timestamps[token_count] = (
                start_frame * frame_duration_ms,
                (end_frame + 1) * frame_duration_ms
            )

        return AlignmentPath(
            token_indices=token_indices,
            frame_indices=frame_indices,
            log_prob=best_log_prob,
            token_timestamps=token_timestamps
        )


class LexiconConverter:
    """Converte letra em sequência de tokens para alinhamento."""

    def __init__(self, vocab_path: str = None):
        """
        vocab_path: Caminho para vocab.json do modelo (token -> id)
        Se None, usa mapeamento simples de caracteres.
        """
        self.vocab = {}
        self.id_to_token = {}
        if vocab_path:
            self.load_vocab(vocab_path)
        else:
            self._build_default_vocab()

    def load_vocab(self, vocab_path: str):
        with open(vocab_path, 'r', encoding='utf-8') as f:
            vocab_data = json.load(f)
        # Assumir formato {token: id} ou lista de tokens
        if isinstance(vocab_data, dict):
            self.vocab = vocab_data
        elif isinstance(vocab_data, list):
            self.vocab = {token: i for i, token in enumerate(vocab_data)}
        self.id_to_token = {v: k for k, v in self.vocab.items()}

    def _build_default_vocab(self):
        """Vocabulário padrão para PT-BR (caracteres + tokens especiais)."""
        # Caracteres básicos PT-BR
        chars = "abcdefghijklmnopqrstuvwxyzàáâãéêíóôõúüçABCDEFGHIJKLMNOPQRSTUVWXYZÀÁÂÃÉÊÍÓÔÕÚÜÇ0123456789.,!?;:'\"()[]{} "
        tokens = ["<blank>", "<unk>"] + list(chars)
        self.vocab = {token: i for i, token in enumerate(tokens)}
        self.id_to_token = {i: token for i, token in enumerate(tokens)}

    def text_to_tokens(self, text: str) -> List[int]:
        """Converte texto em IDs de tokens."""
        tokens = []
        for char in text.lower():
            if char in self.vocab:
                tokens.append(self.vocab[char])
            else:
                tokens.append(self.vocab.get("<unk>", 1))
        return tokens

    def lyrics_to_token_sequence(self, lyrics_lines: List[str]) -> List[int]:
        """Converte linhas da letra em sequência de tokens contígua."""
        all_tokens = []
        for line in lyrics_lines:
            line_tokens = self.text_to_tokens(line)
            all_tokens.extend(line_tokens)
            # Adicionar separador de linha (espaço)
            all_tokens.append(self.vocab.get(" ", self.vocab.get("<unk>", 1)))
        return all_tokens


def align_lyrics_to_audio(ctc_probs: np.ndarray,
                          lyrics_lines: List[str],
                          vocab_path: str = None,
                          frame_duration_ms: float = 20.0) -> Dict:
    """
    Função de alto nível para alinhar letra a áudio via CTC + Viterbi.
    
    Returns:
        Dict com timestamps por linha e palavra, confidence, etc.
    """
    lexicon = LexiconConverter(vocab_path)
    target_tokens = lexicon.lyrics_to_token_sequence(lyrics_lines)

    aligner = ViterbiAligner()
    path = aligner.align(ctc_probs, target_tokens, frame_duration_ms)

    # Converter timestamps de token para linha/palavra
    # (implementação simplificada - expandir conforme necessário)
    result = {
        "token_timestamps": path.token_timestamps,
        "log_prob": path.log_prob,
        "num_tokens_aligned": len(path.token_indices),
        "frame_duration_ms": frame_duration_ms
    }

    return result


if __name__ == "__main__":
    # Teste rápido
    print("ViterbiAligner carregado.")
    print("Classes: ViterbiAligner, LexiconConverter")
    print("Função: align_lyrics_to_audio")