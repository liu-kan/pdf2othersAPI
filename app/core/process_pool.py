"""
独立处理进程池系统
负责后台处理PDF转换任务
"""
import asyncio
import multiprocessing
import signal
import sys
import time
import traceback
from datetime import datetime, timedelta, UTC
from pathlib import Path
from typing import Optional, Dict, Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# 确保可以导入项目模块
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.config import settings
from app.models import FileRecord, ProcessingJob, JobType, JobStatus
from app.core.queue_manager import HybridQueueManager, QueueTask
from app.core import file_manager, mineru_client, pandoc_client


logger = structlog.get_logger(__name__)


def worker_main(worker_id: int):
    """Entry point executed inside each worker process."""

    def _signal_handler(signum, frame):
        logger.info(
            "Received shutdown signal",
            worker_id=worker_id,
            signal=signum
        )
        sys.exit(0)

    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    try:
        worker = ProcessingWorker(worker_id)
        asyncio.run(worker.start())
    except KeyboardInterrupt:
        logger.info("Worker interrupted", worker_id=worker_id)
    except Exception as e:
        logger.error(
            "Worker failed",
            worker_id=worker_id,
            error=str(e),
            exc_info=True
        )


class ProcessingWorker:
    """处理工作进程"""
    
    def __init__(self, worker_id: int):
        self.worker_id = worker_id
        self.running = False
        self.processed_count = 0
        self.error_count = 0
        self.start_time = None
        
        # 设置进程特定的日志
        self.logger = logger.bind(worker_id=worker_id)
        
        # 数据库引擎和会话
        self.engine = None
        self.session_factory = None
        
        # 队列管理器
        self.queue_manager = None
    
    async def initialize(self):
        """初始化工作进程"""
        self.logger.info("Initializing processing worker")
        
        # 创建数据库连接
        self.engine = create_async_engine(
            settings.database.async_url,
            echo=False,
            future=True
        )
        
        self.session_factory = sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
        
        # 初始化队列管理器
        self.queue_manager = HybridQueueManager(
            queue_size=settings.queue_size,
            low_threshold_ratio=0.5
        )
        self.queue_manager.set_db_session_factory(self.session_factory)
        
        self.logger.info("Worker initialized successfully")
    
    async def start(self):
        """启动工作进程"""
        self.logger.info("Starting processing worker")
        self.running = True
        self.start_time = datetime.now(UTC)
        
        try:
            await self.initialize()
            await self._process_loop()
        except Exception as e:
            self.logger.error("Worker failed", error=str(e), exc_info=True)
            raise
        finally:
            await self.cleanup()
    
    async def stop(self):
        """停止工作进程"""
        self.logger.info("Stopping processing worker")
        self.running = False
    
    async def cleanup(self):
        """清理资源"""
        if self.engine:
            await self.engine.dispose()
        
        self.logger.info(
            "Worker cleanup completed",
            processed_count=self.processed_count,
            error_count=self.error_count,
            uptime_seconds=(datetime.now(UTC) - self.start_time).total_seconds() if self.start_time else 0
        )
    
    async def _process_loop(self):
        """主处理循环"""
        while self.running:
            try:
                # 获取任务
                task = await self.queue_manager.get_task()
                
                if task:
                    await self._process_task(task)
                else:
                    # 没有任务，休息一会儿
                    await asyncio.sleep(1)
                    
            except Exception as e:
                self.error_count += 1
                self.logger.error(
                    "Error in processing loop",
                    error=str(e),
                    exc_info=True
                )
                await asyncio.sleep(5)  # 出错后等待5秒再继续
    
    async def _process_task(self, task: QueueTask):
        """处理单个任务"""
        task_start_time = datetime.now(UTC)
        self.logger.info(
            "Processing task",
            file_hash=task.file_hash[:8] + "...",
            collision_id=task.collision_id,
            job_type=task.job_type
        )
        
        async with self.session_factory() as db:
            try:
                # 查找或创建ProcessingJob记录
                processing_job = await self._get_or_create_processing_job(
                    db, task
                )
                
                if processing_job.status != JobStatus.PENDING.value:
                    self.logger.info(
                        "Task already processed or in progress",
                        job_id=processing_job.id,
                        status=processing_job.status
                    )
                    return
                
                # 开始处理任务
                processing_job.mark_started()
                processing_job.task_id = task.task_id
                await db.commit()
                
                # 执行实际的转换处理
                await self._perform_conversion(db, task, processing_job)
                
                # 标记任务完成
                processing_job.mark_completed()
                await db.commit()
                
                self.processed_count += 1
                processing_time = (datetime.now(UTC) - task_start_time).total_seconds()
                
                self.logger.info(
                    "Task completed successfully",
                    file_hash=task.file_hash[:8] + "...",
                    collision_id=task.collision_id,
                    processing_time=processing_time
                )
                
            except Exception as e:
                self.error_count += 1
                error_msg = str(e)
                
                # 标记任务失败
                if 'processing_job' in locals():
                    processing_job.mark_failed(error_msg)
                    await db.commit()
                
                self.logger.error(
                    "Task processing failed",
                    file_hash=task.file_hash[:8] + "...",
                    collision_id=task.collision_id,
                    error=error_msg,
                    exc_info=True
                )
    
    async def _get_or_create_processing_job(
        self, db: AsyncSession, task: QueueTask
    ) -> ProcessingJob:
        """获取或创建ProcessingJob记录"""
        
        # 首先根据文件hash查找FileRecord
        stmt = select(FileRecord).where(
            FileRecord.blake3_hash == task.file_hash,
            FileRecord.collision_id == task.collision_id
        )
        result = await db.execute(stmt)
        file_record = result.scalar_one_or_none()
        
        if not file_record:
            raise RuntimeError(f"FileRecord not found for hash {task.file_hash} collision {task.collision_id}")
        
        # 查找或创建ProcessingJob
        stmt = select(ProcessingJob).where(
            ProcessingJob.file_record_id == file_record.id,
            ProcessingJob.job_type == task.job_type
        ).order_by(ProcessingJob.created_at.desc()).limit(1)
        result = await db.execute(stmt)
        processing_job = result.scalar_one_or_none()
        
        if not processing_job:
            processing_job = ProcessingJob(
                file_record_id=file_record.id,
                job_type=task.job_type,
                status=JobStatus.PENDING.value,
                task_id=task.task_id
            )
            db.add(processing_job)
            await db.commit()
            await db.refresh(processing_job)
        
        return processing_job
    
    async def _perform_conversion(
        self, db: AsyncSession, task: QueueTask, processing_job: ProcessingJob
    ):
        """执行实际的文件转换"""

        # 获取PDF文件路径
        pdf_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "pdf"
        )

        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        # 创建临时工作目录
        temp_dir = file_manager.get_temp_dir(task.file_hash, task.collision_id)

        try:
            if task.job_type == JobType.FULL_CONVERSION.value:
                stmt = select(FileRecord).where(
                    FileRecord.blake3_hash == task.file_hash,
                    FileRecord.collision_id == task.collision_id
                )
                result = await db.execute(stmt)
                file_record = result.scalar_one_or_none()

                if not file_record:
                    raise RuntimeError(
                        f"FileRecord not found for hash {task.file_hash} collision {task.collision_id}"
                    )

                await self._full_conversion(
                    task, pdf_path, temp_dir, processing_job, db, file_record
                )
            elif task.job_type == JobType.PDF_TO_MD.value:
                await self._pdf_to_markdown(task, pdf_path, temp_dir, processing_job, db)
            elif task.job_type == JobType.MD_TO_TXT.value:
                await self._markdown_to_text(task, processing_job, db)
            else:
                raise ValueError(f"Unknown job type: {task.job_type}")
                
        finally:
            # 清理临时文件
            try:
                if temp_dir.exists():
                    import shutil
                    shutil.rmtree(temp_dir)
            except Exception as e:
                self.logger.warning("Failed to cleanup temp directory", error=str(e))
    
    async def _full_conversion(
        self,
        task: QueueTask,
        pdf_path: Path,
        temp_dir: Path,
        processing_job: ProcessingJob,
        db: AsyncSession,
        file_record: FileRecord
    ):
        """完整转换：PDF -> MD -> TXT"""
        
        # 步骤1: PDF转Markdown
        processing_job.update_progress("PDF转Markdown", 0, 2)
        await db.commit()
        
        mineru_result = await mineru_client.convert_pdf_to_markdown(pdf_path, temp_dir)
        
        if not mineru_result.get("markdown_file"):
            raise RuntimeError("MinerU did not generate markdown file")
        
        # 移动Markdown文件到最终位置
        md_storage_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "md"
        )
        await file_manager.move_file(mineru_result["markdown_file"], md_storage_path)
        
        # 处理图片文件
        if mineru_result.get("images"):
            await self._handle_images(
                mineru_result["images"], task.file_hash, task.collision_id
            )
        
        # 步骤2: Markdown转文本
        processing_job.update_progress("Markdown转文本", 1, 2)
        await db.commit()
        
        txt_storage_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "txt"
        )
        await pandoc_client.convert_markdown_to_txt(md_storage_path, txt_storage_path)
        
        processing_job.update_progress("转换完成", 2, 2)
        file_record.is_processed = True
        await db.commit()
    
    async def _pdf_to_markdown(
        self, task: QueueTask, pdf_path: Path, temp_dir: Path,
        processing_job: ProcessingJob, db: AsyncSession
    ):
        """PDF转Markdown"""
        
        processing_job.update_progress("PDF转Markdown", 0, 1)
        await db.commit()
        
        mineru_result = await mineru_client.convert_pdf_to_markdown(pdf_path, temp_dir)
        
        if not mineru_result.get("markdown_file"):
            raise RuntimeError("MinerU did not generate markdown file")
        
        # 移动Markdown文件到最终位置
        md_storage_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "md"
        )
        await file_manager.move_file(mineru_result["markdown_file"], md_storage_path)
        
        # 处理图片文件
        if mineru_result.get("images"):
            await self._handle_images(
                mineru_result["images"], task.file_hash, task.collision_id
            )
        
        processing_job.update_progress("转换完成", 1, 1)
        await db.commit()
    
    async def _markdown_to_text(
        self, task: QueueTask, processing_job: ProcessingJob, db: AsyncSession
    ):
        """Markdown转文本"""
        
        processing_job.update_progress("Markdown转文本", 0, 1)
        await db.commit()
        
        md_storage_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "md"
        )
        
        if not md_storage_path.exists():
            raise FileNotFoundError(f"Markdown file not found: {md_storage_path}")
        
        txt_storage_path = file_manager.get_storage_path(
            task.file_hash, task.collision_id, "txt"
        )
        
        await pandoc_client.convert_markdown_to_txt(md_storage_path, txt_storage_path)
        
        processing_job.update_progress("转换完成", 1, 1)
        await db.commit()
    
    async def _handle_images(
        self, image_files: list, file_hash: str, collision_id: int
    ):
        """处理图片文件"""
        if not image_files:
            return
        
        images_dir = file_manager.get_images_dir(file_hash, collision_id)
        
        for image_path in image_files:
            try:
                image_path = Path(image_path)
                if not image_path.exists():
                    continue
                
                # 移动图片到最终位置
                final_image_path = images_dir / image_path.name
                await file_manager.move_file(image_path, final_image_path)
                
            except Exception as e:
                self.logger.warning(
                    f"Failed to handle image {image_path}",
                    error=str(e)
                )


class ProcessPool:
    """进程池管理器"""
    
    def __init__(self, pool_size: int = None):
        self.pool_size = pool_size or settings.vllm_parallel_size
        self.processes = []
        self.running = False
        
        logger.info("ProcessPool initialized", pool_size=self.pool_size)
    
    def start(self):
        """启动进程池"""
        logger.info("Starting process pool")
        self.running = True
        
        for i in range(self.pool_size):
            process = multiprocessing.Process(
                target=worker_main,
                args=(i,),
                name=f"ProcessingWorker-{i}"
            )
            process.start()
            self.processes.append(process)
            
        logger.info(f"Started {len(self.processes)} worker processes")
    
    def stop(self):
        """停止进程池"""
        logger.info("Stopping process pool")
        self.running = False
        
        # 发送终止信号给所有进程
        for process in self.processes:
            if process.is_alive():
                process.terminate()
        
        # 等待进程退出
        for process in self.processes:
            process.join(timeout=30)
            if process.is_alive():
                logger.warning(f"Force killing process {process.pid}")
                process.kill()
                process.join()
        
        self.processes.clear()
        logger.info("Process pool stopped")
    
    def get_status(self) -> Dict[str, Any]:
        """获取进程池状态"""
        alive_count = sum(1 for p in self.processes if p.is_alive())
        
        return {
            "pool_size": self.pool_size,
            "running": self.running,
            "alive_processes": alive_count,
            "dead_processes": len(self.processes) - alive_count,
            "processes": [
                {
                    "pid": p.pid,
                    "name": p.name,
                    "alive": p.is_alive(),
                    "exitcode": p.exitcode
                }
                for p in self.processes
            ]
        }


# 全局进程池实例
process_pool = ProcessPool()


def start_background_processing():
    """启动后台处理"""
    process_pool.start()


def stop_background_processing():
    """停止后台处理"""
    process_pool.stop()
