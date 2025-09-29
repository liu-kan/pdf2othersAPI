"""
混合队列管理器的单元测试
"""
import asyncio
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from app.core.queue_manager import HybridQueueManager, QueueTask, QueueMetadata


class TestQueueTask:
    """QueueTask测试"""
    
    def test_queue_task_creation(self):
        """测试QueueTask创建"""
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type="full_conversion",
            priority=100
        )
        
        assert task.file_hash == "abc123"
        assert task.collision_id == 0
        assert task.job_type == "full_conversion"
        assert task.priority == 100
        assert isinstance(task.created_at, datetime)
    
    def test_queue_task_with_custom_created_at(self):
        """测试QueueTask自定义创建时间"""
        custom_time = datetime(2024, 1, 1, 12, 0, 0)
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type="full_conversion",
            created_at=custom_time
        )
        
        assert task.created_at == custom_time


class TestQueueMetadata:
    """QueueMetadata测试"""
    
    def test_metadata_initialization(self):
        """测试元数据初始化"""
        metadata = QueueMetadata()
        
        assert metadata.last_length == 0
        assert metadata.save_to_db == False
        assert metadata.total_queued == 0
        assert metadata.total_processed == 0
    
    def test_update_length_below_threshold(self):
        """测试更新长度（低于阈值）"""
        metadata = QueueMetadata()
        queue_size_limit = 100
        
        metadata.update_length(30, queue_size_limit)
        
        assert metadata.last_length == 30
        assert metadata.save_to_db == False
    
    def test_update_length_above_threshold(self):
        """测试更新长度（超过阈值）"""
        metadata = QueueMetadata()
        queue_size_limit = 100
        
        metadata.update_length(85, queue_size_limit)  # 85 > 80% of 100
        
        assert metadata.last_length == 85
        assert metadata.save_to_db == True
    
    def test_increment_counters(self):
        """测试计数器增量"""
        metadata = QueueMetadata()
        
        metadata.increment_queued()
        metadata.increment_queued()
        metadata.increment_processed()
        
        assert metadata.total_queued == 2
        assert metadata.total_processed == 1
    
    def test_get_stats(self):
        """测试获取统计信息"""
        metadata = QueueMetadata()
        metadata.last_length = 50
        metadata.save_to_db = True
        metadata.total_queued = 10
        metadata.total_processed = 5
        
        stats = metadata.get_stats()
        
        assert stats["last_length"] == 50
        assert stats["save_to_db"] == True
        assert stats["total_queued"] == 10
        assert stats["total_processed"] == 5
        assert stats["pending_tasks"] == 5


class TestHybridQueueManager:
    """HybridQueueManager测试"""
    
    def setup_method(self):
        """测试设置"""
        self.queue_manager = HybridQueueManager(queue_size=100, low_threshold_ratio=0.5)
        self.mock_db_session = AsyncMock()
        self.mock_db_session.__aenter__.return_value = self.mock_db_session
        self.mock_db_session.__aexit__.return_value = False
    
    def test_initialization(self):
        """测试初始化"""
        assert self.queue_manager.queue_size == 100
        assert self.queue_manager.low_threshold == 50
        assert self.queue_manager.high_threshold == 80
        assert self.queue_manager.memory_queue.maxsize == 100
    
    def test_set_db_session_factory(self):
        """测试设置数据库会话工厂"""
        mock_factory = MagicMock()
        self.queue_manager.set_db_session_factory(mock_factory)
        
        assert self.queue_manager._db_session_factory == mock_factory
    
    @pytest.mark.asyncio
    async def test_add_task_to_memory_queue(self):
        """测试添加任务到内存队列"""
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type="full_conversion"
        )
        
        result = await self.queue_manager.add_task(task)
        
        assert result == True
        assert self.queue_manager.memory_queue.qsize() == 1
        assert self.queue_manager.metadata.total_queued == 1
    
    @pytest.mark.asyncio
    async def test_get_task_from_memory_queue(self):
        """测试从内存队列获取任务"""
        task = QueueTask(
            file_hash="abc123",
            collision_id=0,
            job_type="full_conversion"
        )
        
        await self.queue_manager.add_task(task)
        retrieved_task = await self.queue_manager.get_task()
        
        assert retrieved_task is not None
        assert retrieved_task.file_hash == "abc123"
        assert retrieved_task.collision_id == 0
        assert self.queue_manager.metadata.total_processed == 1
    
    @pytest.mark.asyncio
    async def test_get_task_from_empty_queue(self):
        """测试从空队列获取任务"""
        # 模拟数据库会话
        self.queue_manager.set_db_session_factory(lambda: self.mock_db_session)
        
        # 模拟数据库中没有任务
        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = None
        self.mock_db_session.execute.return_value = db_result
        
        retrieved_task = await self.queue_manager.get_task()
        
        assert retrieved_task is None
    
    @pytest.mark.asyncio
    async def test_queue_status(self):
        """测试获取队列状态"""
        # 添加一些任务
        for i in range(3):
            task = QueueTask(
                file_hash=f"hash{i}",
                collision_id=i,
                job_type="full_conversion"
            )
            await self.queue_manager.add_task(task)
        
        # 模拟数据库会话
        self.queue_manager.set_db_session_factory(lambda: self.mock_db_session)
        db_result = MagicMock()
        db_result.scalars.return_value.all.return_value = []
        self.mock_db_session.execute.return_value = db_result
        
        status = await self.queue_manager.get_queue_status()
        
        assert status["memory_queue_size"] == 3
        assert status["database_queue_size"] == 0
        assert status["total_pending"] == 3
        assert status["queue_capacity"] == 100
        assert status["memory_usage_percent"] == 3.0


@pytest.mark.asyncio
async def test_queue_manager_integration():
    """队列管理器集成测试"""
    queue_manager = HybridQueueManager(queue_size=10, low_threshold_ratio=0.5)
    
    # 添加多个任务
    tasks = []
    for i in range(5):
        task = QueueTask(
            file_hash=f"hash{i}",
            collision_id=i,
            job_type="full_conversion",
            priority=i * 10
        )
        tasks.append(task)
        result = await queue_manager.add_task(task)
        assert result == True
    
    # 验证队列状态
    assert queue_manager.memory_queue.qsize() == 5
    assert queue_manager.metadata.total_queued == 5
    
    # 获取任务
    retrieved_tasks = []
    for i in range(5):
        task = await queue_manager.get_task()
        assert task is not None
        retrieved_tasks.append(task)
    
    # 验证获取的任务
    assert len(retrieved_tasks) == 5
    assert queue_manager.metadata.total_processed == 5
    
    # 验证队列为空
    task = await queue_manager.get_task()
    assert task is None


if __name__ == "__main__":
    # 运行测试
    pytest.main([__file__, "-v"])