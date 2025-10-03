"""
PDF2others API客户端模块
"""

import time
import requests
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from config import ClientConfig
from exceptions import APIError, NetworkError, ValidationError
from logger import APILogger


@dataclass
class ConversionResult:
    """转换结果数据类"""
    task_id: str
    file_hash: str
    collision_id: int
    markdown_url: Optional[str] = None
    markdown_size: Optional[int] = None
    txt_url: Optional[str] = None
    txt_size: Optional[int] = None
    images: List[Dict[str, Any]] = None
    processing_time: float = 0.0
    created_at: str = ""
    
    def __post_init__(self):
        if self.images is None:
            self.images = []


class PDF2othersClient:
    """PDF2others API客户端"""
    
    def __init__(self, config: ClientConfig, api_logger: APILogger = None):
        self.config = config
        self.api_logger = api_logger
        self.session = self._create_session()
    
    def _create_session(self) -> requests.Session:
        """创建HTTP会话"""
        session = requests.Session()
        session.headers.update(self.config.get_api_headers())
        
        # 设置连接池和重试
        from requests.adapters import HTTPAdapter
        from requests.packages.urllib3.util.retry import Retry
        
        retry_kwargs = {
            "total": self.config.max_retries,
            "status_forcelist": [429, 500, 502, 503, 504],
            "backoff_factor": 1
        }

        allowed_methods = {"HEAD", "GET", "POST", "OPTIONS"}

        try:
            retry_strategy = Retry(allowed_methods=allowed_methods, **retry_kwargs)
        except TypeError:
            # 兼容旧版本urllib3
            retry_strategy = Retry(method_whitelist=list(allowed_methods), **retry_kwargs)
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        return session
    
    def upload_and_convert(self, pdf_path: Path, output_format: str = "both") -> ConversionResult:
        """
        上传PDF文件并转换
        
        Args:
            pdf_path: PDF文件路径
            output_format: 输出格式 ("md", "txt", "both")
            
        Returns:
            转换结果
            
        Raises:
            APIError: API调用失败
            NetworkError: 网络错误
            ValidationError: 参数验证失败
        """
        if not pdf_path.exists():
            raise ValidationError(f"PDF文件不存在: {pdf_path}")
        
        if not pdf_path.is_file():
            raise ValidationError(f"路径不是文件: {pdf_path}")
        
        # 验证输出格式
        valid_formats = {"md", "txt", "both"}
        if output_format not in valid_formats:
            raise ValidationError(f"无效的输出格式: {output_format}。支持的格式: {valid_formats}")
        
        # 获取文件大小
        file_size = pdf_path.stat().st_size
        
        # 构建API URL
        api_url = f"{self.config.api_url.rstrip('/')}/api/v1/convert"
        
        if self.api_logger:
            self.api_logger.request_start("POST", api_url, file_size)
        
        start_time = time.time()
        
        try:
            # 准备上传数据
            with open(pdf_path, 'rb') as pdf_file:
                files = {
                    'file': (pdf_path.name, pdf_file, 'application/pdf')
                }
                data = {
                    'output_format': output_format
                }
                
                # 发送请求
                response = self.session.post(
                    api_url,
                    files=files,
                    data=data,
                    timeout=self.config.timeout
                )
        
        except requests.exceptions.Timeout:
            raise NetworkError(f"请求超时 ({self.config.timeout}s): {api_url}")
        except requests.exceptions.ConnectionError as e:
            raise NetworkError(f"连接错误: {e}")
        except requests.exceptions.RequestException as e:
            raise NetworkError(f"请求异常: {e}")
        
        response_time = time.time() - start_time
        
        # 处理响应
        if response.ok:
            if self.api_logger:
                self.api_logger.request_success("POST", api_url, response.status_code, response_time)
            
            return self._parse_response(response)
        else:
            if self.api_logger:
                self.api_logger.request_failed("POST", api_url, response.status_code, 
                                             response.text[:200])
            
            self._handle_api_error(response)
    
    def _parse_response(self, response: requests.Response) -> ConversionResult:
        """解析API响应"""
        try:
            data = response.json()
        except ValueError as e:
            raise APIError(f"响应不是有效的JSON: {e}", response.status_code)
        
        # 验证响应结构
        self._validate_response(data)
        
        # 提取转换结果
        result = ConversionResult(
            task_id=data["task_id"],
            file_hash=data["file_hash"],
            collision_id=data["collision_id"],
            processing_time=data.get("processing_time", 0.0),
            created_at=data.get("created_at", "")
        )
        
        # 提取文档结果
        results = data.get("results", {})
        
        if "markdown" in results:
            result.markdown_url = results["markdown"]["url"]
            result.markdown_size = results["markdown"]["size"]
        
        if "txt" in results:
            result.txt_url = results["txt"]["url"]
            result.txt_size = results["txt"]["size"]
        
        # 提取图片结果
        result.images = data.get("images", [])
        
        return result
    
    def _validate_response(self, data: Dict[str, Any]) -> None:
        """验证API响应数据"""
        required_fields = ["status", "task_id", "file_hash", "collision_id"]
        
        for field in required_fields:
            if field not in data:
                raise APIError(f"响应缺少必需字段: {field}")
        
        if data["status"] != "success":
            error_msg = data.get("message", "转换失败")
            raise APIError(f"API返回错误状态: {error_msg}")
        
        # 验证数据类型
        if not isinstance(data["collision_id"], int):
            raise APIError("collision_id应该是整数")
        
        if "results" in data and not isinstance(data["results"], dict):
            raise APIError("results应该是字典")
        
        if "images" in data and not isinstance(data["images"], list):
            raise APIError("images应该是列表")
    
    def _handle_api_error(self, response: requests.Response) -> None:
        """处理API错误响应"""
        try:
            error_data = response.json()
            error_message = error_data.get("detail", "未知错误")
        except ValueError:
            error_message = response.text or f"HTTP {response.status_code}"
        
        if response.status_code == 400:
            raise ValidationError(f"请求参数错误: {error_message}")
        elif response.status_code == 401:
            raise APIError(f"API密钥无效: {error_message}", response.status_code, error_data)
        elif response.status_code == 403:
            raise APIError(f"权限不足: {error_message}", response.status_code, error_data)
        elif response.status_code == 413:
            raise ValidationError(f"文件过大: {error_message}")
        elif response.status_code == 429:
            raise APIError(f"请求频率过高: {error_message}", response.status_code, error_data)
        elif response.status_code >= 500:
            raise APIError(f"服务器错误: {error_message}", response.status_code, error_data)
        else:
            raise APIError(f"API调用失败: {error_message}", response.status_code, error_data)
    
    def upload_with_retry(self, pdf_path: Path, output_format: str = "both", 
                         max_retries: int = None) -> ConversionResult:
        """
        带重试机制的上传转换
        
        Args:
            pdf_path: PDF文件路径
            output_format: 输出格式
            max_retries: 最大重试次数（默认使用配置值）
            
        Returns:
            转换结果
        """
        if max_retries is None:
            max_retries = self.config.max_retries
        
        last_exception = None
        
        for attempt in range(max_retries + 1):
            try:
                return self.upload_and_convert(pdf_path, output_format)
            
            except NetworkError as e:
                last_exception = e
                if attempt < max_retries:
                    delay = self._calculate_retry_delay(attempt)
                    if self.api_logger:
                        self.api_logger.retry_attempt("POST", f"{self.config.api_url}/api/v1/convert",
                                                    attempt + 1, max_retries + 1, delay)
                    time.sleep(delay)
                continue
            
            except APIError as e:
                # 某些API错误不应该重试
                if e.status_code in [400, 401, 403, 413]:
                    raise
                
                last_exception = e
                if attempt < max_retries:
                    delay = self._calculate_retry_delay(attempt)
                    if self.api_logger:
                        self.api_logger.retry_attempt("POST", f"{self.config.api_url}/api/v1/convert",
                                                    attempt + 1, max_retries + 1, delay)
                    time.sleep(delay)
                continue
            
            except ValidationError:
                # 验证错误不重试
                raise
        
        # 所有重试都失败了
        raise last_exception
    
    def _calculate_retry_delay(self, attempt: int) -> float:
        """计算重试延迟（指数退避）"""
        base_delay = 1.0
        max_delay = 60.0
        delay = min(base_delay * (2 ** attempt), max_delay)
        
        # 添加一些随机性避免雷群效应
        import random
        jitter = random.uniform(0.1, 0.5)
        return delay + jitter
    
    def check_api_health(self) -> bool:
        """检查API服务器健康状态"""
        base_url = self.config.api_url.rstrip('/')
        candidate_paths = ["/health", "/api/health"]
        last_error: Optional[Exception] = None
        timeout_seconds = min(self.config.timeout, 10)

        for path in candidate_paths:
            health_url = f"{base_url}{path}"

            try:
                response = self.session.get(health_url, timeout=timeout_seconds)
            except requests.exceptions.Timeout:
                last_error = NetworkError(f"健康检查超时: {health_url} ({timeout_seconds}s)")
                continue
            except requests.exceptions.ConnectionError as exc:
                last_error = NetworkError(f"无法连接到API服务器: {health_url} ({exc})")
                continue
            except requests.exceptions.RequestException as exc:
                last_error = NetworkError(f"请求健康检查失败: {health_url} ({exc})")
                continue

            if response.ok:
                return True

            if response.status_code == 401:
                raise APIError("API密钥无效或没有访问权限", response.status_code)
            if response.status_code == 403:
                raise APIError("没有访问健康检查端点的权限", response.status_code)

            if response.status_code == 404:
                last_error = APIError("健康检查端点不存在", response.status_code)
                continue

            body = response.text.strip() if response.text else ""
            snippet = body[:200] + ("..." if len(body) > 200 else "")
            raise APIError(
                f"健康检查失败: HTTP {response.status_code}{' - ' + snippet if snippet else ''}",
                response.status_code,
                response.text
            )

        if last_error:
            raise last_error

        raise APIError("无法连接到API健康检查端点")
    
    def get_api_info(self) -> Optional[Dict[str, Any]]:
        """获取API信息"""
        info_url = f"{self.config.api_url.rstrip('/')}/api/info"
        
        try:
            response = self.session.get(info_url, timeout=10)
            if response.ok:
                return response.json()
        except requests.exceptions.RequestException:
            pass
        
        return None
    
    def close(self):
        """关闭HTTP会话"""
        if self.session:
            self.session.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def create_api_client(config: ClientConfig, api_logger: APILogger = None) -> PDF2othersClient:
    """
    创建API客户端实例
    
    Args:
        config: 客户端配置
        api_logger: API日志记录器
        
    Returns:
        API客户端实例
    """
    return PDF2othersClient(config, api_logger)


def validate_api_connection(config: ClientConfig) -> bool:
    """
    验证API连接
    
    Args:
        config: 客户端配置
        
    Returns:
        连接是否有效
    """
    try:
        with create_api_client(config) as client:
            return client.check_api_health()
    except (APIError, NetworkError):
        raise
    except Exception as exc:
        raise NetworkError(f"无法验证API连接: {exc}")
