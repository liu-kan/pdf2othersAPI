"""
集成测试
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from config import ClientConfig
from scanner import PDFScanner
from path_manager import PathManager
from api_client import ConversionResult
from storage import StateStorage, TaskState


class TestIntegration:
    """集成测试类"""
    
    def test_basic_workflow(self):
        """测试基本工作流程"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # 创建配置
            config = ClientConfig(
                api_key="test_key",
                api_url="http://localhost:8000",
                directories=[str(temp_path)],
                output_path=str(temp_path / "output"),
                types=["md", "txt"],
                dry_run=True  # 使用试运行模式
            )
            
            # 创建测试PDF文件
            pdf_file = temp_path / "test.pdf"
            with open(pdf_file, 'wb') as f:
                f.write(b'%PDF-1.4\ntest content')
            
            # 测试扫描器
            scanner = PDFScanner()
            pdf_files = scanner.scan_directories([str(temp_path)], False)
            assert len(pdf_files) == 1
            assert pdf_files[0] == pdf_file
            
            # 测试路径管理器
            path_manager = PathManager(config)
            output_path = path_manager.get_output_path(
                pdf_file, str(temp_path), "test_hash", 0, "md"
            )
            assert output_path.suffix == ".md"
            expected_relative = path_manager.generate_filename("test_hash", 0, "md")
            assert output_path == Path(config.output_path) / expected_relative

            txt_path = path_manager.get_output_path(
                pdf_file, str(temp_path), "test_hash", 0, "txt"
            )
            txt_expected = path_manager.generate_filename("test_hash", 0, "txt")
            assert txt_path == Path(config.output_path) / txt_expected

            hash_dir = path_manager._build_hash_path("test_hash")
            hash_name = hash_dir.name if hash_dir.parts else "hash"
            expected_txt = (
                Path(f"{hash_name}-0.txt")
                if hash_dir.parent == Path(".")
                else hash_dir.parent / f"{hash_name}-0.txt"
            )
            assert txt_expected == expected_txt

    def test_state_management(self):
        """测试状态管理"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            state_file = str(temp_path / "test_state.json")
            
            # 创建状态存储
            storage = StateStorage(state_file)
            task_state = TaskState(storage)
            
            # 初始化状态
            config_dict = {
                "api_url": "http://localhost:8000",
                "output_path": "/test/output",
                "types": ["md", "txt"],
                "mode": "structured"
            }
            task_state.initialize_state(config_dict)
            
            # 添加任务
            task_state.add_task("/test/file1.pdf")
            task_state.add_task("/test/file2.pdf")
            
            # 更新任务状态
            task_state.update_task_status("/test/file1.pdf", TaskState.STATUS_COMPLETED,
                                        file_hash="hash1", collision_id=0)
            
            # 保存状态
            task_state.save_state()
            
            # 重新加载状态
            new_task_state = TaskState(storage)
            assert new_task_state.load_state() == True
            
            # 验证状态
            stats = new_task_state.get_statistics()
            assert stats["total_files"] == 2
            assert stats["completed"] == 1
            assert stats["pending"] == 1
    
    def test_path_manager_modes(self):
        """测试路径管理器的不同模式"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # 测试结构化模式
            config_structured = ClientConfig(
                api_key="test_key",
                output_path=str(temp_path / "output_structured"),
                structured_mode=True,
                flat_mode=False
            )
            
            path_manager_structured = PathManager(config_structured)
            
            source_file = temp_path / "subdir" / "test.pdf"
            structured_path = path_manager_structured.get_output_path(
                source_file, str(temp_path), "test_hash", 0, "md"
            )

            # 验证结构化路径包含子目录
            assert "subdir" in str(structured_path)
            expected_structured = (
                Path(config_structured.output_path)
                / "subdir"
                / path_manager_structured.generate_filename("test_hash", 0, "md")
            )
            assert structured_path == expected_structured

            # 测试平铺模式
            config_flat = ClientConfig(
                api_key="test_key",
                output_path=str(temp_path / "output_flat"),
                structured_mode=False,
                flat_mode=True
            )
            
            path_manager_flat = PathManager(config_flat)
            
            flat_path = path_manager_flat.get_output_path(
                source_file, str(temp_path), "test_hash", 0, "md"
            )

            # 验证平铺路径不包含子目录
            assert "subdir" not in str(flat_path)
            expected_flat = Path(config_flat.output_path) / path_manager_flat.generate_filename(
                "test_hash", 0, "md"
            )
            assert flat_path == expected_flat

    def test_filename_generation(self):
        """测试文件名生成"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            config = ClientConfig(
                api_key="test_key",
                output_path=str(temp_path / "output")
            )
            
            path_manager = PathManager(config)

            # 测试文档文件名
            md_filename = path_manager.generate_filename("testhash", 0, "md")
            assert isinstance(md_filename, Path)
            assert md_filename.name == "0.md"

            txt_filename = path_manager.generate_filename("testhash", 1, "txt")
            hash_dir = path_manager._build_hash_path("testhash")
            hash_name = hash_dir.name if hash_dir.parts else "hash"
            expected_txt = (
                Path(f"{hash_name}-1.txt")
                if hash_dir.parent == Path(".")
                else hash_dir.parent / f"{hash_name}-1.txt"
            )
            assert txt_filename == expected_txt

            # 测试图片文件名
            jpg_filename = path_manager.generate_filename(
                "testhash", 0, "jpg", "image123.jpg"
            )
            assert jpg_filename.parts[-2:] == ("images", "image123.jpg")


if __name__ == "__main__":
    pytest.main([__file__])
