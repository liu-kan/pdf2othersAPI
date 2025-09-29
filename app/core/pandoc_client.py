"""
Pandoc客户端
"""
import asyncio
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any

from app.config import settings


class PandocClient:
    """Pandoc转换客户端"""
    
    def __init__(self):
        self.performance_config = settings.performance
    
    async def convert_markdown_to_txt(
        self, 
        markdown_path: Path, 
        output_path: Path,
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        将Markdown转换为纯文本
        
        Args:
            markdown_path: Markdown文件路径
            output_path: 输出文件路径
            timeout: 超时时间（秒）
            
        Returns:
            转换结果信息
        """
        if timeout is None:
            timeout = min(60, self.performance_config.conversion_timeout_seconds)
        
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 构建Pandoc命令
        cmd = [
            "pandoc",
            str(markdown_path),
            "-o", str(output_path),
            "--to", "plain",
            "--wrap", "none"
        ]
        
        try:
            # 执行命令
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), 
                timeout=timeout
            )
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                raise RuntimeError(f"Pandoc conversion failed: {error_msg}")
            
            # 验证输出文件
            if not output_path.exists():
                raise RuntimeError("Pandoc did not create output file")
            
            result = {
                "success": True,
                "output_file": output_path,
                "file_size": output_path.stat().st_size,
                "conversion_log": stdout.decode('utf-8') if stdout else ""
            }
            
            return result
            
        except asyncio.TimeoutError:
            # 尝试终止进程
            try:
                process.terminate()
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
            
            raise RuntimeError(f"Pandoc conversion timed out after {timeout} seconds")
        
        except Exception as e:
            raise RuntimeError(f"Pandoc conversion error: {str(e)}")
    
    async def convert_with_options(
        self,
        input_path: Path,
        output_path: Path,
        from_format: str = "markdown",
        to_format: str = "plain",
        additional_options: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        使用自定义选项进行转换
        
        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            from_format: 输入格式
            to_format: 输出格式
            additional_options: 额外选项
            timeout: 超时时间
            
        Returns:
            转换结果信息
        """
        if timeout is None:
            timeout = min(60, self.performance_config.conversion_timeout_seconds)
        
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 构建基础命令
        cmd = [
            "pandoc",
            str(input_path),
            "-o", str(output_path),
            "--from", from_format,
            "--to", to_format
        ]
        
        # 添加额外选项
        if additional_options:
            for key, value in additional_options.items():
                cmd.extend([f"--{key}", value])
        
        try:
            # 执行命令
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), 
                timeout=timeout
            )
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                raise RuntimeError(f"Pandoc conversion failed: {error_msg}")
            
            # 验证输出文件
            if not output_path.exists():
                raise RuntimeError("Pandoc did not create output file")
            
            result = {
                "success": True,
                "output_file": output_path,
                "file_size": output_path.stat().st_size,
                "conversion_log": stdout.decode('utf-8') if stdout else "",
                "command": " ".join(cmd)
            }
            
            return result
            
        except asyncio.TimeoutError:
            # 尝试终止进程
            try:
                process.terminate()
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
            
            raise RuntimeError(f"Pandoc conversion timed out after {timeout} seconds")
        
        except Exception as e:
            raise RuntimeError(f"Pandoc conversion error: {str(e)}")
    
    async def check_pandoc_availability(self) -> bool:
        """检查Pandoc是否可用"""
        try:
            process = await asyncio.create_subprocess_exec(
                "pandoc", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            await asyncio.wait_for(process.communicate(), timeout=10)
            return process.returncode == 0
            
        except Exception:
            return False
    
    async def get_pandoc_version(self) -> Optional[str]:
        """获取Pandoc版本"""
        try:
            process = await asyncio.create_subprocess_exec(
                "pandoc", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
            
            if process.returncode == 0:
                version_output = stdout.decode('utf-8')
                # 提取版本号（第一行通常包含版本信息）
                first_line = version_output.split('\n')[0]
                return first_line.strip()
            
            return None
            
        except Exception:
            return None
    
    def get_supported_formats(self) -> Dict[str, list]:
        """获取支持的输入和输出格式"""
        return {
            "input": ["markdown", "html", "docx", "odt", "epub"],
            "output": ["plain", "html", "docx", "pdf", "epub", "txt"]
        }


# 创建全局Pandoc客户端实例
pandoc_client = PandocClient()