"""
FastAPI 应用入口
初始化 FastAPI 实例，注册路由和中间件
"""
import uvicorn

from app.api.root import router as root_router
from app.api.v1.detection import router as detection_router
from app.api.v1.stream import router as stream_router
from app.api.v1.websocket import router as websocket_router
from app.core.config import settings
from app.core.logging import logger
from app.lifespan import lifespan
from app.middleware.exceptions import global_exception_handler
from app.middleware.logging import logging_middleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="基于 YOLO + DINO 级联架构的视频异常检测微服务",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(logging_middleware)

app.include_router(root_router)
app.include_router(detection_router, prefix="/api/v1")
app.include_router(stream_router, prefix="/api/v1")
app.include_router(websocket_router)

app.add_exception_handler(Exception, global_exception_handler)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS,
        log_level=settings.LOG_LEVEL.lower()
    )
