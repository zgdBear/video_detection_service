"""
日志配置模块
支持 JSON 格式日志输出，方便 ELK 等日志系统收集
"""
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict

from app.core.config import settings
from pythonjsonlogger import jsonlogger


class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """
    自定义 JSON 日志格式化器
    添加 trace_id、timestamp 等字段
    """
    
    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]) -> None:
        """
        添加自定义字段到日志记录
        
        Args:
            log_record: 日志记录字典
            record: Python logging LogRecord 对象
            message_dict: 消息字典
        """
        super().add_fields(log_record, record, message_dict)
        
        # 添加时间戳（ISO 8601 格式）
        if not log_record.get('timestamp'):
            now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
            log_record['timestamp'] = now
        
        # 添加日志级别
        if log_record.get('level'):
            log_record['level'] = log_record['level'].upper()
        else:
            log_record['level'] = record.levelname
        
        # 添加 logger 名称
        log_record['logger'] = record.name
        
        # 添加进程和线程信息（调试时有用）
        if settings.DEBUG:
            log_record['process'] = record.process
            log_record['thread'] = record.thread


def setup_logging() -> logging.Logger:
    """
    配置并返回根日志记录器
    
    Returns:
        配置好的 Logger 实例
    """
    # 创建 logger
    logger = logging.getLogger("video_detection")
    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper()))
    
    # 避免重复添加 handler
    if logger.handlers:
        return logger
    
    # 创建 handler（输出到 stdout）
    handler = logging.StreamHandler(sys.stdout)
    
    # 根据配置选择日志格式
    if settings.LOG_FORMAT.lower() == "json":
        # JSON 格式（生产环境推荐）
        formatter = CustomJsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s'
        )
    else:
        # 文本格式（开发环境友好）
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    
    return logger


# 全局 logger 实例
logger = setup_logging()


def get_logger(name: str = __name__) -> logging.Logger:
    """
    获取命名日志记录器
    
    Args:
        name: logger 名称，通常为模块名
        
    Returns:
        Logger 实例
    """
    return logging.getLogger(f"video_detection.{name}")
