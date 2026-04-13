"""
核心配置模块
使用 Pydantic Settings 管理应用配置，从环境变量读取
"""
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    应用配置类
    
    所有配置项都从环境变量读取，支持 .env 文件
    使用 Pydantic V2 的 SettingsConfigDict
    """
    
    # 应用基本信息
    APP_NAME: str = Field(default="Video Detection Service", description="应用名称")
    APP_VERSION: str = Field(default="1.0.0", description="应用版本")
    DEBUG: bool = Field(default=False, description="调试模式")
    
    # 服务器配置
    HOST: str = Field(default="0.0.0.0", description="监听地址")
    PORT: int = Field(default=8000, description="监听端口")
    WORKERS: int = Field(default=4, description="工作进程数")
    
    # 模型配置
    YOLO_MODEL_PATH: str = Field(
        default="models/yolo_anomaly.pt",
        description="YOLO模型文件路径"
    )
    DINO_MODEL_TYPE: str = Field(
        default="grounding_dino",
        description="DINO模型类型"
    )
    CONFIDENCE_THRESHOLD: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="YOLO检测置信度阈值"
    )
    HIGH_CONFIDENCE_THRESHOLD: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="高置信度阈值（直接报警）"
    )
    LOW_CONFIDENCE_THRESHOLD: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="低置信度阈值（直接丢弃）"
    )
    CONTINUITY_FRAMES: int = Field(
        default=5,
        ge=1,
        description="时空连续性检查所需帧数"
    )
    BITRATE_CHANGE_THRESHOLD: float = Field(
        default=1.2,
        gt=1.0,
        description="码率变化率阈值"
    )
    STREAM_FRAME_FPS: int = Field(
        default=30,
        description="帧数"
    )
    STREAM_FRAME_SKIP: int = Field(
        default=0,
        description="跳帧数，0表示每帧都处理"
    )

    # RTSP 流配置
    RTSP_DEFAULT_FPS: int = Field(default=30, description="RTSP流默认帧率")
    RTSP_RECONNECT_DELAY: int = Field(default=5, description="RTSP重连延迟(秒)")
    RTSP_READ_TIMEOUT: int = Field(default=10, description="RTSP读取超时(秒)")
    
    # 数据库配置
    DB_HOST: str = Field(default="localhost", description="数据库主机")
    DB_PORT: int = Field(default=5432, description="数据库端口")
    DB_NAME: str = Field(default="video_detection", description="数据库名称")
    DB_USER: str = Field(default="", description="数据库用户名")
    DB_PASSWORD: str = Field(default="", description="数据库密码")
    
    # 持久化配置
    PERSIST_ALERT_EVENTS: bool = Field(default=True, description="是否持久化异常事件")
    PERSIST_FRAME_DATA: bool = Field(default=False, description="是否存储触发帧(Base64)")
    
    # 日志配置
    LOG_LEVEL: str = Field(default="INFO", description="日志级别")
    LOG_FORMAT: str = Field(default="json", description="日志格式（json或text）")
    
    # 安全配置
    API_KEY: Optional[str] = Field(default=None, description="API密钥（可选）")
    CORS_ORIGINS: List[str] = Field(
        default=["http://localhost:3000"],
        description="CORS允许的源"
    )
    
    # 存储配置
    UPLOAD_DIR: str = Field(default="/tmp/uploads", description="上传文件目录")
    MAX_UPLOAD_SIZE_MB: int = Field(default=100, description="最大上传文件大小（MB）")
    
    # Pydantic V2 配置
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )
    
    @property
    def max_upload_size_bytes(self) -> int:
        """获取最大上传文件大小（字节）"""
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    
    @property
    def database_url(self) -> str:
        """获取数据库连接URL"""
        if self.DB_USER and self.DB_PASSWORD:
            return f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        return f"postgresql://{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"


# 全局配置实例（单例）
settings = Settings()
