"""
应用配置管理模块
"""
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseConfig(BaseModel):
    """数据库配置"""
    engine: str = "postgresql"
    name: str = "pdf2others"
    user: str = "postgres"
    password: str
    host: str = "localhost"
    port: int = 5432
    
    @property
    def url(self) -> str:
        """构建数据库连接URL"""
        return f"{self.engine}://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"


class StorageConfig(BaseModel):
    """存储配置"""
    pdfs_path: Path = Field(default="/var/lib/pdf2others/storage")
    tmp_trs_dir: Path = Field(default="/tmp/pdf2others")
    logs_dir: Path = Field(default="logs")
    
    @validator('pdfs_path', 'tmp_trs_dir', 'logs_dir')
    def ensure_path_exists(cls, v):
        """确保路径存在"""
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return path


class VLLMConfig(BaseModel):
    """vLLM配置"""
    api_key: str
    api_url: str = "http://localhost:38800"


class APIConfig(BaseModel):
    """API服务配置"""
    host: str = "0.0.0.0"
    port: int = 8000
    base_url: str = "http://localhost:8000"


class SecurityConfig(BaseModel):
    """安全配置"""
    secret_key: str
    api_key_header: str = "X-API-Key"
    # 新增认证相关配置
    auth_enabled: bool = True
    default_api_key_name: str = "default"
    api_key_length: int = 32
    max_api_keys_per_user: int = 10


class PerformanceConfig(BaseModel):
    """性能配置"""
    max_file_size_mb: int = 100
    max_concurrent_conversions: int = 5
    conversion_timeout_seconds: int = 300


class CleanupConfig(BaseModel):
    """清理配置"""
    temp_file_cleanup_hours: int = 24
    old_file_cleanup_days: int = 30


class Settings(BaseSettings):
    """应用配置"""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # 基础配置
    log_level: str = Field(default="INFO")
    
    # 数据库配置
    db_engine: str = Field(default="postgresql")
    db_name: str = Field(default="pdf2others")
    db_user: str = Field(default="postgres")
    db_password: str
    db_host: str = Field(default="localhost")
    db_port: int = Field(default=5432)
    
    # 存储配置
    pdfs_path: str = Field(default="/var/lib/pdf2others/storage")
    tmp_trs_dir: str = Field(default="/tmp/pdf2others")
    logs_dir: str = Field(default="logs")
    
    # vLLM配置（保留但不用于认证）
    vllm_api_key: str
    vllm_api_url: str = Field(default="http://localhost:38800")
    
    # 认证配置
    auth_enabled: bool = Field(default=True)
    default_api_key_name: str = Field(default="default")
    api_key_length: int = Field(default=32)
    max_api_keys_per_user: int = Field(default=10)
    
    # API配置
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    api_base_url: str = Field(default="http://localhost:8000")
    
    # 安全配置
    secret_key: str
    api_key_header: str = Field(default="X-API-Key")
    
    # 性能配置
    max_file_size_mb: int = Field(default=100)
    max_concurrent_conversions: int = Field(default=5)
    conversion_timeout_seconds: int = Field(default=300)
    
    # 清理配置
    temp_file_cleanup_hours: int = Field(default=24)
    old_file_cleanup_days: int = Field(default=30)
    
    @property
    def database(self) -> DatabaseConfig:
        """获取数据库配置"""
        return DatabaseConfig(
            engine=self.db_engine,
            name=self.db_name,
            user=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port
        )
    
    @property
    def storage(self) -> StorageConfig:
        """获取存储配置"""
        return StorageConfig(
            pdfs_path=self.pdfs_path,
            tmp_trs_dir=self.tmp_trs_dir,
            logs_dir=self.logs_dir
        )
    
    @property
    def vllm(self) -> VLLMConfig:
        """获取vLLM配置"""
        return VLLMConfig(
            api_key=self.vllm_api_key,
            api_url=self.vllm_api_url
        )
    
    @property
    def api(self) -> APIConfig:
        """获取API配置"""
        return APIConfig(
            host=self.api_host,
            port=self.api_port,
            base_url=self.api_base_url
        )
    
    @property
    def security(self) -> SecurityConfig:
        """获取安全配置"""
        return SecurityConfig(
            secret_key=self.secret_key,
            api_key_header=self.api_key_header,
            auth_enabled=self.auth_enabled,
            default_api_key_name=self.default_api_key_name,
            api_key_length=self.api_key_length,
            max_api_keys_per_user=self.max_api_keys_per_user
        )
    
    @property
    def performance(self) -> PerformanceConfig:
        """获取性能配置"""
        return PerformanceConfig(
            max_file_size_mb=self.max_file_size_mb,
            max_concurrent_conversions=self.max_concurrent_conversions,
            conversion_timeout_seconds=self.conversion_timeout_seconds
        )
    
    @property
    def cleanup(self) -> CleanupConfig:
        """获取清理配置"""
        return CleanupConfig(
            temp_file_cleanup_hours=self.temp_file_cleanup_hours,
            old_file_cleanup_days=self.old_file_cleanup_days
        )
    
    def validate_required_configs(self) -> None:
        """验证必需的配置项"""
        required_fields = [
            'db_password', 'vllm_api_key', 'secret_key'
        ]
        
        missing_fields = []
        for field in required_fields:
            if not getattr(self, field, None):
                missing_fields.append(field)
        
        if missing_fields:
            raise ValueError(f"Missing required configuration fields: {', '.join(missing_fields)}")


# 创建全局配置实例
settings = Settings()

# 验证配置
try:
    settings.validate_required_configs()
except ValueError as e:
    print(f"Configuration validation failed: {e}")
    print("Please check your .env file or environment variables")