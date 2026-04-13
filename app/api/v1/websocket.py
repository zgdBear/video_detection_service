"""
WebSocket 路由
提供实时结果推送
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException

from app.core.logging import get_logger
from app.services.stream_manager import get_stream_manager, get_websocket_manager

logger = get_logger(__name__)

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/{stream_id}")
async def websocket_endpoint(websocket: WebSocket, stream_id: str):
    """
    WebSocket 端点
    
    连接后订阅指定流的检测结果
    """
    stream_manager = get_stream_manager()
    ws_manager = get_websocket_manager()
    
    stream = stream_manager.get_stream(stream_id)
    if not stream:
        await websocket.close(code=4004, reason="Stream not found")
        return
    
    await websocket.accept()
    await ws_manager.connect(stream_id, websocket)
    
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info(f"WebSocket断开: stream_id={stream_id}")
    except Exception as e:
        logger.error(f"WebSocket异常: {e}")
    finally:
        await ws_manager.disconnect(stream_id, websocket)
