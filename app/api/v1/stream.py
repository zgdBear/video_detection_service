"""
流控制 API
提供流的创建、启动、停止、上下线等操作
"""
from typing import List

from fastapi import APIRouter, HTTPException

from app.core.logging import get_logger
from app.models.schemas import (
    ErrorResponse,
    StreamCreateRequest,
    StreamListResponse,
    StreamStatusResponse,
    AlertEventListResponse,
    AlertEventQueryRequest,
)
from app.services.stream_manager import get_stream_manager
from app.services.event_persistence import get_alert_event_repository

logger = get_logger(__name__)

router = APIRouter(prefix="/stream", tags=["stream"])


@router.post(
    "",
    response_model=StreamStatusResponse,
    summary="创建并启动一路流",
    description="创建新的流并自动启动拉流"
)
async def create_stream(request: StreamCreateRequest):
    """
    创建并启动一路流
    
    - **stream_id**: 流ID（路径参数）
    - **rtsp_url**: RTSP流地址
    - **fps**: 处理帧率（默认30）
    """
    stream_manager = get_stream_manager()
    
    stream_id = request.rtsp_url.split("/")[-1].replace(":", "_") or f"stream_{id(request)}"
    
    try:
        ctx = stream_manager.create_stream(stream_id, request.rtsp_url, request.fps or 30)
        stream_manager.start(stream_id)
        
        return StreamStatusResponse(**ctx.to_dict())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"创建流失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "",
    response_model=StreamListResponse,
    summary="获取所有流状态",
    description="获取所有已创建流的状态列表"
)
async def get_all_streams():
    """获取所有流状态"""
    stream_manager = get_stream_manager()
    streams = stream_manager.get_all_streams()
    
    return StreamListResponse(
        streams=[StreamStatusResponse(**s.to_dict()) for s in streams],
        total=len(streams)
    )


@router.get(
    "/{stream_id}",
    response_model=StreamStatusResponse,
    summary="获取单路流状态",
    description="获取指定流的状态信息"
)
async def get_stream(stream_id: str):
    """获取单路流状态"""
    stream_manager = get_stream_manager()
    stream = stream_manager.get_stream(stream_id)
    
    if not stream:
        raise HTTPException(status_code=404, detail=f"流 {stream_id} 不存在")
    
    return StreamStatusResponse(**stream.to_dict())


@router.post(
    "/{stream_id}/start",
    response_model=StreamStatusResponse,
    summary="启动指定流",
    description="启动指定流的RTSP拉流"
)
async def start_stream(stream_id: str):
    """启动指定流"""
    stream_manager = get_stream_manager()
    
    try:
        ctx = stream_manager.start(stream_id)
        return StreamStatusResponse(**ctx.to_dict())
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"启动流失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/{stream_id}/stop",
    response_model=StreamStatusResponse,
    summary="停止指定流",
    description="停止指定流的RTSP拉流"
)
async def stop_stream(stream_id: str):
    """停止指定流"""
    stream_manager = get_stream_manager()
    
    stream = stream_manager.get_stream(stream_id)
    if not stream:
        raise HTTPException(status_code=404, detail=f"流 {stream_id} 不存在")
    
    try:
        stream_manager.stop(stream_id)
        stream = stream_manager.get_stream(stream_id)
        return StreamStatusResponse(**stream.to_dict())
    except Exception as e:
        logger.error(f"停止流失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/{stream_id}/enable",
    response_model=StreamStatusResponse,
    summary="上线通道",
    description="开启指定流的结果推送"
)
async def enable_stream(stream_id: str):
    """上线：开启结果推送"""
    stream_manager = get_stream_manager()
    
    try:
        stream_manager.enable(stream_id)
        stream = stream_manager.get_stream(stream_id)
        return StreamStatusResponse(**stream.to_dict())
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"上线失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/{stream_id}/disable",
    response_model=StreamStatusResponse,
    summary="下线通道",
    description="暂停指定流的结果推送"
)
async def disable_stream(stream_id: str):
    """下线：暂停结果推送"""
    stream_manager = get_stream_manager()
    
    try:
        stream_manager.disable(stream_id)
        stream = stream_manager.get_stream(stream_id)
        return StreamStatusResponse(**stream.to_dict())
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"下线失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete(
    "/{stream_id}",
    summary="删除流",
    description="删除指定的流"
)
async def delete_stream(stream_id: str):
    """删除流"""
    stream_manager = get_stream_manager()
    
    stream = stream_manager.get_stream(stream_id)
    if not stream:
        raise HTTPException(status_code=404, detail=f"流 {stream_id} 不存在")
    
    try:
        stream_manager.delete_stream(stream_id)
        return {"message": f"流 {stream_id} 已删除"}
    except Exception as e:
        logger.error(f"删除流失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/{stream_id}/events",
    response_model=AlertEventListResponse,
    summary="获取流的异常事件",
    description="获取指定流的异常事件列表"
)
async def get_stream_events(
    stream_id: str,
    page: int = 1,
    page_size: int = 20
):
    """获取流的异常事件"""
    repo = get_alert_event_repository()
    
    try:
        events, total = await repo.query(
            stream_id=stream_id,
            page=page,
            page_size=page_size
        )
        
        from app.models.schemas import AlertEventResponse, DetectionResult
        
        return AlertEventListResponse(
            events=[
                AlertEventResponse(
                    id=e.id,
                    stream_id=e.stream_id,
                    timestamp=e.timestamp,
                    alert_level=e.alert_level,
                    detections=e.detections or [],
                    frame_data=e.frame_data,
                    created_at=e.created_at
                )
                for e in events
            ],
            total=total,
            page=page,
            page_size=page_size
        )
    except Exception as e:
        logger.error(f"查询异常事件失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
