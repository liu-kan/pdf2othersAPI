"""
哈希工具测试
"""
import tempfile
from pathlib import Path

import pytest

from app.core.hash_utils import HashCalculator


def test_calculate_sha256():
    """测试SHA256哈希计算"""
    # 创建临时文件
    with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
        test_content = b"Hello, World!"
        tmp_file.write(test_content)
        tmp_file.flush()
        
        # 计算哈希
        sha256_hash = HashCalculator.calculate_sha256(tmp_file.name)
        
        # 验证结果
        expected_hash = "dffd6021bb2bd5b0af676290809ec3a53191dd81c7f70a4b28688a362182986f"
        assert sha256_hash == expected_hash
        
        # 清理
        Path(tmp_file.name).unlink()


def test_calculate_content_hashes():
    """测试内容哈希计算"""
    test_content = b"Hello, World!"
    
    blake3_hash, sha256_hash = HashCalculator.calculate_content_hashes(test_content)
    
    # 验证SHA256
    expected_sha256 = "dffd6021bb2bd5b0af676290809ec3a53191dd81c7f70a4b28688a362182986f"
    assert sha256_hash == expected_sha256
    
    # BLAKE3哈希应该是64个字符的十六进制字符串
    assert len(blake3_hash) == 64
    assert all(c in "0123456789abcdef" for c in blake3_hash)


def test_get_file_size_kb():
    """测试文件大小计算"""
    with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
        # 写入1025字节的数据
        test_content = b"x" * 1025
        tmp_file.write(test_content)
        tmp_file.flush()
        
        # 计算文件大小（应该向上取整到2KB）
        size_kb = HashCalculator.get_file_size_kb(tmp_file.name)
        assert size_kb == 2
        
        # 清理
        Path(tmp_file.name).unlink()


def test_file_not_found():
    """测试文件不存在的情况"""
    with pytest.raises(FileNotFoundError):
        HashCalculator.calculate_sha256("/non/existent/file.txt")
    
    with pytest.raises(FileNotFoundError):
        HashCalculator.get_file_size_kb("/non/existent/file.txt")