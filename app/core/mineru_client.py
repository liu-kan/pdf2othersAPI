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
        """解析MinerU输出结果 - 改进版本，提供更robust的文件查找"""
        result = {
            "success": True,
            "markdown_file": None,
            "images": [],
            "other_files": [],
            "output_log": stdout,
            "debug_info": {}  # 添加调试信息用于问题诊断
        }
        
        # 记录输出目录结构用于调试
        result["debug_info"]["output_dir"] = str(output_dir)
        result["debug_info"]["dir_exists"] = output_dir.exists()
        
        if output_dir.exists():
            # 递归查找所有文件用于调试
            all_files = list(output_dir.rglob("*"))
            result["debug_info"]["all_files"] = [str(f) for f in all_files if f.is_file()]
            
            # 多策略查找Markdown文件
            md_files = []
            
            # 策略1: 查找vlm子目录中的.md文件 (原始逻辑)
            vlm_dirs = [d for d in output_dir.rglob("vlm") if d.is_dir()]
            result["debug_info"]["vlm_dirs"] = [str(d) for d in vlm_dirs]
            
            for vlm_dir in vlm_dirs:
                vlm_md_files = list(vlm_dir.glob("*.md"))
                md_files.extend(vlm_md_files)
                result["debug_info"][f"vlm_{vlm_dir.name}_md_files"] = [str(f) for f in vlm_md_files]
            
            # 策略2: 递归查找所有.md文件 (备用策略)
            if not md_files:
                md_files = list(output_dir.rglob("*.md"))
                result["debug_info"]["recursive_md_files"] = [str(f) for f in md_files]
            
            # 策略3: 查找顶级目录中的.md文件 (最后备用)
            if not md_files:
                md_files = list(output_dir.glob("*.md"))
                result["debug_info"]["top_level_md_files"] = [str(f) for f in md_files]
            
            result["debug_info"]["total_md_files_found"] = len(md_files)
            result["debug_info"]["found_md_files"] = [str(f) for f in md_files]
            
            if md_files:
                # 优先选择最大的.md文件（通常是主要内容）
                try:
                    result["markdown_file"] = max(md_files, key=lambda f: f.stat().st_size)
                    result["debug_info"]["selected_md_file"] = str(result["markdown_file"])
                    result["debug_info"]["selected_md_size"] = result["markdown_file"].stat().st_size
                except Exception as e:
                    # 如果获取文件大小失败，选择第一个文件
                    result["markdown_file"] = md_files[0]
                    result["debug_info"]["file_size_error"] = str(e)
            else:
                result["debug_info"]["warning"] = "No markdown files found in any location"
            
            # 查找图片文件 - 使用更robust的方法
            image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp"}
            found_images = []
            
            # 在所有images目录中查找
            images_dirs = [d for d in output_dir.rglob("images") if d.is_dir()]
            result["debug_info"]["images_dirs"] = [str(d) for d in images_dirs]
            
            for images_dir in images_dirs:
                for ext in image_extensions:
                    found_images.extend(list(images_dir.rglob(f"*{ext}")))
            
            # 如果在images目录中没有找到，递归搜索整个输出目录
            if not found_images:
                for ext in image_extensions:
                    found_images.extend(list(output_dir.rglob(f"*{ext}")))
            
            result["images"] = found_images
            result["debug_info"]["found_images"] = [str(f) for f in found_images]
            
            # 查找其他文件
            for file_path in output_dir.rglob("*"):
                if (file_path.is_file() and
                    file_path not in [result["markdown_file"]] + result["images"]):
                    result["other_files"].append(file_path)
            
            result["debug_info"]["other_files_count"] = len(result["other_files"])
        else:
            result["debug_info"]["error"] = "Output directory does not exist"
            result["success"] = False
        
        return result
    
    async def check_vllm_health(self) -> bool:
        """检查vLLM服务健康状态"""
        try:
            import httpx
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.vllm_config.api_url}/health")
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