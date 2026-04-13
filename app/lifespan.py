"""
应用生命周期管理
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    
    Startup: 应用启动时执行
    Shutdown: 应用关闭时执行
    """
    logger.info(f"🚀 启动 {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"配置: DEBUG={settings.DEBUG}, LOG_LEVEL={settings.LOG_LEVEL}")
    
    try:
        from app.services.detection_service import get_detection_service
        logger.info("预加载检测模型...")
        service = get_detection_service()
        logger.info("✅ 模型预加载完成")
    except Exception as e:
        logger.warning(f"⚠️ 模型预加载失败: {e}")
    
    yield
    
    logger.info("🛑 关闭应用...")
