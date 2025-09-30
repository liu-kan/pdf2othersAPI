"""
文件工具测试
"""
import tempfile
from pathlib import Path

import pytest

from app.core.file_utils import FileManager


@pytest.fixture
def file_manager():
    """文件管理器实例"""
    return FileManager()


def test_get_storage_path(file_manager):
    """测试存储路径生成"""
    blake3_hash = "a" * 64
    collision_id = 0
    
    # 测试PDF路径
    pdf_path = file_manager.get_storage_path(blake3_hash, collision_id, "pdf")
    # 由于使用了encode_fname_safe，路径会更复杂，只检查文件名
    assert pdf_path.name == "0.pdf"
    assert str(pdf_path).endswith(".pdf")
    
    # 测试Markdown路径
    md_path = file_manager.get_storage_path(blake3_hash, collision_id, "md")
    assert md_path.name == "0.md"
    assert str(md_path).endswith(".md")


def test_get_temp_dir(file_manager):
    """测试临时目录生成"""
    blake3_hash = "b" * 64
    collision_id = 1
    
    temp_dir = file_manager.get_temp_dir(blake3_hash, collision_id)
    # 检查路径包含hash和collision_id
    assert blake3_hash in str(temp_dir)
    assert str(collision_id) in str(temp_dir)


def test_get_images_dir(file_manager):
    """测试图片目录生成"""
    blake3_hash = "c" * 64
    collision_id = 2
    
    images_dir = file_manager.get_images_dir(blake3_hash, collision_id)
    # 检查路径包含images目录
    assert "images" in str(images_dir)
    assert images_dir.name == "images"


@pytest.mark.asyncio
async def test_save_uploaded_file(file_manager, temp_dir):
    """测试保存上传文件"""
    # 模拟文件管理器使用临时目录
    file_manager.storage_config.pdfs_path = temp_dir
    
    blake3_hash = "d" * 64
    collision_id = 0
    file_content = b"Test PDF content"
    
    saved_path = await file_manager.save_uploaded_file(file_content, blake3_hash, collision_id)
    
    # 验证文件已保存
    assert saved_path.exists()
    assert saved_path.read_bytes() == file_content


@pytest.mark.asyncio
async def test_copy_file(file_manager, temp_dir):
    """测试文件复制"""
    # 创建源文件
    source_file = temp_dir / "source.txt"
    test_content = b"Test content for copy"
    source_file.write_bytes(test_content)
    
    # 复制文件
    dest_file = temp_dir / "destination.txt"
    await file_manager.copy_file(source_file, dest_file)
    
    # 验证复制结果
    assert dest_file.exists()
    assert dest_file.read_bytes() == test_content


def test_get_file_info(file_manager, temp_dir):
    """测试获取文件信息"""
    # 创建测试文件
    test_file = temp_dir / "info_test.txt"
    test_content = b"Test content for info"
    test_file.write_bytes(test_content)
    
    # 获取文件信息
    file_info = file_manager.get_file_info(test_file)
    
    # 验证信息
    assert file_info["name"] == "info_test.txt"
    assert file_info["size"] == len(test_content)
    assert file_info["is_file"] is True
    assert file_info["is_dir"] is False


def test_list_files_in_directory(file_manager, temp_dir):
    """测试列出目录文件"""
    # 创建测试文件
    (temp_dir / "file1.txt").write_text("content1")
    (temp_dir / "file2.md").write_text("content2")
    (temp_dir / "file3.pdf").write_bytes(b"pdf content")
    
    # 列出所有文件
    all_files = file_manager.list_files_in_directory(temp_dir)
    assert len(all_files) == 3
    
    # 列出特定模式文件
    txt_files = file_manager.list_files_in_directory(temp_dir, "*.txt")
    assert len(txt_files) == 1
    assert txt_files[0].name == "file1.txt"


@pytest.mark.asyncio
async def test_ensure_directory_exists(file_manager, temp_dir):
    """测试确保目录存在"""
    new_dir = temp_dir / "new" / "nested" / "directory"
    
    result_dir = await file_manager.ensure_directory_exists(new_dir)
    
    assert result_dir.exists()
    assert result_dir.is_dir()
    assert result_dir == new_dir