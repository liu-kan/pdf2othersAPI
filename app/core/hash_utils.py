"""
哈希计算工具
"""
import hashlib
from pathlib import Path
from typing import Union, Tuple

try:
    import blake3
    BLAKE3_AVAILABLE = True
except ImportError:
    BLAKE3_AVAILABLE = False
    print("Warning: blake3 not available, falling back to SHA256 only")


class HashCalculator:
    """文件哈希计算器"""
    
    CHUNK_SIZE = 64 * 1024  # 64KB chunks
    
    @staticmethod
    def calculate_blake3(file_path: Union[str, Path]) -> str:
        """计算文件的BLAKE3哈希值"""
        if not BLAKE3_AVAILABLE:
            raise RuntimeError("BLAKE3 not available. Please install blake3-py")
        
        hasher = blake3.blake3()
        
        with open(file_path, 'rb') as f:
            while chunk := f.read(HashCalculator.CHUNK_SIZE):
                hasher.update(chunk)
        
        return hasher.hexdigest()
    
    @staticmethod
    def calculate_sha256(file_path: Union[str, Path]) -> str:
        """计算文件的SHA256哈希值"""
        hasher = hashlib.sha256()
        
        with open(file_path, 'rb') as f:
            while chunk := f.read(HashCalculator.CHUNK_SIZE):
                hasher.update(chunk)
        
        return hasher.hexdigest()
    
    @staticmethod
    def calculate_file_hashes(file_path: Union[str, Path]) -> Tuple[str, str]:
        """计算文件的BLAKE3和SHA256哈希值"""
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        blake3_hash = HashCalculator.calculate_blake3(file_path)
        sha256_hash = HashCalculator.calculate_sha256(file_path)
        
        return blake3_hash, sha256_hash
    
    @staticmethod
    def calculate_content_hashes(content: bytes) -> Tuple[str, str]:
        """计算内容的BLAKE3和SHA256哈希值"""
        if not BLAKE3_AVAILABLE:
            raise RuntimeError("BLAKE3 not available. Please install blake3-py")
        
        blake3_hash = blake3.blake3(content).hexdigest()
        sha256_hash = hashlib.sha256(content).hexdigest()
        
        return blake3_hash, sha256_hash
    
    @staticmethod
    def get_file_size_kb(file_path: Union[str, Path]) -> int:
        """获取文件大小（KB）"""
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        size_bytes = file_path.stat().st_size
        return (size_bytes + 1023) // 1024  # 向上取整到KB