# Video Detection Service

基于 YOLO + DINO 级联架构的视频异常检测微服务。

## 功能特性

- **RTSP 视频流拉取**：支持多路摄像头 RTSP 流同时接入
- **级联检测**：YOLO 快速扫描 → 规则过滤 → DINO 深度分析
- **WebSocket 实时推送**：检测结果实时推送到前端
- **异常事件持久化**：PostgreSQL 存储异常事件
- **流上下线控制**：支持通道上线/下线开关

## 技术栈

- FastAPI + Uvicorn
- OpenCV (视频流读取)
- PyTorch + YOLOv5 (目标检测)
- SQLAlchemy + asyncpg (PostgreSQL)
- WebSocket (实时推送)

## 项目结构

```
video_detection_service/
├── app/
│   ├── main.py                 # 应用入口
│   ├── lifespan.py             # 生命周期管理
│   ├── api/
│   │   ├── root.py             # 根路由
│   │   └── v1/
│   │       ├── detection.py    # 健康检查
│   │       ├── stream.py       # 流控制 API
│   │       └── websocket.py   # WebSocket
│   ├── core/
│   │   ├── config.py          # 配置管理
│   │   └── logging.py         # 日志
│   ├── middleware/
│   │   ├── logging.py         # 请求日志中间件
│   │   └── exceptions.py      # 全局异常处理
│   ├── models/
│   │   └── schemas.py         # 数据模型
│   └── services/
│       ├── detection_service.py   # 级联检测服务
│       ├── stream_manager.py      # RTSP 流管理
│       └── event_persistence.py  # 异常事件持久化
├── .env                      # 配置文件
├── requirements.txt          # 依赖
└── setup.py                  # 安装脚本
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填写配置
```

### 3. 配置说明

```bash
# 应用配置
APP_NAME=Video Detection Service
DEBUG=false
HOST=0.0.0.0
PORT=8000

# RTSP 配置
RTSP_DEFAULT_FPS=30
RTSP_RECONNECT_DELAY=5

# 数据库配置
DB_HOST=localhost
DB_PORT=5432
DB_NAME=video_detection
DB_USER=your_user
DB_PASSWORD=your_password

# 持久化配置
PERSIST_ALERT_EVENTS=true
PERSIST_FRAME_DATA=false
```

### 4. 启动服务

```bash
# 开发模式
python -m app.main

# 或使用 uvicorn
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## API 接口

### 流控制

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/stream` | 创建并启动流 |
| GET | `/api/v1/stream` | 获取所有流状态 |
| GET | `/api/v1/stream/{stream_id}` | 获取单路状态 |
| POST | `/api/v1/stream/{stream_id}/start` | 启动流 |
| POST | `/api/v1/stream/{stream_id}/stop` | 停止流 |
| POST | `/api/v1/stream/{stream_id}/enable` | 上线（开启推送） |
| POST | `/api/v1/stream/{stream_id}/disable` | 下线（暂停推送） |
| DELETE | `/api/v1/stream/{stream_id}` | 删除流 |

### WebSocket

```bash
ws://host:port/ws/{stream_id}
```

### 健康检查

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/detect/health` | 健康检查 |
| GET | `/` | 根路径 |

## 使用示例

### 创建流

```bash
curl -X POST "http://localhost:8000/api/v1/stream" \
  -H "Content-Type: application/json" \
  -d '{"rtsp_url": "rtsp://admin:admin@192.168.1.100:554/stream1", "fps": 30}'
```

### 上线流

```bash
curl -X POST "http://localhost:8000/api/v1/stream/stream1/enable"
```

### 获取流状态

```bash
curl -X GET "http://localhost:8000/api/v1/stream"
```

## 架构图

```
摄像头(RTSP) ──长连接──> 服务 ──长连接──> 前端(WebSocket)
                  │检测帧│                    │推送结果│
                  └──────┴────────────────────┘
                        │
                 ┌──────▼──────┐
                 │ 异常事件     │
                 │ (PostgreSQL)│
                 └─────────────┘
```

## 许可证

MIT
