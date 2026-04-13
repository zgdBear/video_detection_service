"""
数据库连接和异常事件仓储层
"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import create_engine, func, select, desc
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import settings
from app.core.logging import get_logger
from app.models.schemas import AlertLevelEnum

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """SQLAlchemy 基类"""
    pass


class AlertEvent(Base):
    """异常事件模型"""
    __tablename__ = "alert_events"
    
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    stream_id: Mapped[str] = mapped_column(index=True)
    timestamp: Mapped[datetime] = mapped_column(index=True)
    alert_level: Mapped[str] = mapped_column(index=True)
    detections: Mapped[Optional[list]] = mapped_column(JSONB, default=None)
    frame_data: Mapped[Optional[str]] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


_engine = None
_async_engine = None
_session_factory = None


def get_engine():
    """获取同步引擎（用于表创建）"""
    global _engine
    if _engine is None:
        _engine = create_engine(
            settings.database_url.replace("postgresql://", "postgresql+psycopg2://"),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10
        )
    return _engine


def get_async_engine():
    """获取异步引擎"""
    global _async_engine
    if _async_engine is None:
        _async_engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10
        )
    return _async_engine


def get_session_factory():
    """获取会话工厂"""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_async_engine(),
            class_=AsyncSession,
            expire_on_commit=False
        )
    return _session_factory


async def init_db():
    """初始化数据库表"""
    try:
        async with get_async_engine().begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("数据库表初始化完成")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")


class AlertEventRepository:
    """异常事件仓储"""
    
    def __init__(self):
        self._session_factory = get_session_factory()
    
    async def _get_session(self) -> AsyncSession:
        """获取会话"""
        return self._session_factory()
    
    async def save(
        self,
        stream_id: str,
        alert_level: AlertLevelEnum,
        detections: list,
        frame_data: Optional[str] = None,
        timestamp: Optional[datetime] = None
    ) -> AlertEvent:
        """
        保存异常事件
        
        Args:
            stream_id: 流ID
            alert_level: 告警级别
            detections: 检测结果
            frame_data: 触发帧(Base64)
            timestamp: 触发时间
            
        Returns:
            保存的事件对象
        """
        if not settings.PERSIST_ALERT_EVENTS:
            logger.debug("持久化功能已关闭，跳过保存")
            return None
        
        if not settings.PERSIST_FRAME_DATA:
            frame_data = None
        
        async with self._get_session() as session:
            event = AlertEvent(
                stream_id=stream_id,
                alert_level=alert_level.value if isinstance(alert_level, AlertLevelEnum) else alert_level,
                detections=[d.model_dump() for d in detections] if detections else [],
                frame_data=frame_data,
                timestamp=timestamp or datetime.utcnow()
            )
            session.add(event)
            await session.commit()
            await session.refresh(event)
            
            logger.info(
                f"异常事件已持久化: stream_id={stream_id}, alert_level={alert_level}"
            )
            return event
    
    async def get_by_stream(
        self,
        stream_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[AlertEvent]:
        """按流ID查询异常事件"""
        async with self._get_session() as session:
            stmt = (
                select(AlertEvent)
                .where(AlertEvent.stream_id == stream_id)
                .order_by(desc(AlertEvent.timestamp))
                .limit(limit)
                .offset(offset)
            )
            result = await session.execute(stmt)
            return list(result.scalars().all())
    
    async def get_by_id(self, event_id: int) -> Optional[AlertEvent]:
        """按ID查询异常事件"""
        async with self._get_session() as session:
            stmt = select(AlertEvent).where(AlertEvent.id == event_id)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()
    
    async def query(
        self,
        stream_id: Optional[str] = None,
        alert_level: Optional[AlertLevelEnum] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20
    ) -> tuple[List[AlertEvent], int]:
        """
        分页查询异常事件
        
        Returns:
            (事件列表, 总数)
        """
        async with self._get_session() as session:
            conditions = []
            
            if stream_id:
                conditions.append(AlertEvent.stream_id == stream_id)
            if alert_level:
                conditions.append(AlertEvent.alert_level == alert_level.value)
            if start_time:
                conditions.append(AlertEvent.timestamp >= start_time)
            if end_time:
                conditions.append(AlertEvent.timestamp <= end_time)
            
            count_stmt = select(func.count(AlertEvent.id))
            if conditions:
                count_stmt = count_stmt.where(*conditions)
            
            count_result = await session.execute(count_stmt)
            total = count_result.scalar() or 0
            
            stmt = select(AlertEvent).order_by(desc(AlertEvent.timestamp))
            if conditions:
                stmt = stmt.where(*conditions)
            stmt = stmt.limit(page_size).offset((page - 1) * page_size)
            
            result = await session.execute(stmt)
            events = list(result.scalars().all())
            
            return events, total


_alert_event_repository: Optional[AlertEventRepository] = None


def get_alert_event_repository() -> AlertEventRepository:
    """获取异常事件仓储单例"""
    global _alert_event_repository
    if _alert_event_repository is None:
        _alert_event_repository = AlertEventRepository()
    return _alert_event_repository
