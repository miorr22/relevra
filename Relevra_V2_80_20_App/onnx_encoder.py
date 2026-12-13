"""CPU inference for the pinned MiniLM encoder without importing PyTorch."""

from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from extract_features import token_chunks


class ChunkTokenizer:
    """Expose the tokenizer operations used by the shared chunking function."""

    is_fast = True

    def __init__(self, tokenizer):
        self.tokenizer = tokenizer
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()

    def num_special_tokens_to_add(self, pair=False):
        return self.tokenizer.num_special_tokens_to_add(pair)

    def __call__(self, text, *, add_special_tokens, truncation, return_offsets_mapping, verbose):
        encoding = self.tokenizer.encode(text, add_special_tokens=add_special_tokens)
        return {"offset_mapping": encoding.offsets}

    def encode(self, text, *, add_special_tokens, truncation, verbose):
        return self.tokenizer.encode(text, add_special_tokens=add_special_tokens).ids


class OnnxEncoder:
    max_seq_length = 256

    def __init__(self, directory):
        directory = Path(directory)
        tokenizer_path = str(directory / "tokenizer.json")
        self.tokenizer = ChunkTokenizer(Tokenizer.from_file(tokenizer_path))
        self.batch_tokenizer = Tokenizer.from_file(tokenizer_path)
        self.batch_tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.batch_tokenizer.enable_truncation(max_length=self.max_seq_length)

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        self.session = ort.InferenceSession(
            str(directory / "encoder.onnx"), sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.input_names = {value.name for value in self.session.get_inputs()}

    def embed(self, text):
        chunks = token_chunks(text, self)
        embeddings = []
        for start in range(0, len(chunks), 2):
            batch = self.batch_tokenizer.encode_batch([
                chunk.strip() for chunk in chunks[start:start + 2]
            ])
            attention = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
            values = {
                "input_ids": np.asarray([item.ids for item in batch], dtype=np.int64),
                "token_type_ids": np.asarray([item.type_ids for item in batch], dtype=np.int64),
                "attention_mask": attention,
            }
            tokens = self.session.run(
                ["last_hidden_state"],
                {name: values[name] for name in self.input_names},
            )[0]
            mask = attention.astype(np.float32)[..., None]
            pooled = (tokens * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1.0)
            norms = np.linalg.norm(pooled, axis=1, keepdims=True)
            embeddings.append(pooled / np.maximum(norms, 1e-12))
        return np.concatenate(embeddings)
