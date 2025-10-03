"""
配置管理模块
"""

import os
from typing import List, Optional
from dataclasses import dataclass, field
from exceptions import ConfigurationError


@dataclass
class ClientConfig:
    """客户端配置"""
    api_url: str = "http://localhost:8000"
    api_key: Optional[str] = None
    output_path: str = "./output"
    directories: List[str] = field(default_factory=list)
    recursive: bool = False
    types: List[str] = field(default_factory=lambda: ["md", "txt"])
    flat_mode: bool = False
    structured_mode: bool = True
    concurrency: int = 3
    resume: bool = True
    force: bool = False
    dry_run: bool = False
    quiet: bool = False
    verbose: bool = False
    order: str = "old2new"
    max_files: Optional[int] = None
    
    # 内部配置
    state_file: str = ".pdf2others_state.json"
    log_file: str = "pdf2others.log"
    max_retries: int = 3
    timeout: int = 300
    
    def validate(self):
        """验证配置"""
        if not self.api_key:
            raise ConfigurationError("API密钥是必需的，请使用 --api-key 参数指定")
        
        if not self.directories:
            raise ConfigurationError("至少需要指定一个源目录，请使用 -d 参数指定")
        
        if self.flat_mode and self.structured_mode:
            raise ConfigurationError("不能同时启用平铺模式(-p)和结构化模式(-c)")
        
        if not self.flat_mode and not self.structured_mode:
            self.structured_mode = True  # 默认使用结构化模式
        
        # 验证文件类型
        valid_types = {"md", "txt", "jpg", "pdf", "all", "alltrans"}
        for t in self.types:
            if t not in valid_types:
                raise ConfigurationError(f"无效的文件类型: {t}。支持的类型: {', '.join(valid_types)}")
        
        # 展开特殊类型
        if "all" in self.types:
            self.types = ["md", "txt", "jpg", "pdf"]
        elif "alltrans" in self.types:
            self.types = ["md", "txt", "jpg"]
        
        # 验证文件排序
        valid_orders = ("old2new", "new2old")
        if self.order not in valid_orders:
            raise ConfigurationError(f"无效的排序方式: {self.order}。支持的选项: {', '.join(valid_orders)}")

        # 验证最大文件数
        if self.max_files is not None:
            if self.max_files <= 0:
                raise ConfigurationError("--max-files 必须为正整数")

        # 验证并发数
        if self.concurrency < 1:
            self.concurrency = 1
        elif self.concurrency > 10:
            self.concurrency = 10
        
        # 验证超时时间
        if self.timeout <= 0:
            self.timeout = 300
        
        # 验证重试次数
        if self.max_retries < 0:
            self.max_retries = 3
        
        # 确保输出路径存在
        if not self.dry_run:
            os.makedirs(self.output_path, exist_ok=True)
    
    def get_output_mode(self) -> str:
        """获取输出模式"""
        return "flat" if self.flat_mode else "structured"
    
    def should_download_type(self, file_type: str) -> bool:
        """检查是否需要下载指定类型的文件"""
        return file_type in self.types
    
    def get_api_headers(self) -> dict:
        """获取API请求头"""
        return {
            "X-API-Key": self.api_key,
            "User-Agent": "PDF2others-Client/1.0.0"
        }
    
    def __str__(self) -> str:
        """配置的字符串表示（隐藏敏感信息）"""
        return f"ClientConfig(api_url={self.api_url}, " \
               f"api_key={'***' if self.api_key else None}, " \
               f"directories={self.directories}, " \
               f"output_path={self.output_path}, " \
               f"types={self.types}, " \
               f"mode={self.get_output_mode()}, " \
               f"concurrency={self.concurrency}, " \
               f"order={self.order}, " \
               f"max_files={self.max_files})"


def create_default_config() -> ClientConfig:
    """创建默认配置"""
    return ClientConfig()


def load_config_from_env(config: ClientConfig = None) -> ClientConfig:
    """从环境变量加载配置"""
    if config is None:
        config = create_default_config()
    
    # 从环境变量覆盖配置
    if os.getenv("PDF2OTHERS_API_URL"):
        config.api_url = os.getenv("PDF2OTHERS_API_URL")
    
    if os.getenv("PDF2OTHERS_API_KEY"):
        config.api_key = os.getenv("PDF2OTHERS_API_KEY")
    
    if os.getenv("PDF2OTHERS_OUTPUT_PATH"):
        config.output_path = os.getenv("PDF2OTHERS_OUTPUT_PATH")
    
    if os.getenv("PDF2OTHERS_CONCURRENCY"):
        try:
            config.concurrency = int(os.getenv("PDF2OTHERS_CONCURRENCY"))
        except ValueError:
            pass
    
    if os.getenv("PDF2OTHERS_TIMEOUT"):
        try:
            config.timeout = int(os.getenv("PDF2OTHERS_TIMEOUT"))
        except ValueError:
            pass
    
    return config
