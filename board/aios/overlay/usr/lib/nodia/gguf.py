"""Read bounded GGUF v2/v3 metadata; never load tensors or tokenizer arrays."""
import os
import struct
from common import require, tr

FORMATS = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f',
           7: '?', 10: 'Q', 11: 'q', 12: 'd'}
MIB = 1024**2
FIELDS = ('context_length', 'block_count', 'embedding_length', 'attention.head_count',
          'attention.head_count_kv', 'attention.key_length', 'attention.value_length')


def metadata(path):
    error = tr('Métadonnées GGUF invalides ou trop volumineuses', 'Invalid or oversized GGUF metadata')
    with path.open('rb') as f:
        length = os.fstat(f.fileno()).st_size
        end = min(length, 256 * MIB)

        def read(n):
            if n > 4096 or f.tell() + n > end:
                raise ValueError(error)
            data = f.read(n)
            if len(data) != n:
                raise ValueError(error)
            return data

        def scalar(fmt):
            return struct.unpack('<' + fmt, read(struct.calcsize('<' + fmt)))[0]

        def skip(n):
            if n > end - f.tell():
                raise ValueError(error)
            f.seek(n, 1)

        magic, version, tensors, fields = struct.unpack('<4sIQQ', read(24))
        if magic != b'GGUF' or version not in (2, 3) or not tensors or not 0 < fields <= 65536:
            raise ValueError(error)
        info = {}
        tokens_left = 2_000_000
        template = False
        for _ in range(fields):
            key = read(scalar('Q')).decode('utf-8')
            kind = scalar('I')
            if kind == 8:
                size = scalar('Q')
                if key in ('general.architecture', 'tokenizer.ggml.model'):
                    value = read(size).decode('utf-8')
                    if not value.isprintable():
                        raise ValueError(error)
                    info[key] = value
                else:
                    template |= key.startswith('tokenizer.chat_template') and size > 0
                    skip(size)
            elif kind == 9:
                item, count = scalar('I'), scalar('Q')
                if item == 8:
                    tokens_left -= count
                    if tokens_left < 0:
                        raise ValueError(error)
                    for _ in range(count):
                        skip(scalar('Q'))
                elif item in FORMATS:
                    skip(count * struct.calcsize('<' + FORMATS[item]))
                else:
                    raise ValueError(error)
            elif kind in FORMATS:
                value = scalar(FORMATS[kind])
                if key == 'general.file_type' or key.endswith(FIELDS):
                    if type(value) is not int or value < 0 or value > 2**31:
                        raise ValueError(error)
                    info[key] = value
            else:
                raise ValueError(error)
        arch = info.get('general.architecture')
        if not arch or f.tell() + tensors * 24 > length:
            raise ValueError(error)
        result = {field: info.get(arch + '.' + field) for field in FIELDS}
        result.update(arch=arch, weights=length, file_type=info.get('general.file_type'),
                      tokenizer=info.get('tokenizer.ggml.model'), template=template)
        return result


def estimate(info, settings):
    """Conservative planning for dense attention, not an allocation guarantee."""
    context = settings['context']
    limit = info['context_length']
    require(not limit or context <= limit, f'Contexte maximal du modèle : {limit}',
            f'Maximum model context: {limit}')
    heads = info['attention.head_count']
    layers = info['block_count']
    width = info['embedding_length']
    kv_heads = info['attention.head_count_kv'] or heads
    if not all((heads, layers, width, kv_heads)) or width % heads:
        return None
    cells = ((context + 255) // 256) * 256 * settings['parallel']
    kv = 0
    for part, key in [('key', 'kv-k'), ('value', 'kv-v')]:
        dim = info['attention.' + part + '_length'] or width // heads
        fmt = settings[key]
        require(fmt == 'f16' or dim % 32 == 0,
                'Dimension KV incompatible avec la quantification', 'Unsupported quantized KV dimension')
        per_head = dim * 2 if fmt == 'f16' else dim // 32 * {'q8_0': 34, 'q4_0': 18}[fmt]
        kv += layers * cells * kv_heads * per_head
    # Include a runtime allowance and micro-batch scratch; GPU residency and
    # recurrent/hybrid architectures require actual measurement at load time.
    scratch = 128 * MIB + settings['ubatch'] * width * 16
    return dict(kv=kv, scratch=scratch, total=info['weights'] + kv + scratch, cells=cells)


def report(info, settings):
    print(f"GGUF: {info['arch']} | tokenizer={info['tokenizer']} | type={info['file_type']} | "
          f"chat_template={info['template']} | {info['weights']/MIB:.2f} MiB")
    print(f"context={settings['context']} x {settings['parallel']} | train={info['context_length']} | "
          f"layers={info['block_count']} | heads_kv={info['attention.head_count_kv']}")
    plan = estimate(info, settings)
    if plan:
        print(f"KV={plan['kv']/MIB:.2f} MiB | buffers~{plan['scratch']/MIB:.1f} MiB | "
              f"total~{plan['total']/MIB:.1f} MiB | RAM={settings['memory']} MiB")
        if plan['total'] > settings['memory'] * MIB:
            print(tr('Attention : estimation supérieure à la limite RAM ; risque de ralentissement ou d’arrêt.',
                     'Estimate exceeds the RAM limit; risk of slowdown or termination.'))
    else:
        print(tr('Estimation KV indisponible pour cette architecture.', 'KV estimate unavailable for this architecture.'))
