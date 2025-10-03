"""
PDF2others API 客户端主程序
"""

import sys
import signal
from pathlib import Path
from typing import List

from cli import parse_args, validate_cli_args, display_config_summary
from logger import create_loggers
from scanner import scan_pdf_files
from path_manager import create_path_manager
from progress import create_progress_manager
from processor import create_concurrent_processor
from exceptions import (
    PDF2othersClientError, ConfigurationError, NetworkError,
    APIError, FileSystemError
)


class PDF2othersClientApplication:
    """PDF2others客户端应用程序"""
    
    def __init__(self):
        self.config = None
        self.progress_logger = None
        self.file_logger = None
        self.api_logger = None
        self.progress_manager = None
        self.concurrent_processor = None
        self._shutdown_requested = False
        
        # 注册信号处理器
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)
    
    def run(self) -> int:
        """
        运行客户端应用程序
        
        Returns:
            退出码（0表示成功，非0表示失败）
        """
        try:
            # 1. 解析命令行参数
            self.config = parse_args()
            validate_cli_args(self.config)
            
            # 2. 设置日志系统
            self.progress_logger, self.file_logger, self.api_logger = create_loggers(self.config)
            
            # 3. 显示配置信息
            if not self.config.quiet:
                display_config_summary(self.config)
            
            # 4. 测试API连接
            if not self._test_api_connection():
                return 1
            
            # 5. 扫描PDF文件
            pdf_files = self._scan_pdf_files()
            if not pdf_files:
                self.progress_logger.info("📭 没有发现PDF文件")
                return 0
            
            # 6. 初始化组件
            self._initialize_components()
            
            # 7. 检查断点续传
            self._handle_resume_mode(pdf_files)
            
            # 8. 预创建目录结构
            self._prepare_output_directories(pdf_files)
            
            # 9. 并发处理PDF文件
            results = self._process_pdf_files(pdf_files)
            
            # 10. 显示最终摘要
            self._display_final_summary(results)
            
            # 11. 清理资源
            self._cleanup()
            
            return 0 if self._all_successful(results) else 1
            
        except KeyboardInterrupt:
            self.progress_logger.info("⚠️  用户中断操作")
            return 130
        except ConfigurationError as e:
            print(f"❌ 配置错误: {e}", file=sys.stderr)
            return 1
        except NetworkError as e:
            print(f"❌ 网络错误: {e}", file=sys.stderr)
            return 2
        except APIError as e:
            print(f"❌ API错误: {e}", file=sys.stderr)
            return 3
        except FileSystemError as e:
            print(f"❌ 文件系统错误: {e}", file=sys.stderr)
            return 4
        except PDF2othersClientError as e:
            print(f"❌ 客户端错误: {e}", file=sys.stderr)
            return 5
        except Exception as e:
            print(f"❌ 未知错误: {e}", file=sys.stderr)
            if self.config and self.config.verbose:
                import traceback
                traceback.print_exc()
            return 99
    
    def _test_api_connection(self) -> bool:
        """测试API连接"""
        from api_client import validate_api_connection
        
        if not self.config.quiet:
            print("🔍 测试API连接...")
        
        if validate_api_connection(self.config):
            if not self.config.quiet:
                print("✅ API连接成功")
            return True
        else:
            print("❌ API连接失败，请检查API地址和密钥", file=sys.stderr)
            return False
    
    def _scan_pdf_files(self) -> List[Path]:
        """扫描PDF文件"""
        if not self.config.quiet:
            print("🔍 扫描PDF文件...")
        
        pdf_files = scan_pdf_files(
            self.config.directories,
            self.config.recursive,
            self.file_logger,
            order=self.config.order,
            max_files=self.config.max_files
        )
        
        if not self.config.quiet and pdf_files:
            from scanner import format_file_size
            total_size = sum(f.stat().st_size for f in pdf_files)
            print(f"📄 发现 {len(pdf_files)} 个PDF文件，总大小: {format_file_size(total_size)}")
        
        return pdf_files
    
    def _initialize_components(self) -> None:
        """初始化组件"""
        # 创建路径管理器
        self.path_manager = create_path_manager(self.config)
        
        # 创建进度管理器
        self.progress_manager = create_progress_manager(self.config, self.progress_logger)
        
        # 创建并发处理器
        self.concurrent_processor = create_concurrent_processor(
            self.config, self.path_manager, self.progress_manager,
            self.progress_logger, self.file_logger, self.api_logger
        )
    
    def _handle_resume_mode(self, pdf_files: List[Path]) -> None:
        """处理断点续传模式"""
        # 添加PDF文件到进度管理器
        self.progress_manager.add_pdf_files(pdf_files)
        
        # 检查断点续传信息
        if self.config.resume and not self.config.force:
            resume_info = self.progress_manager.get_resume_info()
            if resume_info and resume_info["has_previous_session"]:
                if not self.config.quiet:
                    print(f"🔄 发现之前的会话，继续处理...")
                    print(f"   已完成: {resume_info['completed']}")
                    print(f"   失败: {resume_info['failed']}")
                    print(f"   待处理: {resume_info['pending']}")
    
    def _prepare_output_directories(self, pdf_files: List[Path]) -> None:
        """预创建输出目录结构"""
        if not self.config.dry_run:
            self.path_manager.create_directory_structure(pdf_files, self.config.directories)
    
    def _process_pdf_files(self, pdf_files: List[Path]) -> List:
        """处理PDF文件"""
        if self.config.dry_run and not self.config.quiet:
            print("🧪 试运行模式，不会实际下载文件")
        
        # 开始并发处理
        results = self.concurrent_processor.process_pdfs_concurrently(
            pdf_files, self.config.directories
        )
        
        return results
    
    def _display_final_summary(self, results: List) -> None:
        """显示最终摘要"""
        if not self.config.quiet:
            self.progress_manager.display_final_summary()
        
        # 如果有失败的任务，提供重试建议
        failed_count = sum(1 for r in results if not r.success)
        if failed_count > 0 and not self.config.quiet:
            print(f"\n💡 提示: 有 {failed_count} 个文件处理失败")
            print("   可以使用以下命令重试失败的任务:")
            print(f"   {' '.join(sys.argv)} --resume")
    
    def _all_successful(self, results: List) -> bool:
        """检查是否所有任务都成功"""
        return all(r.success for r in results)
    
    def _cleanup(self) -> None:
        """清理资源"""
        if self.concurrent_processor:
            self.concurrent_processor.shutdown()
        
        # 清理状态文件备份
        if self.progress_manager:
            self.progress_manager.cleanup_state()
    
    def _handle_shutdown(self, signum, frame):
        """处理关闭信号"""
        if not self._shutdown_requested:
            self._shutdown_requested = True
            print("\n⚠️  接收到关闭信号，正在清理资源...")
            
            # 保存当前状态
            if self.progress_manager:
                self.progress_manager.save_state()
                print("💾 状态已保存，可以使用 --resume 继续处理")
            
            # 清理资源
            self._cleanup()
            
            print("👋 程序已安全退出")
            sys.exit(130)
    
    def _initialize_components(self) -> None:
        """初始化组件"""
        # 创建路径管理器
        self.path_manager = create_path_manager(self.config)
        
        # 创建进度管理器
        self.progress_manager = create_progress_manager(self.config, self.progress_logger)
        
        # 创建并发处理器
        self.concurrent_processor = create_concurrent_processor(
            self.config, self.path_manager, self.progress_manager,
            self.progress_logger, self.file_logger, self.api_logger
        )
    
    def _handle_resume_mode(self, pdf_files: List[Path]) -> None:
        """处理断点续传模式"""
        # 添加PDF文件到进度管理器
        self.progress_manager.add_pdf_files(pdf_files)
        
        # 检查断点续传信息
        if self.config.resume and not self.config.force:
            resume_info = self.progress_manager.get_resume_info()
            if resume_info and resume_info["has_previous_session"]:
                if not self.config.quiet:
                    print(f"🔄 发现之前的会话，继续处理...")
                    print(f"   已完成: {resume_info['completed']}")
                    print(f"   失败: {resume_info['failed']}")
                    print(f"   待处理: {resume_info['pending']}")
    
    def _prepare_output_directories(self, pdf_files: List[Path]) -> None:
        """预创建输出目录结构"""
        if not self.config.dry_run:
            self.path_manager.create_directory_structure(pdf_files, self.config.directories)
    
    def _process_pdf_files(self, pdf_files: List[Path]) -> List:
        """处理PDF文件"""
        if self.config.dry_run and not self.config.quiet:
            print("🧪 试运行模式，不会实际下载文件")
        
        # 开始并发处理
        results = self.concurrent_processor.process_pdfs_concurrently(
            pdf_files, self.config.directories
        )
        
        return results
    
    def _display_final_summary(self, results: List) -> None:
        """显示最终摘要"""
        if not self.config.quiet:
            self.progress_manager.display_final_summary()
        
        # 如果有失败的任务，提供重试建议
        failed_count = sum(1 for r in results if not r.success)
        if failed_count > 0 and not self.config.quiet:
            print(f"\n💡 提示: 有 {failed_count} 个文件处理失败")
            print("   可以使用以下命令重试失败的任务:")
            print(f"   {' '.join(sys.argv)} --resume")
    
    def _all_successful(self, results: List) -> bool:
        """检查是否所有任务都成功"""
        return all(r.success for r in results)
    
    def _cleanup(self) -> None:
        """清理资源"""
        if self.concurrent_processor:
            self.concurrent_processor.shutdown()
        
        # 清理状态文件备份
        if self.progress_manager:
            self.progress_manager.cleanup_state()
    
    def _handle_shutdown(self, signum, frame):
        """处理关闭信号"""
        if not self._shutdown_requested:
            self._shutdown_requested = True
            print("\n⚠️  接收到关闭信号，正在清理资源...")
            
            # 保存当前状态
            if self.progress_manager:
                self.progress_manager.save_state()
                print("💾 状态已保存，可以使用 --resume 继续处理")
            
            # 清理资源
            self._cleanup()
            
            print("👋 程序已安全退出")
            sys.exit(130)


def main():
    """主程序入口点"""
    app = PDF2othersClientApplication()
    exit_code = app.run()
    sys.exit(exit_code)


def run_cli():
    """CLI入口点（用于setup.py）"""
    main()


if __name__ == "__main__":
    main()
