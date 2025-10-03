"""
PDF文件扫描器测试
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from scanner import PDFScanner, scan_pdf_files
from logger import FileLogger
from exceptions import FileSystemError, ValidationError


class TestPDFScanner:
    """PDF扫描器测试类"""
    
    def setup_method(self):
        """测试前设置"""
        self.file_logger = Mock(spec=FileLogger)
        self.scanner = PDFScanner(self.file_logger)
    
    def test_is_pdf_file_valid_pdf(self):
        """测试识别有效PDF文件"""
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_file:
            # 写入PDF文件头
            temp_file.write(b'%PDF-1.4\n')
            temp_file.flush()
            
            temp_path = Path(temp_file.name)
            
            try:
                assert self.scanner._is_pdf_file(temp_path) == True
            finally:
                temp_path.unlink()
    
    def test_is_pdf_file_invalid_extension(self):
        """测试识别无效扩展名"""
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as temp_file:
            temp_path = Path(temp_file.name)
            
            try:
                assert self.scanner._is_pdf_file(temp_path) == False
            finally:
                temp_path.unlink()
    
    def test_is_pdf_file_invalid_header(self):
        """测试识别无效PDF头"""
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_file:
            # 写入非PDF内容
            temp_file.write(b'Not a PDF file\n')
            temp_file.flush()
            
            temp_path = Path(temp_file.name)
            
            try:
                assert self.scanner._is_pdf_file(temp_path) == False
            finally:
                temp_path.unlink()
    
    def test_scan_single_directory(self):
        """测试扫描单个目录"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # 创建测试PDF文件
            pdf_file1 = temp_path / "test1.pdf"
            pdf_file2 = temp_path / "test2.pdf"
            txt_file = temp_path / "test.txt"
            
            # 写入文件
            with open(pdf_file1, 'wb') as f:
                f.write(b'%PDF-1.4\ntest content')
            with open(pdf_file2, 'wb') as f:
                f.write(b'%PDF-1.5\ntest content')
            with open(txt_file, 'w') as f:
                f.write('not a pdf')
            
            # 扫描目录
            result = self.scanner._scan_single_directory(str(temp_path), False)
            
            # 验证结果
            assert len(result) == 2
            assert pdf_file1 in result
            assert pdf_file2 in result

    def test_scan_directories_order_and_limit(self):
        """测试扫描顺序和最大文件数限制"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            pdf_names = ["1980_report.pdf", "2024_report.pdf", "1999_report.pdf"]
            for name in pdf_names:
                file_path = temp_path / name
                with open(file_path, 'wb') as f:
                    f.write(b'%PDF-1.4\ncontent')

            ordered_files = self.scanner.scan_directories(
                [str(temp_path)], False, order="old2new"
            )
            ordered_names = [path.name for path in ordered_files]
            assert ordered_names == sorted(pdf_names)

            reversed_files = self.scanner.scan_directories(
                [str(temp_path)], False, order="new2old"
            )
            reversed_names = [path.name for path in reversed_files]
            assert reversed_names == sorted(pdf_names, reverse=True)

            limited_files = self.scanner.scan_directories(
                [str(temp_path)], False, order="old2new", max_files=2
            )
            assert len(limited_files) == 2
            assert [path.name for path in limited_files] == sorted(pdf_names)[:2]

    def test_validate_directories_valid(self):
        """测试验证有效目录"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # 应该不抛出异常
            self.scanner.validate_directories([temp_dir])
    
    def test_validate_directories_invalid(self):
        """测试验证无效目录"""
        # 测试不存在的目录
        with pytest.raises(ValidationError):
            self.scanner.validate_directories(["/nonexistent/directory"])
    
    def test_calculate_file_stats(self):
        """测试计算文件统计信息"""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # 创建测试文件
            pdf_files = []
            for i in range(3):
                pdf_file = temp_path / f"test{i}.pdf"
                content = b'%PDF-1.4\n' + b'x' * (1000 * (i + 1))  # 不同大小
                with open(pdf_file, 'wb') as f:
                    f.write(content)
                pdf_files.append(pdf_file)
            
            # 计算统计信息
            stats = self.scanner.calculate_file_stats(pdf_files)
            
            # 验证统计信息
            assert stats["total_files"] == 3
            assert stats["total_size"] > 0
            assert stats["largest_file"]["size"] > stats["smallest_file"]["size"]


def test_scan_pdf_files_function():
    """测试扫描PDF文件函数"""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # 创建测试PDF文件
        pdf_file = temp_path / "test.pdf"
        with open(pdf_file, 'wb') as f:
            f.write(b'%PDF-1.4\ntest content')
        
        # 扫描文件
        result = scan_pdf_files([str(temp_path)], False)
        
        # 验证结果
        assert len(result) == 1
        assert pdf_file in result


if __name__ == "__main__":
    pytest.main([__file__])
