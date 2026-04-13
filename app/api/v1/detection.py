"""
检测 API 路由
提供健康检查等基础接口
"""
from fastapi import APIRouter

from app.core.config import settings
from app.core.logging import get_logger
from app.models.schemas import HealthCheckResponse
from app.services.detection_service import get_detection_service

logger = get_logger(__name__)

router = APIRouter(
    prefix="/detect",
    tags=["detection"],
)


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="健康检查",
    description="检查服务及各组件的健康状态"
)
async def health_check():
    """
    健康检查接口
    
    检查服务本身及依赖组件（数据库、模型等）的状态
    """
    components = {}
    
    components['database'] = 'not_configured'
    if settings.DB_USER:
        try:
            from app.services.event_persistence import get_alert_event_repository
            repo = get_alert_event_repository()
            components['database'] = 'configured'
        except Exception as e:
            logger.warning(f"数据库检查失败: {e}")
            components['database'] = 'error'
    
    try:
        service = get_detection_service()
        components['yolo_model'] = 'loaded' if service.yolo.model is not None else 'mock_mode'
        components['dino_expert'] = 'initialized'
    except Exception as e:
        logger.warning(f"模型检查失败: {e}")
        components['models'] = 'error'
    
    overall_status = 'healthy'
    if 'error' in components.values():
        overall_status = 'degraded'
    
    return HealthCheckResponse(
        status=overall_status,
        version=settings.APP_VERSION,
        components=components
    )
