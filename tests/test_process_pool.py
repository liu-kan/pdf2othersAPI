"""
进程池系统的单元测试
"""
import asyncio
import multiprocessing
import time
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.process_pool import ProcessingWorker, ProcessPool
from app.core.queue_manager import QueueTask
from app.models import JobType, JobStatus


class TestProcessingWorker:
    """ProcessingWorker测试"""
    
    def setup_method(self):
        """测试设置"""
        self.worker = ProcessingWorker(worker_id=1)
    
    @pytest.mark.asyncio
    async def test_worker_initialization(self):
        """测试工作进程初始化"""
        with patch('app.core.process_pool.create_async_engine') as mock_engine, \
             patch('app.core.process_pool.sessionmaker') as mock_sessionmaker:
            
            mock_engine.return_value = MagicMock()
            mock_sessionmaker.return_value = MagicMock()
            
            await self.worker.initialize()
            
            assert self.worker.engine is not None
            assert self.worker.session_factory is not None
            assert self.worker.queue_manager is not None
    
    @pytest.mark.asyncio
    async def test_get_or_create_processing_job_existing(self):
        """测试获取已存在的ProcessingJob"""
        # 模拟数据库会话
        mock_db = AsyncMock()
        
        # 模拟FileRecord
        mock_file_record = MagicMock()
        mock_file_record.id = 1
        mock_db.execute.return_value = MagicMock()
        mock_db.execute.return_value.scalar_one_or_none.side_effect = [
            mock_file_record,  # FileRecord查询结果
            MagicMock()        # ProcessingJob查询结果
        ]
        
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type=JobType.FULL_CONVERSION.value,
            task_id="test_task_id"
        )
        
        result = await self.worker._get_or_create_processing_job(mock_db, task)
        
        assert result is not None
        # 验证数据库查询被调用
        assert mock_db.execute.call_count == 2
    
    @pytest.mark.asyncio
    async def test_get_or_create_processing_job_new(self):
        """测试创建新的ProcessingJob"""
        mock_db = AsyncMock()
        
        # 模拟FileRecord存在但ProcessingJob不存在
        mock_file_record = MagicMock()
        mock_file_record.id = 1
        mock_db.execute.return_value = MagicMock()
        mock_db.execute.return_value.scalar_one_or_none.side_effect = [
            mock_file_record,  # FileRecord查询结果
            None               # ProcessingJob查询结果（不存在）
        ]
        
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type=JobType.FULL_CONVERSION.value,
            task_id="test_task_id"
        )
        
        result = await self.worker._get_or_create_processing_job(mock_db, task)
        
        # 验证新ProcessingJob被添加到数据库
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called()
        mock_db.refresh.assert_called()
    
    @pytest.mark.asyncio
    async def test_get_or_create_processing_job_file_not_found(self):
        """测试FileRecord不存在的情况"""
        mock_db = AsyncMock()
        
        # 模拟FileRecord不存在
        mock_db.execute.return_value = MagicMock()
        mock_db.execute.return_value.scalar_one_or_none.return_value = None
        
        task = QueueTask(
            file_hash="nonexistent",
            collision_id=0,
            job_type=JobType.FULL_CONVERSION.value
        )
        
        with pytest.raises(RuntimeError, match="FileRecord not found"):
            await self.worker._get_or_create_processing_job(mock_db, task)
    
    @pytest.mark.asyncio
    async def test_handle_images(self):
        """测试图片处理"""
        with patch('app.core.process_pool.file_manager.get_images_dir') as mock_get_dir, \
             patch('app.core.process_pool.file_manager.move_file') as mock_move_file, \
             patch('pathlib.Path.exists') as mock_exists:
            
            # 模拟图片目录
            mock_images_dir = MagicMock()
            mock_get_dir.return_value = mock_images_dir
            
            # 模拟图片文件存在
            mock_exists.return_value = True
            
            image_files = ["/tmp/image1.png", "/tmp/image2.jpg"]
            
            await self.worker._handle_images(image_files, "abc123", 0)
            
            # 验证图片移动操作被调用
            assert mock_move_file.call_count == 2


class TestProcessPool:
    """ProcessPool测试"""
    
    def setup_method(self):
        """测试设置"""
        self.process_pool = ProcessPool(pool_size=2)
    
    def test_process_pool_initialization(self):
        """测试进程池初始化"""
        assert self.process_pool.pool_size == 2
        assert self.process_pool.running == False
        assert len(self.process_pool.processes) == 0
    
    def test_process_pool_start_stop(self):
        """测试进程池启动和停止"""
        # 由于涉及真实进程创建，这里只测试基本逻辑
        with patch('multiprocessing.Process') as mock_process:
            mock_process_instance = MagicMock()
            mock_process.return_value = mock_process_instance
            
            # 测试启动
            self.process_pool.start()
            
            assert self.process_pool.running == True
            assert mock_process.call_count == 2  # pool_size=2
            assert len(self.process_pool.processes) == 2
            
            # 测试停止
            mock_process_instance.is_alive.return_value = True
            self.process_pool.stop()
            
            assert self.process_pool.running == False
            mock_process_instance.terminate.assert_called()
            mock_process_instance.join.assert_called()
    
    def test_get_status(self):
        """测试获取进程池状态"""
        with patch('multiprocessing.Process') as mock_process:
            mock_process_instance = MagicMock()
            mock_process_instance.pid = 12345
            mock_process_instance.name = "TestWorker"
            mock_process_instance.is_alive.return_value = True
            mock_process_instance.exitcode = None
            mock_process.return_value = mock_process_instance
            
            self.process_pool.start()
            status = self.process_pool.get_status()
            
            assert status["pool_size"] == 2
            assert status["running"] == True
            assert status["alive_processes"] == 2
            assert status["dead_processes"] == 0
            assert len(status["processes"]) == 2
            
            # 验证进程信息
            process_info = status["processes"][0]
            assert process_info["pid"] == 12345
            assert process_info["name"] == "TestWorker"
            assert process_info["alive"] == True
            assert process_info["exitcode"] is None


class TestTaskProcessing:
    """任务处理测试"""
    
    @pytest.mark.asyncio
    async def test_full_conversion_task(self):
        """测试完整转换任务"""
        worker = ProcessingWorker(worker_id=1)
        
        # 模拟初始化
        worker.engine = MagicMock()
        worker.session_factory = MagicMock()
        worker.queue_manager = MagicMock()
        
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type=JobType.FULL_CONVERSION.value,
            task_id="test_task"
        )
        
        # 模拟数据库会话
        mock_db = AsyncMock()
        worker.session_factory.return_value.__aenter__.return_value = mock_db
        
        # 模拟ProcessingJob
        mock_processing_job = MagicMock()
        mock_processing_job.status = JobStatus.PENDING.value
        mock_processing_job.mark_started = MagicMock()
        mock_processing_job.mark_completed = MagicMock()
        mock_processing_job.update_progress = MagicMock()
        
        with patch.object(worker, '_get_or_create_processing_job') as mock_get_job, \
             patch.object(worker, '_perform_conversion') as mock_perform:
            
            mock_get_job.return_value = mock_processing_job
            mock_perform.return_value = None
            
            await worker._process_task(task)
            
            # 验证任务处理流程
            mock_get_job.assert_called_once_with(mock_db, task)
            mock_processing_job.mark_started.assert_called_once()
            mock_perform.assert_called_once()
            mock_processing_job.mark_completed.assert_called_once()
            
            # 验证数据库提交
            assert mock_db.commit.call_count >= 2
    
    @pytest.mark.asyncio
    async def test_task_processing_error_handling(self):
        """测试任务处理错误处理"""
        worker = ProcessingWorker(worker_id=1)
        worker.error_count = 0
        
        # 模拟初始化
        worker.engine = MagicMock()
        worker.session_factory = MagicMock()
        worker.queue_manager = MagicMock()
        
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type=JobType.FULL_CONVERSION.value
        )
        
        # 模拟数据库会话
        mock_db = AsyncMock()
        worker.session_factory.return_value.__aenter__.return_value = mock_db
        
        # 模拟ProcessingJob
        mock_processing_job = MagicMock()
        mock_processing_job.status = JobStatus.PENDING.value
        mock_processing_job.mark_started = MagicMock()
        mock_processing_job.mark_failed = MagicMock()
        
        with patch.object(worker, '_get_or_create_processing_job') as mock_get_job, \
             patch.object(worker, '_perform_conversion') as mock_perform:
            
            mock_get_job.return_value = mock_processing_job
            mock_perform.side_effect = Exception("Conversion failed")
            
            await worker._process_task(task)
            
            # 验证错误处理
            mock_processing_job.mark_failed.assert_called_once_with("Conversion failed")
            assert worker.error_count == 1


@pytest.mark.asyncio
async def test_worker_process_lifecycle():
    """测试工作进程生命周期"""
    # 这是一个集成测试，测试工作进程的完整生命周期
    
    worker = ProcessingWorker(worker_id=99)
    
    # 模拟初始化成功
    with patch.object(worker, 'initialize') as mock_init, \
         patch.object(worker, '_process_loop') as mock_loop, \
         patch.object(worker, 'cleanup') as mock_cleanup:
        
        mock_init.return_value = None
        mock_loop.return_value = None
        mock_cleanup.return_value = None
        
        # 测试启动
        await worker.start()
        
        # 验证初始化和清理被调用
        mock_init.assert_called_once()
        mock_loop.assert_called_once()
        mock_cleanup.assert_called_once()
        
        # 验证状态
        assert worker.start_time is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])