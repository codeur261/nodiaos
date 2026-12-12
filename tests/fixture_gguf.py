"""Build a tiny, deterministic, untrained GGUF only on a disposable test disk."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path('output-cpu/build/llamacpp-v1.1.1/gguf-py').resolve()))
from gguf import GGUFWriter


def create(path):
    rng = np.random.default_rng(42)
    w = GGUFWriter(path, 'llama')
    w.add_name('IAOs offline memory test')
    w.add_context_length(2048)
    w.add_embedding_length(64)
    w.add_block_count(1)
    w.add_head_count(1)
    w.add_head_count_kv(1)
    w.add_feed_forward_length(128)
    w.add_layer_norm_rms_eps(1e-5)
    w.add_tokenizer_model('llama')
    tokens = ['<unk>', '<s>', '</s>'] + [f'<0x{i:02X}>' for i in range(256)] + ['▁']
    w.add_token_list(tokens)
    w.add_token_types([2, 3, 3] + [6] * 256 + [1])
    w.add_token_scores([0.] * len(tokens))
    for name in ['output_norm', 'blk.0.attn_norm', 'blk.0.ffn_norm']:
        w.add_tensor(name + '.weight', np.ones(64, dtype=np.float32))
    for name, shape in [('token_embd', (len(tokens), 64)), ('blk.0.attn_q', (64, 64)),
                        ('blk.0.attn_k', (64, 64)), ('blk.0.attn_v', (64, 64)),
                        ('blk.0.attn_output', (64, 64)), ('blk.0.ffn_gate', (128, 64)),
                        ('blk.0.ffn_up', (128, 64)), ('blk.0.ffn_down', (64, 128))]:
        w.add_tensor(name + '.weight', rng.normal(0., .01, shape).astype(np.float32))
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
