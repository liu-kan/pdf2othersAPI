"""
MinerU客户端
"""
import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, List

from app.config import settings
from app.core.file_utils import file_manager


class MinerUClient:
    """MinerU转换客户端"""
    
    def __init__(self):
        self.vllm_config = settings.vllm
        self.performance_config = settings.performance
    
    async def convert_pdf_to_markdown(
        self, 
        pdf_path: Path, 
        output_dir: Path,
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        将PDF转换为Markdown
        
        Args:
            pdf_path: PDF文件路径
            output_dir: 输出目录
            timeout: 超时时间（秒）
            
        Returns:
            转换结果信息
        """
        if timeout is None:
            timeout = self.performance_config.conversion_timeout_seconds
        
        # 确保输出目录存在
        await file_manager.ensure_directory_exists(output_dir)
        
        # 构建MinerU命令
        cmd = [
            "mineru",
            "--path", str(pdf_path),
            "--output", str(output_dir),
            "--backend", "vlm-http-client",
            "--url", self.vllm_config.api_url
        ]
        
        # 设置环境变量
        env = {
            **dict(os.environ),
            "VLLM_API_KEY": self.vllm_config.api_key,
            "VLLM_API_URL": self.vllm_config.api_url
        }
        
        try:
            # 执行命令
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env
            )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), 
                timeout=timeout
            )
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                raise RuntimeError(f"MinerU conversion failed: {error_msg}")
            
            # 查找生成的文件
            result = await self._parse_mineru_output(output_dir, stdout.decode('utf-8'))
            
            return result
            
        except asyncio.TimeoutError:
            # 尝试终止进程
            try:
                process.terminate()
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
            
            raise RuntimeError(f"MinerU conversion timed out after {timeout} seconds")
        
        except Exception as e:
            raise RuntimeError(f"MinerU conversion error: {str(e)}")
    
    async def _parse_mineru_output(self, output_dir: Path, stdout: str) -> Dict[str, Any]:
        """解析MinerU输出结果"""
        result = {
            "success": True,
            "markdown_file": None,
            "images": [],
            "other_files": [],
            "output_log": stdout
        }
        
        # 查找vlm子目录
        vlm_dir = output_dir / "vlm"
        if not vlm_dir.exists():
            # 如果没有vlm目录，直接在输出目录查找
            vlm_dir = output_dir
        
        # 查找Markdown文件
        md_files = list(vlm_dir.glob("*.md"))
        if md_files:
            result["markdown_file"] = md_files[0]
        
        # 查找图片文件
        images_dir = vlm_dir / "images"
        if images_dir.exists():
            image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg"}
            for ext in image_extensions:
                result["images"].extend(list(images_dir.glob(f"*{ext}")))
        
        # 查找其他文件
        for file_path in vlm_dir.rglob("*"):
            if file_path.is_file() and file_path not in [result["markdown_file"]] + result["images"]:
                result["other_files"].append(file_path)
        
        return result
    
    async def check_vllm_health(self) -> bool:
        """检查vLLM服务健康状态"""
        try:
            import httpx
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.vllm_config.api_url}/check_vllm_health")
                return response.status_code == 200
                
        except Exception:
            return False
    
    def get_supported_formats(self) -> List[str]:
        """获取支持的输入格式"""
        return [".pdf"]
    
    async def estimate_conversion_time(self, pdf_path: Path) -> int:
        """估算转换时间（秒）"""
        # 基于文件大小的简单估算
        file_size_mb = pdf_path.stat().st_size / (1024 * 1024)
        
        # 假设每MB需要10-30秒处理时间
        base_time = max(30, int(file_size_mb * 20))
        
        return min(base_time, self.performance_config.conversion_timeout_seconds)


# 创建全局MinerU客户端实例
mineru_client = MinerUClient()