#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from typing import List, Union

# 64 个文件名安全字符
_B64 = tuple("0123456789"
             "abcdefghijkmnpqrstuvwxyz"
             "ABCDEFGHJKLMNPQRSTUVWXYZ"
             "$_@%+-")
_C2B = {c: i for i, c in enumerate(_B64)}
_B2C = {i: c for i, c in enumerate(_B64)}

# ----------- 分组：方向 + strict + maxLevel -----------
def _group(s: str,
           trunc: int,
           direction: str = 'left',
           strict: bool = False,
           maxLevel: int = 0) -> List[str]:
    if trunc <= 0:
        return [s]
    max_last = trunc if strict else trunc * 2

    # 1. 切分 + 小尾巴合并
    if direction == 'left':
        parts = [s[i:i + trunc] for i in range(0, len(s), trunc)]
        if parts and len(parts[-1]) <= max_last and len(parts) > 1:
            parts[-2] += parts[-1]
            parts.pop()
    else:  # right
        parts = []
        end = len(s)
        while end > 0:
            start = max(0, end - trunc)
            parts.append(s[start:end])
            end = start
        parts.reverse()
        if parts and len(parts[0]) <= max_last and len(parts) > 1:
            parts[1] = parts[0] + parts[1]
            parts.pop(0)

    # 2. maxLevel 合并（方向敏感）
    if maxLevel > 0 and len(parts) > maxLevel:
        if direction == 'left':
            tail = ''.join(parts[maxLevel - 1:])
            parts[maxLevel - 1:] = [tail]
        else:  # right
            head = ''.join(parts[:len(parts) - maxLevel + 1])
            parts[:len(parts) - maxLevel + 1] = [head]
    return parts

# ---------- 128 bit 方向敏感 ----------
def _encode_128(b: bytes, trunc: int, direction: str, strict: bool, maxLevel: int) -> List[str]:
    v = int.from_bytes(b, 'big')
    need_pad = 4                          # 128 → 132 bit
    if direction == 'left':
        # pad 在高位（左侧），数据在低位，不左移
        pass
    else:   # right
        # pad 在低位（右侧），数据在高位，左移
        v <<= need_pad
    chars = [_B2C[(v >> (6 * i)) & 0x3F] for i in range(21, -1, -1)]
    return _group(''.join(chars), trunc, direction, strict, maxLevel)

def _decode_128(raw: str, direction: str = 'left') -> bytes:
    n = 0
    for ch in raw:
        n = n * 64 + _C2B[ch]
    if direction == 'left':
        # pad 在高位，数据在低位，直接取低128位
        return (n & ((1 << 128) - 1)).to_bytes(16, 'big')
    else:  # right
        # pad 在低位，数据在高位，右移去掉pad
        return (n >> 4).to_bytes(16, 'big')

# ---------- 256 bit 方向敏感 ----------
def _encode_256(b: bytes, trunc: int, direction: str, strict: bool, maxLevel: int) -> List[str]:
    v = int.from_bytes(b, 'big')
    need_pad = 2                          # 256 → 258 bit
    if direction == 'left':
        # pad 在高位（左侧），数据在低位，不左移
        pass
    else:  # right  
        # pad 在低位（右侧），数据在高位，左移
        v <<= need_pad
    chars = [_B2C[(v >> (6 * i)) & 0x3F] for i in range(42, -1, -1)]
    return _group(''.join(chars), trunc, direction, strict, maxLevel)

def _decode_256(raw: str, direction: str = 'left') -> bytes:
    n = 0
    for ch in raw:
        n = n * 64 + _C2B[ch]
    if direction == 'left':
        # pad 在高位，数据在低位，直接取低256位
        return (n & ((1 << 256) - 1)).to_bytes(32, 'big')
    else:  # right
        # pad 在低位，数据在高位，右移去掉pad
        return (n >> 2).to_bytes(32, 'big')

# ---------- 变长通用方向敏感 ----------
def _encode_var(data: bytes, trunc: int, direction: str, strict: bool, maxLevel: int) -> List[str]:
    from io import StringIO
    out = StringIO()
    buf = bits = 0
    for byte in data:
        buf = (buf << 8) | byte
        bits += 8
        while bits >= 6:
            bits -= 6
            out.write(_B2C[(buf >> bits) & 0x3F])
    pad_bits = (6 - bits) % 6 if bits > 0 else 0
    if pad_bits or bits > 0:
        if direction == 'left':
            # pad 在高位（左侧）：先 flush 剩余低位，左移补高位
            if bits > 0:
                out.write(_B2C[((buf << (6 - bits)) & 0x3F)])
        else:  # right
            # pad 在低位（右侧）：直接写剩余位，低位自然为0
            if bits > 0:
                out.write(_B2C[(buf << (6 - bits)) & 0x3F])
    out.write(_B2C[pad_bits])        # 记录 pad 长度
    return _group(out.getvalue(), trunc, direction, strict, maxLevel)

def _decode_var(raw: str, direction: str = 'left') -> bytes:
    pad_code = _C2B[raw[-1]]
    body = raw[:-1]
    total_bits = len(body) * 6 - pad_code
    if total_bits <= 0:
        return b''
    n = 0
    for ch in body:
        n = n * 64 + _C2B[ch]

    if direction == 'left':
        # pad 在高位，右移去掉高位pad
        return (n >> pad_code).to_bytes((total_bits + 7) // 8, 'big')
    else:  # right
        # pad 在低位，直接取高位有效数据
        return (n >> pad_code).to_bytes((total_bits + 7) // 8, 'big')

# ----------- 统一编码入口 -----------
def encode_fname_safe(data: bytes,
                      trunc: int = 0,
                      direction: str = 'left',
                      strict: bool = False,
                      maxLevel: int = 0) -> List[str]:
    n = len(data)
    if n == 16:                      # 128 bit
        return _encode_128(data, trunc, direction, strict, maxLevel)
    if n == 32:                      # 256 bit
        return _encode_256(data, trunc, direction, strict, maxLevel)
    if n > 256 * 1024:
        raise ValueError("data > 256 KiB")
    return _encode_var(data, trunc, direction, strict, maxLevel)



# ----------- 统一解码入口 -----------
def decode_fname_safe(txt: Union[List[str], str],
                      direction: str = 'left') -> bytes:
    raw = ''.join(txt) if isinstance(txt, list) else txt
    if len(raw) == 22:               # 128 bit
        return _decode_128(raw, direction)
    if len(raw) == 43:               # 256 bit
        return _decode_256(raw, direction)
    return _decode_var(raw, direction)



# ---------------- test ----------------
if __name__ == '__main__':
    import hashlib, os

    d256 = hashlib.sha256(os.urandom(55)).digest()
    trunc = 8
    print("=== 256-bit (43 chars) ===")
    print("d256 hex:", d256.hex())
    print("left+strict :", encode_fname_safe(d256, trunc=trunc, strict=True))
    print("left+noLimit:", encode_fname_safe(d256, trunc=trunc, strict=False,maxLevel=1))
    print("right+strict:", encode_fname_safe(d256, trunc=trunc, direction='right', strict=True))
    print("left+maxL=3 :", encode_fname_safe(d256, trunc=trunc, maxLevel=3, strict=True))
    print("file hash: ", encode_fname_safe(d256,trunc=5,maxLevel=4))

    big = os.urandom(55)          # ~100 字符
    print("\n=== 100 字符，trunc=9 ===")
    print("left+strict :", encode_fname_safe(big, trunc=9, strict=True))
    print("left+noLimit:", encode_fname_safe(big, trunc=9, strict=False))
    print("left+maxL=5 :", encode_fname_safe(big, trunc=9, maxLevel=5,direction='right', strict=True))

    # round-trip 校验
    big = os.urandom(55)          # ~100 字符
    dec = decode_fname_safe(encode_fname_safe(big, trunc=9, maxLevel=5,direction='right', strict=True), direction='right')
    print("big round-trip ok:", dec == big)
    
    # 128位测试
    d128 = os.urandom(16)
    enc128_left = encode_fname_safe(d128, direction='left')
    dec128_left = decode_fname_safe(enc128_left, direction='left')
    enc128_right = encode_fname_safe(d128, direction='right')
    dec128_right = decode_fname_safe(enc128_right, direction='right')
    print("128 left round-trip ok:", dec128_left == d128)
    print("128 right round-trip ok:", dec128_right == d128)
    
    # 256位测试
    params = dict(trunc=11, direction='right', maxLevel=3, strict=False)
    enc = encode_fname_safe(d256, **params)
    dec = decode_fname_safe(enc, direction='right')
    print("256 right round-trip ok:", dec == d256)