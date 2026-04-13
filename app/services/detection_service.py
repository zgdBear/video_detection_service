"""
视频检测服务层
封装原有的级联检测系统，支持依赖注入
"""
import time
from collections import deque
from pathlib import Path
from typing import List, Dict, Tuple

import numpy as np
from app.core.config import settings
from app.core.logging import get_logger
from app.models.schemas import (
    DetectionResult,
    DINOAnalysisResult,
    DetectionBox,
    AlertLevelEnum
)

logger = get_logger(__name__)


class YOLOSentinel:
    """
    YOLO哨兵 - 第一层快速扫描模块
    
    职责：
    - 使用YOLO模型对视频帧进行快速目标检测
    - 筛选出所有可能的异常目标（高召回率优先）
    """

    def __init__(
        self, 
        model_path: str = None, 
        conf_threshold: float = None
    ):
        """
        初始化YOLO哨兵
        
        Args:
            model_path: YOLO模型文件路径，默认从配置读取
            conf_threshold: 置信度阈值，默认从配置读取
        """
        self.model_path = model_path or settings.YOLO_MODEL_PATH
        self.conf_threshold = conf_threshold or settings.CONFIDENCE_THRESHOLD
        self.model = self._load_model()
        logger.info(f"YOLO哨兵初始化完成，模型路径: {self.model_path}")

    def _load_model(self):
        """
        加载YOLO目标检测模型
        
        Returns:
            加载成功的YOLO模型对象，或None（失败时）
        """
        try:
            import torch
            # 检查模型文件是否存在
            if not Path(self.model_path).exists():
                logger.warning(f"模型文件不存在: {self.model_path}，使用模拟模式")
                return None
            
            # 从Ultralytics官方仓库加载自定义YOLOv5模型
            model = torch.hub.load('ultralytics/yolov5', 'custom', path=self.model_path)
            logger.info(f"✅ YOLO模型加载成功: {self.model_path}")
            return model
        except Exception as e:
            logger.warning(f"⚠️ YOLO模型加载失败，使用模拟模式: {e}")
            return None

    def scan(self, frame: np.ndarray) -> List[Dict]:
        """
        快速扫描单帧图像，检测所有疑似异常目标
        
        Args:
            frame: 输入的视频帧（BGR格式的numpy数组）
            
        Returns:
            检测结果列表，每个元素是字典格式
        """
        # 如果模型未加载成功，使用模拟数据
        if self.model is None:
            return self._mock_scan(frame)

        try:
            # 执行YOLO推理
            results = self.model(frame)
            detections = []

            # 解析YOLO输出结果
            for *xyxy, conf, cls in results.xyxy[0].cpu().numpy():
                # 只保留置信度高于阈值的检测结果
                if conf >= self.conf_threshold:
                    detections.append({
                        'bbox': (int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])),
                        'confidence': float(conf),
                        'category': "anomaly"
                    })

            logger.debug(f"YOLO检测到 {len(detections)} 个目标")
            return detections
        except Exception as e:
            logger.error(f"YOLO推理失败: {e}")
            return []

    def _mock_scan(self, frame: np.ndarray) -> List[Dict]:
        """模拟扫描（用于测试）"""
        h, w = frame.shape[:2]
        return [
            {
                'bbox': (w // 4, h // 4, w // 2, h // 2),
                'confidence': 0.65,
                'category': "anomaly"
            }
        ]


class RuleCommander:
    """
    规则指挥官 - 第二层逻辑判断和智能过滤模块
    
    基于码率变化率、时空连续性、区域权重等多维规则进行智能过滤
    """

    def __init__(
        self,
        low_conf: float = None,
        high_conf: float = None,
        continuity_frames: int = None,
        bitrate_change_threshold: float = None
    ):
        """
        初始化规则指挥官
        
        Args:
            low_conf: 低置信度阈值
            high_conf: 高置信度阈值
            continuity_frames: 连续性检查所需的最小帧数
            bitrate_change_threshold: 码率变化率阈值
        """
        self.low_conf = low_conf or settings.LOW_CONFIDENCE_THRESHOLD
        self.high_conf = high_conf or settings.HIGH_CONFIDENCE_THRESHOLD
        self.continuity_frames = continuity_frames or settings.CONTINUITY_FRAMES
        self.bitrate_change_threshold = bitrate_change_threshold or settings.BITRATE_CHANGE_THRESHOLD

        self.history: Dict[str, deque] = {}
        self.area_history: Dict[str, deque] = {}
        
        logger.info("规则指挥官初始化完成")

    def evaluate(self, detections: List[Dict], frame_id: int) -> Dict[str, List]:
        """
        核心评估函数：基于多维规则对检测结果进行智能分类
        
        Args:
            detections: YOLO检测结果列表
            frame_id: 当前帧ID
            
        Returns:
            字典，包含 'immediate_alerts', 'dino_candidates', 'discarded'
        """
        result = {
            'immediate_alerts': [],
            'dino_candidates': [],
            'discarded': []
        }

        for det in detections:
            # 计算面积和码率变化率
            current_area = self._calculate_area(det['bbox'])
            track_id = self._get_track_id(det)
            growth_rate = self._calculate_bitrate_change_rate(track_id, current_area, frame_id)

            # 基于置信度的初步分级
            if det['confidence'] > self.high_conf:
                result['immediate_alerts'].append({**det, 'area': current_area, 'growth_rate': growth_rate})
            elif det['confidence'] < self.low_conf:
                result['discarded'].append({**det, 'area': current_area, 'growth_rate': growth_rate})
            else:
                # 中置信度：需要多维验证
                if not self._check_spatial_continuity(track_id, det['bbox']):
                    result['discarded'].append({**det, 'area': current_area, 'growth_rate': growth_rate})
                    continue

                bitrate_priority = self._evaluate_bitrate_priority(growth_rate)
                
                if bitrate_priority == 'high':
                    result['dino_candidates'].append({**det, 'area': current_area, 'growth_rate': growth_rate})
                elif bitrate_priority == 'medium':
                    # 简化：中优先级也送DINO分析
                    result['dino_candidates'].append({**det, 'area': current_area, 'growth_rate': growth_rate})
                else:
                    result['discarded'].append({**det, 'area': current_area, 'growth_rate': growth_rate})

        return result

    def _get_track_id(self, detection: Dict) -> str:
        """基于位置生成追踪ID"""
        x_center = (detection['bbox'][0] + detection['bbox'][2]) // 2
        y_center = (detection['bbox'][1] + detection['bbox'][3]) // 2
        return f"{x_center // 50}_{y_center // 50}"

    def _check_spatial_continuity(self, track_id: str, bbox: Tuple) -> bool:
        """检查时空连续性"""
        if track_id not in self.history:
            self.history[track_id] = deque(maxlen=self.continuity_frames)

        self.history[track_id].append(bbox)

        if len(self.history[track_id]) < self.continuity_frames:
            return False

        return True

    def _calculate_area(self, bbox: Tuple[int, int, int, int]) -> float:
        """计算边界框的像素面积"""
        return (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])

    def _calculate_bitrate_change_rate(self, track_id: str, current_area: float, frame_id: int) -> float:
        """计算码率变化率（目标面积变化率）"""
        if track_id not in self.area_history:
            self.area_history[track_id] = deque(maxlen=10)
            self.area_history[track_id].append(current_area)
            return 1.0
        
        if len(self.area_history[track_id]) == 0:
            self.area_history[track_id].append(current_area)
            return 1.0
        
        historical_avg = np.mean(list(self.area_history[track_id]))
        self.area_history[track_id].append(current_area)
        
        if historical_avg == 0:
            return 1.0
        
        change_rate = current_area / historical_avg
        return change_rate

    def _evaluate_bitrate_priority(self, growth_rate: float) -> str:
        """根据码率变化率评估处理优先级"""
        if growth_rate >= self.bitrate_change_threshold or growth_rate <= (1.0 / self.bitrate_change_threshold):
            return 'high'
        elif growth_rate >= 1.05 or growth_rate <= 0.95:
            return 'medium'
        else:
            return 'low'


class DINOExpert:
    """
    DINO专家 - 第三层深度语义分析模块
    
    使用视觉-语言模型进行零样本目标检测和理解
    """

    def __init__(self, model_type: str = None):
        """
        初始化DINO专家
        
        Args:
            model_type: DINO模型类型
        """
        self.model_type = model_type or settings.DINO_MODEL_TYPE
        self.prompt_templates = {
            'risk_assessment': "请识别图中的物体及其潜在安全风险",
            'fire_smoke': "这是火灾、烟雾还是其他物体？",
            'intrusion': "这是什么物体或生物？是否存在入侵风险？"
        }
        logger.info(f"DINO专家初始化完成，模型类型: {self.model_type}")

    def analyze(self, image_patch: np.ndarray, question: str = None) -> Dict:
        """
        对图像块进行深度语义分析
        
        Args:
            image_patch: 裁剪出的图像块
            question: 自定义问题提示词
            
        Returns:
            DINO分析结果字典
        """
        if question is None:
            question = self.prompt_templates['risk_assessment']

        try:
            # TODO: 实现真实的DINO调用
            # 这里暂时返回模拟响应
            response = self._mock_analyze(image_patch, question)
            return self._parse_response(response)
        except Exception as e:
            logger.error(f"DINO分析失败: {e}")
            return {
                'description': "分析失败",
                'risk_level': "unknown",
                'is_risk': False,
                'raw_response': str(e)
            }

    def _mock_analyze(self, image_patch: np.ndarray, question: str) -> str:
        """模拟DINO分析（用于开发和测试）"""
        return "这是一个正在冒烟的电线插座，存在火灾风险"

    def _parse_response(self, response: str) -> Dict:
        """解析DINO模型的自然语言响应"""
        risk_keywords = ['火', '烟', '危险', '风险', '入侵', '异常']
        is_risk = any(keyword in response for keyword in risk_keywords)
        risk_level = "high" if is_risk else "low"

        return {
            'description': response,
            'risk_level': risk_level,
            'is_risk': is_risk,
            'raw_response': response
        }


class CascadeDetectionService:
    """
    级联检测服务 - 整合三层架构的主服务类
    
    提供完整的视频帧检测能力，支持依赖注入
    """

    def __init__(
        self,
        yolo: YOLOSentinel = None,
        commander: RuleCommander = None,
        dino: DINOExpert = None
    ):
        """
        初始化级联检测服务
        
        Args:
            yolo: YOLO哨兵实例（可选，默认创建）
            commander: 规则指挥官实例（可选，默认创建）
            dino: DINO专家实例（可选，默认创建）
        """
        self.yolo = yolo or YOLOSentinel()
        self.commander = commander or RuleCommander()
        self.dino = dino or DINOExpert()
        
        self.frame_id = 0
        logger.info("级联检测服务初始化完成")

    def process_frame(self, frame: np.ndarray) -> Dict:
        """
        处理单帧图像的核心方法
        
        Args:
            frame: 输入的视频帧（BGR格式）
            
        Returns:
            处理结果字典，包含检测结果和分析信息
        """
        start_time = time.time()
        self.frame_id += 1

        result = {
            'frame_id': self.frame_id,
            'alert_level': AlertLevelEnum.NONE,
            'detections': [],
            'analysis': None
        }

        try:
            # 第一层：YOLO快速扫描
            yolo_detections = self.yolo.scan(frame)
            result['detections'] = [
                DetectionResult(
                    bbox=DetectionBox(
                        x1=d['bbox'][0],
                        y1=d['bbox'][1],
                        x2=d['bbox'][2],
                        y2=d['bbox'][3]
                    ),
                    confidence=d['confidence'],
                    category=d['category'],
                    area=d.get('area', 0.0),
                    growth_rate=d.get('growth_rate', 1.0)
                )
                for d in yolo_detections
            ]

            if not yolo_detections:
                return result

            # 第二层：规则指挥官评估
            evaluation = self.commander.evaluate(yolo_detections, self.frame_id)

            if evaluation['immediate_alerts']:
                result['alert_level'] = AlertLevelEnum.CRITICAL
                return result

            # 第三层：DINO深度分析（按需调用）
            if evaluation['dino_candidates']:
                for candidate in evaluation['dino_candidates']:
                    x1, y1, x2, y2 = candidate['bbox']
                    image_patch = frame[y1:y2, x1:x2]

                    analysis = self.dino.analyze(image_patch)
                    
                    if analysis['is_risk']:
                        result['alert_level'] = AlertLevelEnum.HIGH
                        result['analysis'] = DINOAnalysisResult(**analysis)
                        break  # 找到一个风险就停止

            processing_time = (time.time() - start_time) * 1000
            logger.info(
                f"帧 {self.frame_id} 处理完成，耗时: {processing_time:.1f}ms, "
                f"警报级别: {result['alert_level'].value}"
            )
            
            return result

        except Exception as e:
            logger.error(f"帧处理失败: {e}", exc_info=True)
            raise


_detection_service = None


def get_detection_service() -> CascadeDetectionService:
    """
    获取检测服务单例
    
    Returns:
        CascadeDetectionService 实例
    """
    global _detection_service
    if _detection_service is None:
        logger.info("初始化检测服务单例...")
        _detection_service = CascadeDetectionService()
        logger.info("检测服务单例初始化完成")
    return _detection_service
