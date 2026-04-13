"""
流管理器
负责多路RTSP流的拉取、检测处理、结果推送
"""
import asyncio
import base64
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

import cv2
import numpy as np

from app.core.config import settings
from app.core.logging import get_logger
from app.models.schemas import (
    AlertLevelEnum,
    DetectionResponse,
    StreamOnlineEnum,
    StreamStatusEnum,
)
from app.services.detection_service import get_detection_service

logger = get_logger(__name__)


@dataclass
class StreamContext:
    """流上下文"""
    stream_id: str
    rtsp_url: str
    fps: int = settings.STREAM_FRAME_FPS
    status: StreamStatusEnum = StreamStatusEnum.STOPPED
    online: StreamOnlineEnum = StreamOnlineEnum.OFFLINE
    frame_count: int = 0
    error_message: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    
    def to_dict(self) -> dict:
        return {
            "stream_id": self.stream_id,
            "rtsp_url": self.rtsp_url,
            "fps": self.fps,
            "status": self.status.value,
            "online": self.online.value,
            "frame_count": self.frame_count,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None
        }


class StreamManager:
    """
    流管理器
    
    负责：
    - 多路RTSP流拉取（后台线程）
    - 调用检测服务
    - 结果推送到WebSocket
    - 触发异常持久化
    """
    
    def __init__(self):
        self.streams: Dict[str, StreamContext] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._stop_events: Dict[str, threading.Event] = {}
        self._detection_service = get_detection_service()
        self._websocket_manager: Optional['WebSocketManager'] = None
        self._frame_interval = 1.0 / settings.RTSP_DEFAULT_FPS
    
    def set_websocket_manager(self, manager: 'WebSocketManager'):
        """设置WebSocket管理器"""
        self._websocket_manager = manager
    
    def create_stream(self, stream_id: str, rtsp_url: str, fps: int = 30) -> StreamContext:
        """
        创建一路流
        
        Args:
            stream_id: 流ID
            rtsp_url: RTSP地址
            fps: 处理帧率
            
        Returns:
            StreamContext
        """
        if stream_id in self.streams:
            raise ValueError(f"流 {stream_id} 已存在")
        
        ctx = StreamContext(
            stream_id=stream_id,
            rtsp_url=rtsp_url,
            fps=fps
        )
        self.streams[stream_id] = ctx
        
        logger.info(f"创建流 {stream_id}: {rtsp_url}")
        return ctx
    
    def start(self, stream_id: str) -> StreamContext:
        """
        启动一路流
        
        Args:
            stream_id: 流ID
            
        Returns:
            StreamContext
        """
        if stream_id not in self.streams:
            raise ValueError(f"流 {stream_id} 不存在")
        
        ctx = self.streams[stream_id]
        
        if ctx.status == StreamStatusEnum.RUNNING:
            logger.warning(f"流 {stream_id} 已在运行中")
            return ctx
        
        ctx.status = StreamStatusEnum.STARTING
        ctx.error_message = None
        
        stop_event = threading.Event()
        self._stop_events[stream_id] = stop_event
        
        thread = threading.Thread(
            target=self._run_stream,
            args=(stream_id, stop_event),
            daemon=True
        )
        self._threads[stream_id] = thread
        thread.start()
        
        logger.info(f"启动流 {stream_id}")
        return ctx
    
    def stop(self, stream_id: str):
        """
        停止一路流
        
        Args:
            stream_id: 流ID
        """
        if stream_id not in self.streams:
            raise ValueError(f"流 {stream_id} 不存在")
        
        ctx = self.streams[stream_id]
        
        if stream_id in self._stop_events:
            self._stop_events[stream_id].set()
        
        if stream_id in self._threads:
            self._threads[stream_id].join(timeout=5)
            del self._threads[stream_id]
        
        if stream_id in self._stop_events:
            del self._stop_events[stream_id]
        
        ctx.status = StreamStatusEnum.STOPPED
        logger.info(f"停止流 {stream_id}")
    
    def enable(self, stream_id: str):
        """上线：开启结果推送"""
        if stream_id not in self.streams:
            raise ValueError(f"流 {stream_id} 不存在")
        
        ctx = self.streams[stream_id]
        ctx.online = StreamOnlineEnum.ONLINE
        logger.info(f"流 {stream_id} 上线")
    
    def disable(self, stream_id: str):
        """下线：暂停结果推送"""
        if stream_id not in self.streams:
            raise ValueError(f"流 {stream_id} 不存在")
        
        ctx = self.streams[stream_id]
        ctx.online = StreamOnlineEnum.OFFLINE
        logger.info(f"流 {stream_id} 下线")
    
    def get_stream(self, stream_id: str) -> Optional[StreamContext]:
        """获取流上下文"""
        return self.streams.get(stream_id)
    
    def get_all_streams(self) -> List[StreamContext]:
        """获取所有流"""
        return list(self.streams.values())
    
    def delete_stream(self, stream_id: str):
        """删除流"""
        if stream_id in self.streams:
            self.stop(stream_id)
            del self.streams[stream_id]
            logger.info(f"删除流 {stream_id}")
    
    def _run_stream(self, stream_id: str, stop_event: threading.Event):
        """
        流处理线程
        
        Args:
            stream_id: 流ID
            stop_event: 停止事件
        """
        ctx = self.streams[stream_id]
        cap = None
        
        try:
            logger.info(f"开始拉取流 {stream_id}: {ctx.rtsp_url}")
            
            cap = cv2.VideoCapture(ctx.rtsp_url)
            
            if not cap.isOpened():
                raise RuntimeError(f"无法打开RTSP流: {ctx.rtsp_url}")
            
            ctx.status = StreamStatusEnum.RUNNING
            ctx.started_at = datetime.utcnow()
            ctx.frame_count = 0
            
            frame_interval = 1.0 / ctx.fps
            last_frame_time = time.time()
            
            while not stop_event.is_set():
                current_time = time.time()
                
                if current_time - last_frame_time < frame_interval:
                    time.sleep(0.01)
                    continue
                
                ret, frame = cap.read()
                
                if not ret:
                    logger.warning(f"流 {stream_id} 读取失败，尝试重连...")
                    self._reconnect_stream(stream_id, cap)
                    continue
                
                last_frame_time = current_time
                ctx.frame_count += 1
                
                self._process_frame(stream_id, frame, ctx.frame_count)
            
        except Exception as e:
            logger.error(f"流 {stream_id} 处理异常: {e}", exc_info=True)
            ctx.status = StreamStatusEnum.ERROR
            ctx.error_message = str(e)
        
        finally:
            if cap:
                cap.release()
            ctx.status = StreamStatusEnum.STOPPED
            logger.info(f"流 {stream_id} 线程结束")
    
    def _reconnect_stream(self, stream_id: str, cap: cv2.VideoCapture):
        """重连RTSP流"""
        ctx = self.streams[stream_id]
        
        for i in range(3):
            time.sleep(settings.RTSP_RECONNECT_DELAY)
            
            cap.release()
            cap = cv2.VideoCapture(ctx.rtsp_url)
            
            if cap.isOpened():
                logger.info(f"流 {stream_id} 重连成功")
                return
        
        raise RuntimeError(f"流 {stream_id} 重连失败")
    
    def _process_frame(self, stream_id: str, frame: np.ndarray, frame_id: int):
        """
        处理单帧
        
        Args:
            stream_id: 流ID
            frame: 视频帧
            frame_id: 帧编号
        """
        start_time = time.time()
        
        try:
            result = self._detection_service.process_frame(frame)
            
            processing_time_ms = (time.time() - start_time) * 1000
            
            response = DetectionResponse(
                stream_id=stream_id,
                frame_id=frame_id,
                alert_level=result['alert_level'],
                detections=result['detections'],
                analysis=result['analysis'],
                processing_time_ms=processing_time_ms,
                timestamp=datetime.utcnow()
            )
            
            ctx = self.streams[stream_id]
            
            if ctx.online == StreamOnlineEnum.ONLINE:
                self._push_result(stream_id, response)
            
            if result['alert_level'] != AlertLevelEnum.NONE:
                self._handle_alert(stream_id, frame, response)
            
        except Exception as e:
            logger.error(f"帧处理失败: {e}", exc_info=True)
    
    def _push_result(self, stream_id: str, response: DetectionResponse):
        """推送结果到WebSocket"""
        if self._websocket_manager:
            asyncio.create_task(
                self._websocket_manager.broadcast_to_stream(stream_id, response)
            )
    
    def _handle_alert(self, stream_id: str, frame: np.ndarray, response: DetectionResponse):
        """
        处理告警
        
        - 记录日志
        - 持久化异常事件
        """
        logger.warning(
            f"检测到异常: stream_id={stream_id}, "
            f"alert_level={response.alert_level}, "
            f"detections={len(response.detections)}"
        )
        
        if not settings.PERSIST_ALERT_EVENTS:
            return
        
        if response.alert_level == AlertLevelEnum.NONE:
            return
        
        frame_data = None
        if settings.PERSIST_FRAME_DATA:
            _, buffer = cv2.imencode('.jpg', frame)
            frame_data = base64.b64encode(buffer).decode('utf-8')
        
        try:
            from app.services.event_persistence import get_alert_event_repository
            repo = get_alert_event_repository()
            
            asyncio.create_task(
                repo.save(
                    stream_id=stream_id,
                    alert_level=response.alert_level,
                    detections=response.detections,
                    frame_data=frame_data,
                    timestamp=response.timestamp
                )
            )
        except Exception as e:
            logger.error(f"异常事件持久化失败: {e}")


_stream_manager: Optional[StreamManager] = None


def get_stream_manager() -> StreamManager:
    """获取流管理器单例"""
    global _stream_manager
    if _stream_manager is None:
        _stream_manager = StreamManager()
    return _stream_manager


class WebSocketManager:
    """WebSocket连接管理器"""
    
    def __init__(self):
        self._connections: Dict[str, List['websockets.WebSocketServerProtocol']] = {}
    
    async def connect(self, stream_id: str, websocket):
        """连接"""
        if stream_id not in self._connections:
            self._connections[stream_id] = []
        self._connections[stream_id].append(websocket)
        logger.info(f"WebSocket连接: stream_id={stream_id}, 当前连接数={len(self._connections[stream_id])}")
    
    async def disconnect(self, stream_id: str, websocket):
        """断开连接"""
        if stream_id in self._connections:
            self._connections[stream_id].remove(websocket)
            logger.info(f"WebSocket断开: stream_id={stream_id}, 当前连接数={len(self._connections[stream_id])}")
    
    async def broadcast_to_stream(self, stream_id: str, message):
        """向指定流的所有连接广播消息"""
        if stream_id not in self._connections:
            return
        
        message_json = message.model_dump_json()
        
        disconnected = []
        for websocket in self._connections[stream_id]:
            try:
                await websocket.send(message_json)
            except Exception as e:
                logger.warning(f"WebSocket发送失败: {e}")
                disconnected.append(websocket)
        
        for ws in disconnected:
            await self.disconnect(stream_id, ws)
    
    async def broadcast_to_all(self, message):
        """广播到所有连接"""
        for stream_id in self._connections:
            await self.broadcast_to_stream(stream_id, message)


_websocket_manager: Optional[WebSocketManager] = None


def get_websocket_manager() -> WebSocketManager:
    """获取WebSocket管理器单例"""
    global _websocket_manager
    if _websocket_manager is None:
        _websocket_manager = WebSocketManager()
    return _websocket_manager
