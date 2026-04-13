"""
Pydantic 数据模型定义
包含所有 API 的请求和响应模型
"""
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any

from pydantic import BaseModel, Field, field_validator


class AlertLevelEnum(str, Enum):
    """警报级别枚举"""
    NONE = "none"
    LOW = "low"
    HIGH = "high"
    CRITICAL = "critical"


class StreamStatusEnum(str, Enum):
    """流状态枚举"""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    ERROR = "error"


class StreamOnlineEnum(str, Enum):
    """流上下线状态枚举"""
    OFFLINE = "offline"
    ONLINE = "online"


class DetectionBox(BaseModel):
    """检测边界框模型"""
    x1: int = Field(..., ge=0, description="左上角x坐标")
    y1: int = Field(..., ge=0, description="左上角y坐标")
    x2: int = Field(..., ge=0, description="右下角x坐标")
    y2: int = Field(..., ge=0, description="右下角y坐标")
    
    @field_validator('x2', 'y2')
    @classmethod
    def validate_coordinates(cls, v: int, info) -> int:
        """验证坐标合理性（右下角必须大于左上角）"""
        if 'x1' in info.data and info.field_name == 'x2' and v <= info.data['x1']:
            raise ValueError('x2 must be greater than x1')
        if 'y1' in info.data and info.field_name == 'y2' and v <= info.data['y1']:
            raise ValueError('y2 must be greater than y1')
        return v


class DetectionResult(BaseModel):
    """单个检测结果"""
    bbox: DetectionBox = Field(..., description="边界框坐标")
    confidence: float = Field(..., ge=0.0, le=1.0, description="置信度")
    category: str = Field(default="anomaly", description="检测类别")
    area: float = Field(default=0.0, description="边界框面积")
    growth_rate: float = Field(default=1.0, description="码率变化率")


class DINOAnalysisResult(BaseModel):
    """DINO 深度分析结果"""
    description: str = Field(..., description="自然语言描述")
    risk_level: str = Field(..., description="风险等级")
    is_risk: bool = Field(..., description="是否为风险")
    raw_response: str = Field(default="", description="原始响应")


class DetectionResponse(BaseModel):
    """检测响应"""
    stream_id: str = Field(..., description="流ID")
    frame_id: int = Field(..., description="帧ID")
    alert_level: AlertLevelEnum = Field(default=AlertLevelEnum.NONE, description="警报级别")
    detections: List[DetectionResult] = Field(default=[], description="检测结果列表")
    analysis: Optional[DINOAnalysisResult] = Field(default=None, description="DINO分析结果")
    processing_time_ms: float = Field(default=0.0, description="处理时间（毫秒）")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="时间戳")


class HealthCheckResponse(BaseModel):
    """健康检查响应"""
    status: str = Field(default="healthy", description="服务状态")
    version: str = Field(..., description="应用版本")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="时间戳")
    components: Dict[str, str] = Field(
        default={},
        description="组件状态（models等）"
    )


class ErrorResponse(BaseModel):
    """统一错误响应"""
    error_code: str = Field(..., description="错误代码")
    message: str = Field(..., description="错误消息")
    details: Optional[Any] = Field(default=None, description="详细错误信息")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="时间戳")
    request_id: Optional[str] = Field(default=None, description="请求追踪ID")


class StreamCreateRequest(BaseModel):
    """创建流请求"""
    rtsp_url: str = Field(..., description="RTSP流地址")
    fps: Optional[int] = Field(default=30, description="处理帧率")


class StreamStatusResponse(BaseModel):
    """流状态响应"""
    stream_id: str = Field(..., description="流ID")
    rtsp_url: str = Field(..., description="RTSP流地址")
    status: StreamStatusEnum = Field(..., description="流状态")
    online: StreamOnlineEnum = Field(..., description="上下线状态")
    fps: int = Field(..., description="处理帧率")
    frame_count: int = Field(default=0, description="已处理帧数")
    error_message: Optional[str] = Field(default=None, description="错误信息")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="创建时间")
    started_at: Optional[datetime] = Field(default=None, description="启动时间")


class StreamListResponse(BaseModel):
    """流列表响应"""
    streams: List[StreamStatusResponse] = Field(default=[], description="流列表")
    total: int = Field(..., description="流总数")


class AlertEventResponse(BaseModel):
    """异常事件响应"""
    id: int = Field(..., description="事件ID")
    stream_id: str = Field(..., description="流ID")
    timestamp: datetime = Field(..., description="触发时间")
    alert_level: AlertLevelEnum = Field(..., description="告警级别")
    detections: List[DetectionResult] = Field(default=[], description="检测结果")
    frame_data: Optional[str] = Field(default=None, description="触发帧(Base64)")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="创建时间")


class AlertEventListResponse(BaseModel):
    """异常事件列表响应"""
    events: List[AlertEventResponse] = Field(default=[], description="事件列表")
    total: int = Field(..., description="事件总数")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")


class AlertEventQueryRequest(BaseModel):
    """异常事件查询请求"""
    stream_id: Optional[str] = Field(default=None, description="流ID过滤")
    alert_level: Optional[AlertLevelEnum] = Field(default=None, description="告警级别过滤")
    start_time: Optional[datetime] = Field(default=None, description="开始时间")
    end_time: Optional[datetime] = Field(default=None, description="结束时间")
    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=20, ge=1, le=100, description="每页数量")
