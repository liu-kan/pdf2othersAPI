"""
异步转换API的单元测试
"""
import uuid
from datetime import datetime, UTC
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from main import app
from tests.conftest import test_app
from app.models import FileRecord, ProcessingJob, JobType, JobStatus
from app.schemas import AsyncTaskStatus, JobStatus as SchemaJobStatus


"""
异步转换API的单元测试
"""
import uuid
from datetime import datetime, UTC
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from main import app
from tests.conftest import test_app
from app.models import FileRecord, ProcessingJob, JobType, JobStatus
from app.schemas import AsyncTaskStatus, JobStatus as SchemaJobStatus


@pytest.mark.asyncio
class TestAsyncConvertAPI:
    """异步转换API测试"""
    
    def setup_method(self):
        """测试设置"""
        self.client = TestClient(test_app)
    
    def test_submit_valid_pdf(self, test_db):
        """测试提交有效PDF文件"""
        # 模拟PDF文件内容
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\nxref\n"
        
        with patch('app.api.async_convert.HashCalculator.calculate_content_hashes') as mock_hash, \
             patch('app.api.async_convert.get_file_by_hash') as mock_get_file, \
             patch('app.api.async_convert.create_file_record') as mock_create_file, \
             patch('app.api.async_convert.file_manager.save_uploaded_file') as mock_save_file, \
             patch('app.api.async_convert.queue_manager.add_task') as mock_add_task:
            
            # 设置模拟返回值
            mock_hash.return_value = ("abc123hash", "def456hash")
            mock_get_file.return_value = None  # 文件不存在
            
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_file_record.collision_id = 0
            mock_create_file.return_value = mock_file_record
            
            mock_save_file.return_value = "/path/to/saved/file.pdf"
            mock_add_task.return_value = True
            
            # 发送请求
            response = self.client.post(
                "/api/v1/convert/submit",
                files={"file": ("test.pdf", pdf_content, "application/pdf")},
                data={"output_format": "both"}
            )
            
            # 验证响应
            assert response.status_code == 200
            data = response.json()
            
            assert data["status"] == AsyncTaskStatus.ACCEPTED.value
            assert data["file_hash"] == "abc123hash"
            assert data["collision_id"] == 0
            assert data["check_interval_seconds"] > 0
            assert "task_id" in data
    
    def test_submit_invalid_file_format(self):
        """测试提交无效文件格式"""
        # 模拟非PDF文件
        txt_content = b"This is not a PDF file"
        
        response = self.client.post(
            "/api/v1/convert/submit",
            files={"file": ("test.txt", txt_content, "text/plain")},
            data={"output_format": "both"}
        )
        
        assert response.status_code == 400
        assert "Only PDF files are supported" in response.json()["detail"]
    
    def test_submit_invalid_output_format(self):
        """测试提交无效输出格式"""
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\nxref\n"
        
        response = self.client.post(
            "/api/v1/convert/submit",
            files={"file": ("test.pdf", pdf_content, "application/pdf")},
            data={"output_format": "invalid_format"}
        )
        
        assert response.status_code == 400
        assert "Invalid output format" in response.json()["detail"]
    
    @pytest.mark.asyncio
    async def test_submit_existing_completed_file(self, test_db):
        """测试提交已完成的文件"""
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\nxref\n"
        
        with patch('app.api.async_convert.HashCalculator.calculate_content_hashes') as mock_hash, \
             patch('app.api.async_convert.get_file_by_hash') as mock_get_file:
            
            # 设置模拟返回值
            mock_hash.return_value = ("abc123hash", "def456hash")
            
            # 模拟已存在且已处理的文件
            mock_existing_file = MagicMock()
            mock_existing_file.id = 1
            mock_existing_file.collision_id = 0
            mock_existing_file.is_processed = True
            mock_get_file.return_value = mock_existing_file
            
            response = self.client.post(
                "/api/v1/convert/submit",
                files={"file": ("test.pdf", pdf_content, "application/pdf")},
                data={"output_format": "both"}
            )
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["status"] == AsyncTaskStatus.EXISTING_COMPLETED.value
            assert data["check_interval_seconds"] == 0
            assert "已存在且已处理完成" in data["message"]
    
    @pytest.mark.asyncio
    async def test_submit_file_too_large(self, test_db):
        """测试提交过大文件"""
        # 创建超大文件内容（模拟）
        large_content = b"x" * (200 * 1024 * 1024)  # 200MB
        
        with patch('app.config.settings.performance.max_file_size_mb', 100):
            response = self.client.post(
                "/api/v1/convert/submit",
                files={"file": ("large.pdf", large_content, "application/pdf")},
                data={"output_format": "both"}
            )
            
            assert response.status_code == 413
            assert "File too large" in response.json()["detail"]


@pytest.mark.asyncio
class TestStatusAPI:
    """状态查询API测试"""
    
    def setup_method(self):
        """测试设置"""
        self.client = TestClient(test_app)
    
    def test_get_status_completed_task(self, test_db):
        """测试获取已完成任务状态"""
        with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file, \
             patch('app.api.async_convert._get_latest_processing_job') as mock_get_job, \
             patch('app.api.async_convert._build_conversion_results') as mock_build_results:
            
            # 模拟文件记录
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_file_record.blake3_hash = "abc123hash"
            mock_file_record.collision_id = 0
            mock_get_file.return_value = mock_file_record
            
            # 模拟已完成的处理任务
            mock_processing_job = MagicMock()
            mock_processing_job.id = 1
            mock_processing_job.status = JobStatus.COMPLETED.value
            mock_processing_job.task_id = str(uuid.uuid4())
            mock_processing_job.created_at = datetime.now(UTC)
            mock_processing_job.get_progress_info.return_value = None
            mock_get_job.return_value = mock_processing_job
            
            # 模拟转换结果
            from app.schemas import ConversionResults
            mock_results = ConversionResults(
                markdown={"url": "http://test.com/test.md", "size": 1024},
                txt={"url": "http://test.com/test.txt", "size": 512}
            )
            mock_build_results.return_value = mock_results
            
            response = self.client.get(
                "/api/v1/convert/status",
                params={"hash": "abc123hash", "cid": 0}
            )
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["status"] == SchemaJobStatus.COMPLETED.value
            assert data["file_hash"] == "abc123hash"
            assert data["collision_id"] == 0
            assert data["check_interval_seconds"] == 0
            assert "results" in data
    
    def test_get_status_in_progress_task(self, test_db):
        """测试获取进行中任务状态"""
        with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file, \
             patch('app.api.async_convert._get_latest_processing_job') as mock_get_job:
            
            # 模拟文件记录
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_get_file.return_value = mock_file_record
            
            # 模拟进行中的处理任务
            mock_processing_job = MagicMock()
            mock_processing_job.status = JobStatus.IN_PROGRESS.value
            mock_processing_job.task_id = str(uuid.uuid4())
            mock_processing_job.created_at = datetime.now(UTC)
            mock_processing_job.get_progress_info.return_value = {
                "current_step": "PDF转Markdown",
                "completed_steps": 1,
                "total_steps": 2,
                "percentage": 50.0
            }
            mock_processing_job.estimate_completion_time.return_value = datetime.now(UTC)
            mock_get_job.return_value = mock_processing_job
            
            response = self.client.get(
                "/api/v1/convert/status",
                params={"hash": "abc123hash", "cid": 0}
            )
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["status"] == SchemaJobStatus.IN_PROGRESS.value
            assert data["check_interval_seconds"] > 0
            assert "progress" in data
            assert data["progress"]["percentage"] == 50.0
    
    def test_get_status_failed_task(self, test_db):
        """测试获取失败任务状态"""
        with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file, \
             patch('app.api.async_convert._get_latest_processing_job') as mock_get_job:
            
            # 模拟文件记录
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_get_file.return_value = mock_file_record
            
            # 模拟失败的处理任务
            mock_processing_job = MagicMock()
            mock_processing_job.status = JobStatus.FAILED.value
            mock_processing_job.task_id = str(uuid.uuid4())
            mock_processing_job.created_at = datetime.now(UTC)
            mock_processing_job.error_message = "Conversion failed due to invalid PDF"
            mock_get_job.return_value = mock_processing_job
            
            response = self.client.get(
                "/api/v1/convert/status",
                params={"hash": "abc123hash", "cid": 0}
            )
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["status"] == SchemaJobStatus.FAILED.value
            assert data["check_interval_seconds"] == 0
            assert data["error_message"] == "Conversion failed due to invalid PDF"
    
    def test_get_status_file_not_found(self, test_db):
        """测试获取不存在文件的状态"""
        with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file:
            mock_get_file.return_value = None
            
            response = self.client.get(
                "/api/v1/convert/status",
                params={"hash": "nonexistent", "cid": 0}
            )
            
            assert response.status_code == 404
            assert "File not found" in response.json()["detail"]
    
    def test_get_status_job_not_found(self, test_db):
        """测试获取不存在任务的状态"""
        with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file, \
             patch('app.api.async_convert._get_latest_processing_job') as mock_get_job:
            
            # 模拟文件记录存在
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_get_file.return_value = mock_file_record
            
            # 模拟没有处理任务
            mock_get_job.return_value = None
            
            response = self.client.get(
                "/api/v1/convert/status",
                params={"hash": "abc123hash", "cid": 0}
            )
            
            assert response.status_code == 404
            assert "Processing job not found" in response.json()["detail"]


@pytest.mark.asyncio
async def test_api_integration(test_db):
    """API集成测试"""
    from httpx import ASGITransport
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as ac:
        # 测试提交任务
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\nxref\n"
        
        with patch('app.api.async_convert.HashCalculator.calculate_content_hashes') as mock_hash, \
             patch('app.api.async_convert.get_file_by_hash') as mock_get_file, \
             patch('app.api.async_convert.create_file_record') as mock_create_file, \
             patch('app.api.async_convert.file_manager.save_uploaded_file') as mock_save_file, \
             patch('app.api.async_convert.queue_manager.add_task') as mock_add_task:
            
            # 设置模拟
            mock_hash.return_value = ("test_hash", "test_sha256")
            mock_get_file.return_value = None
            
            mock_file_record = MagicMock()
            mock_file_record.id = 1
            mock_file_record.collision_id = 0
            mock_create_file.return_value = mock_file_record
            
            mock_save_file.return_value = "/path/to/file.pdf"
            mock_add_task.return_value = True
            
            # 提交任务
            submit_response = await ac.post(
                "/api/v1/convert/submit",
                files={"file": ("test.pdf", pdf_content, "application/pdf")},
                data={"output_format": "both"}
            )
            
            assert submit_response.status_code == 200
            submit_data = submit_response.json()
            
            # 查询状态
            with patch('app.api.async_convert._get_file_record_by_hash_and_collision') as mock_get_file_status, \
                 patch('app.api.async_convert._get_latest_processing_job') as mock_get_job_status:
                
                mock_get_file_status.return_value = mock_file_record
                
                mock_job = MagicMock()
                mock_job.status = JobStatus.PENDING.value
                mock_job.task_id = submit_data["task_id"]
                mock_job.created_at = datetime.now(UTC)
                mock_get_job_status.return_value = mock_job
                
                status_response = await ac.get(
                    "/api/v1/convert/status",
                    params={
                        "hash": submit_data["file_hash"],
                        "cid": submit_data["collision_id"]
                    }
                )
                
                assert status_response.status_code == 200
                status_data = status_response.json()
                
                assert status_data["task_id"] == submit_data["task_id"]
                assert status_data["status"] == SchemaJobStatus.PENDING.value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])