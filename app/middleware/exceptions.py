"""
全局异常处理中间件
"""
from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import logger


async def global_exception_handler(request: Request, exc: Exception):
    """
    统一异常处理
    
    捕获所有未处理的异常，返回标准 JSON 格式错误响应
    """
    request_id = getattr(request.state, 'request_id', 'unknown')
    
    logger.error(
        f"Unhandled exception [{request_id}]: {str(exc)}",
        extra={'request_id': request_id},
        exc_info=True
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "INTERNAL_SERVER_ERROR",
            "message": "服务器内部错误",
            "details": str(exc) if settings.DEBUG else None,
            "request_id": request_id
        }
    )
