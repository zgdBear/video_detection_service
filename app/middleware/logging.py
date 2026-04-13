"""
请求日志中间件
记录每个请求的日志
"""
import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import logger


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    请求日志中间件
    
    包含：
    - 请求ID（用于追踪）
    - 请求方法和路径
    - 处理时间
    - 响应状态码
    """
    
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        start_time = time.time()
        
        logger.info(
            f"Request [{request_id}]: {request.method} {request.url.path}",
            extra={
                'request_id': request_id,
                'method': request.method,
                'path': request.url.path,
                'client_ip': request.client.host if request.client else None
            }
        )
        
        try:
            response = await call_next(request)
            
            process_time = (time.time() - start_time) * 1000
            
            logger.info(
                f"Response [{request_id}]: {response.status_code} ({process_time:.1f}ms)",
                extra={
                    'request_id': request_id,
                    'status_code': response.status_code,
                    'process_time_ms': round(process_time, 2)
                }
            )
            
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Process-Time-Ms"] = str(round(process_time, 2))
            
            return response
        
        except Exception as e:
            process_time = (time.time() - start_time) * 1000
            logger.error(
                f"Error [{request_id}]: {str(e)} ({process_time:.1f}ms)",
                extra={
                    'request_id': request_id,
                    'error': str(e),
                    'process_time_ms': round(process_time, 2)
                },
                exc_info=True
            )
            raise


logging_middleware = LoggingMiddleware
