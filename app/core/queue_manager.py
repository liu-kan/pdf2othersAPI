"""
混合队列管理系统
支持内存队列和数据库队列的混合使用
"""
import asyncio
import logging
from datetime import datetime, timedelta, UTC
from queue import Queue, Empty
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from threading import Lock

import structlog
from sqlalchemy import select, delete, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import JobsQueue
from app.database import get_database_session


logger = structlog.get_logger(__name__)


@dataclass
class QueueTask:
    """队列任务数据结构"""
    file_hash: str
    collision_id: int
    job_type: str
    priority: int = 100
    task_id: Optional[str] = None
    created_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now(UTC)


class QueueMetadata:
    """队列元数据管理"""
    def __init__(self):
        self.lock = Lock()
        self.last_length = 0
        self.save_to_db = False
        self.total_queued = 0
        self.total_processed = 0
    
    def update_length(self, current_length: int, queue_size_limit: int):
        """更新队列长度并决定是否需要存储到数据库"""
        with self.lock:
            self.last_length = current_length
            high_threshold = queue_size_limit * 4 // 5  # 80%
            self.save_to_db = current_length >= high_threshold
    
    def should_save_to_db(self) -> bool:
        """是否应该保存到数据库"""
        with self.lock:
            return self.save_to_db
    
    def increment_queued(self):
        """增加排队任务计数"""
        with self.lock:
            self.total_queued += 1
    
    def increment_processed(self):
        """增加已处理任务计数"""
        with self.lock:
            self.total_processed += 1
    
    def get_stats(self) -> Dict[str, Any]:
        """获取队列统计信息"""
        with self.lock:
            return {
                "last_length": self.last_length,
                "save_to_db": self.save_to_db,
                "total_queued": self.total_queued,
                "total_processed": self.total_processed,
                "pending_tasks": self.total_queued - self.total_processed
            }


class HybridQueueManager:
    """混合队列管理器"""
    
    def __init__(self, queue_size: int = 4096, low_threshold_ratio: float = 0.5):
        self.queue_size = queue_size
        self.low_threshold = int(queue_size * low_threshold_ratio)
        self.high_threshold = int(queue_size * 0.8)
        
        # 内存队列（线程安全）
        self.memory_queue: Queue[QueueTask] = Queue(maxsize=queue_size)
        
        # 队列元数据
        self.metadata = QueueMetadata()
        
        # 数据库会话工厂
        self._db_session_factory = None
        
        logger.info(
            "HybridQueueManager initialized",
            queue_size=queue_size,
            low_threshold=self.low_threshold,
            high_threshold=self.high_threshold
        )
    
    def set_db_session_factory(self, session_factory):
        """设置数据库会话工厂"""
        self._db_session_factory = session_factory
    
    async def add_task(self, task: QueueTask) -> bool:
        """添加任务到队列"""
        current_size = self.memory_queue.qsize()
        self.metadata.update_length(current_size, self.queue_size)
        
        try:
            if self.metadata.should_save_to_db():
                # 队列接近满载，存储到数据库
                await self._add_to_database(task)
                logger.info(
                    "Task added to database queue",
                    file_hash=task.file_hash[:8] + "...",
                    collision_id=task.collision_id,
                    job_type=task.job_type,
                    queue_size=current_size
                )
            else:
                # 存储到内存队列
                self.memory_queue.put_nowait(task)
                logger.info(
                    "Task added to memory queue",
                    file_hash=task.file_hash[:8] + "...",
                    collision_id=task.collision_id,
                    job_type=task.job_type,
                    queue_size=current_size + 1
                )
            
            self.metadata.increment_queued()
            return True
            
        except Exception as e:
            logger.error(
                "Failed to add task to queue",
                error=str(e),
                file_hash=task.file_hash[:8] + "...",
                collision_id=task.collision_id
            )
            return False
    
    async def get_task(self) -> Optional[QueueTask]:
        """从队列获取任务"""
        # 首先尝试从内存队列获取
        try:
            task = self.memory_queue.get_nowait()
            self.metadata.increment_processed()
            
            logger.debug(
                "Task retrieved from memory queue",
                file_hash=task.file_hash[:8] + "...",
                collision_id=task.collision_id
            )
            
            # 检查是否需要从数据库回填内存队列
            current_size = self.memory_queue.qsize()
            if current_size < self.low_threshold:
                await self._backfill_from_database()
            
            return task
            
        except Empty:
            # 内存队列为空，从数据库获取
            task = await self._get_from_database()
            if task:
                self.metadata.increment_processed()
                logger.debug(
                    "Task retrieved from database queue",
                    file_hash=task.file_hash[:8] + "...",
                    collision_id=task.collision_id
                )
            
            return task
    
    async def _add_to_database(self, task: QueueTask):
        """添加任务到数据库队列"""
        if not self._db_session_factory:
            raise RuntimeError("Database session factory not set")
        
        async with self._db_session_factory() as db:
            queue_item = JobsQueue(
                file_hash=task.file_hash,
                collision_id=task.collision_id,
                job_type=task.job_type,
                priority=task.priority,
                created_at=task.created_at or datetime.now(UTC)
            )
            
            db.add(queue_item)
            await db.commit()
    
    async def _get_from_database(self) -> Optional[QueueTask]:
        """从数据库队列获取任务"""
        if not self._db_session_factory:
            return None
        
        async with self._db_session_factory() as db:
            # 获取优先级最高、创建时间最早的未处理任务
            stmt = select(JobsQueue).where(
                JobsQueue.is_processed == False
            ).order_by(
                JobsQueue.priority.asc(),
                JobsQueue.created_at.asc()
            ).limit(1)
            
            result = await db.execute(stmt)
            queue_item = result.scalar_one_or_none()
            
            if queue_item:
                # 标记为已处理
                queue_item.mark_processed()
                await db.commit()
                
                # 转换为QueueTask对象
                return QueueTask(
                    file_hash=queue_item.file_hash,
                    collision_id=queue_item.collision_id,
                    job_type=queue_item.job_type,
                    priority=queue_item.priority,
                    created_at=queue_item.created_at
                )
            
            return None
    
    async def _backfill_from_database(self):
        """从数据库回填内存队列"""
        if not self._db_session_factory:
            return
        
        try:
            batch_size = min(32, self.low_threshold)  # 一次最多回填32个任务
            
            async with self._db_session_factory() as db:
                # 获取一批未处理的任务
                stmt = select(JobsQueue).where(
                    JobsQueue.is_processed == False
                ).order_by(
                    JobsQueue.priority.asc(),
                    JobsQueue.created_at.asc()
                ).limit(batch_size)
                
                result = await db.execute(stmt)
                queue_items = result.scalars().all()
                
                backfilled_count = 0
                for queue_item in queue_items:
                    try:
                        task = QueueTask(
                            file_hash=queue_item.file_hash,
                            collision_id=queue_item.collision_id,
                            job_type=queue_item.job_type,
                            priority=queue_item.priority,
                            created_at=queue_item.created_at
                        )
                        
                        self.memory_queue.put_nowait(task)
                        
                        # 标记为已处理
                        queue_item.mark_processed()
                        backfilled_count += 1
                        
                    except:
                        # 内存队列已满，停止回填
                        break
                
                if backfilled_count > 0:
                    await db.commit()
                    logger.info(
                        "Backfilled tasks from database to memory queue",
                        count=backfilled_count
                    )
                    
        except Exception as e:
            logger.warning(
                "Failed to backfill from database",
                error=str(e)
            )
    
    async def get_queue_status(self) -> Dict[str, Any]:
        """获取队列状态"""
        memory_size = self.memory_queue.qsize()
        
        # 获取数据库中的待处理任务数
        db_pending = 0
        if self._db_session_factory:
            try:
                async with self._db_session_factory() as db:
                    stmt = select(JobsQueue).where(JobsQueue.is_processed == False)
                    result = await db.execute(stmt)
                    db_pending = len(result.scalars().all())
            except Exception as e:
                logger.warning("Failed to get database queue size", error=str(e))
        
        stats = self.metadata.get_stats()
        
        return {
            "memory_queue_size": memory_size,
            "database_queue_size": db_pending,
            "total_pending": memory_size + db_pending,
            "queue_capacity": self.queue_size,
            "memory_usage_percent": (memory_size / self.queue_size) * 100,
            "is_saving_to_db": self.metadata.should_save_to_db(),
            "thresholds": {
                "low": self.low_threshold,
                "high": self.high_threshold
            },
            **stats
        }
    
    async def cleanup_old_processed_tasks(self, days: int = 7):
        """清理数据库中的旧的已处理任务"""
        if not self._db_session_factory:
            return
        
        cutoff_date = datetime.now(UTC) - timedelta(days=days)
        
        async with self._db_session_factory() as db:
            stmt = delete(JobsQueue).where(
                and_(
                    JobsQueue.is_processed == True,
                    JobsQueue.processed_at < cutoff_date
                )
            )
            
            result = await db.execute(stmt)
            await db.commit()
            
            deleted_count = result.rowcount
            if deleted_count > 0:
                logger.info(
                    "Cleaned up old processed tasks",
                    deleted_count=deleted_count,
                    cutoff_date=cutoff_date
                )


# 全局队列管理器实例
queue_manager = HybridQueueManager()


async def initialize_queue_manager():
    """初始化队列管理器"""
    queue_manager.set_db_session_factory(get_database_session)
    logger.info("Queue manager initialized with database session factory")
