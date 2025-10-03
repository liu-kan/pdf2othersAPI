"""
文件记录相关的Pydantic模式
"""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict, field_validator


class FileRecordBase(BaseModel):
    """文件记录基础模式"""
    blake3_hash: str = Field(..., min_length=64, max_length=64, description="BLAKE3哈希值")
    sha256_hash: str = Field(..., min_length=64, max_length=64, description="SHA256哈希值")
    file_size_kb: int = Field(..., gt=0, description="文件大小(KB)")
    original_filename: Optional[str] = Field(None, max_length=255, description="原始文件名")
    collision_id: int = Field(default=0, ge=0, description="碰撞ID")
    
    @field_validator('blake3_hash', 'sha256_hash', mode='before')
    @classmethod
    def validate_hash(cls, v):
        """验证哈希值格式"""
        if not v.isalnum():
            raise ValueError("Hash must contain only hexadecimal characters")
        return v.lower()


class FileRecordCreate(FileRecordBase):
    """创建文件记录的模式"""
    pass


class FileRecordUpdate(BaseModel):
    """更新文件记录的模式"""
    is_processed: Optional[bool] = None
    original_filename: Optional[str] = Field(None, max_length=255)


class FileRecordResponse(FileRecordBase):
    """文件记录响应模式"""
    id: int
    is_processed: bool
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def file_id(self) -> str:
        """获取文件ID"""
        return f"{self.blake3_hash}_{self.collision_id}"
    
    @property
    def storage_path_prefix(self) -> str:
        """获取存储路径前缀"""
        return f"{self.blake3_hash}/{self.collision_id}"


class FileListResponse(BaseModel):
    """文件列表响应模式"""
    total: int = Field(..., description="总数量")
    items: List[FileRecordResponse] = Field(..., description="文件列表")
    page: int = Field(default=1, description="当前页码")
    size: int = Field(default=20, description="每页大小")
    
    @property
    def total_pages(self) -> int:
        """总页数"""
        return (self.total + self.size - 1) // self.size


class FileSearchParams(BaseModel):
    """文件搜索参数"""
    blake3_hash: Optional[str] = Field(None, min_length=64, max_length=64)
    original_filename: Optional[str] = Field(None, max_length=255)
    is_processed: Optional[bool] = None
    page: int = Field(default=1, ge=1, description="页码")
    size: int = Field(default=20, ge=1, le=100, description="每页大小")
    
    @field_validator('blake3_hash', mode='before')
    @classmethod
    def validate_blake3_hash(cls, v):
        """验证BLAKE3哈希值"""
        if v and not v.isalnum():
            raise ValueError("BLAKE3 hash must contain only hexadecimal characters")
        return v.lower() if v else v
