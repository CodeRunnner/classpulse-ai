# -*- coding: utf-8 -*-
"""
模型加载模块

负责加载所有需要的机器学习模型（人脸检测、疲劳检测、跟踪器、特征提取器）。
"""

import os
import torch
import numpy as np
from ultralytics import YOLO
from deep_sort_realtime.deepsort_tracker import DeepSort
from facenet_pytorch import MTCNN, InceptionResnetV1
import traceback

class ModelLoadingError(Exception):
    """自定义模型加载错误"""
    pass

def load_models(config):
    """
    加载所有配置中指定的模型。

    Args:
        config (dict): 包含模型路径和参数的配置字典。

    Returns:
        dict: 包含加载的模型实例和状态的字典:
              {
                  'models': {
                      'face_detector': <YOLO object>,
                      'fatigue_detector': <YOLO object>,
                      'tracker': <DeepSort object>,
                      'face_aligner': <MTCNN object> or None,
                      'feature_extractor': <InceptionResnetV1 object> or None,
                      'fatigue_class_names': dict,
                      'fatigue_name_to_id': dict
                  },
                  'device': <torch.device object>,
                  'feature_extraction_enabled': bool
              }

    Raises:
        ModelLoadingError: 如果关键模型（人脸或疲劳检测）加载失败。
        FileNotFoundError: 如果模型文件未找到。
    """
    print("开始加载模型...")
    models_dict = {}
    feature_extraction_enabled = False

    # --- 1. 设备设置 ---
    if config["use_cuda"] and torch.cuda.is_available():
        device = torch.device("cuda")
        print(f"检测到 CUDA 支持，将使用 GPU: {torch.cuda.get_device_name(0)}")
    else:
        if config["use_cuda"]: print("警告: 请求 CUDA 但不可用，将使用 CPU。")
        device = torch.device("cpu")
        print("将使用 CPU 进行计算。")

    # --- 2. 模型加载 ---
    try:
        # 2.1 人脸检测 (YOLO)
        face_model_path = config["face_det_model"]
        if not os.path.exists(face_model_path):
            raise FileNotFoundError(f"错误: 人脸检测模型文件未找到: {face_model_path}")
        models_dict['face_detector'] = YOLO(face_model_path).to(device)
        print(f"  - 人脸检测模型 ({os.path.basename(face_model_path)}) 加载成功.")

        # 2.2 人脸跟踪 (DeepSORT)
        models_dict['tracker'] = DeepSort(
            max_age=config.get("deepsort_max_age", 30),
            n_init=config.get("deepsort_n_init", 3),
            nms_max_overlap=config.get("deepsort_nms_max_overlap", 1.0),
            max_cosine_distance=config.get("deepsort_max_cosine_distance", 0.3),
            nn_budget=config.get("deepsort_nn_budget", None),
            override_track_class=None,
            embedder=config.get("deepsort_embedder", "mobilenet"),
            half=device.type == "cuda",
            bgr=True,
            embedder_gpu=device.type == "cuda",
            embedder_model_name=None,
            embedder_wts=None,
            polygon=False,
            today=None
        )
        print("  - 人脸跟踪器 (DeepSORT) 初始化成功.")

        # 2.3 人脸对齐 (MTCNN) 和 特征提取 (FaceNet)
        print("  - 正在加载人脸对齐 (MTCNN) 和特征提取 (FaceNet/InceptionResnetV1)...")
        try:
            models_dict['face_aligner'] = MTCNN(
                keep_all=config.get("mtcnn_keep_all", False),
                min_face_size=config.get("mtcnn_min_face_size", 20),
                thresholds=config.get("mtcnn_thresholds", [0.6, 0.7, 0.7]),
                device=device
            )
            models_dict['feature_extractor'] = InceptionResnetV1(
                pretrained=config.get("facenet_pretrained", "casia-webface"),
                device=device
            ).eval()
            feature_extraction_enabled = True
            print("  - 人脸对齐 (MTCNN) 和特征提取 (FaceNet/InceptionResnetV1) 模型加载成功.")
        except Exception as e:
            print(f"*** 错误: 加载人脸对齐或特征提取模型失败: {e}")
            print("*** 人脸识别相关功能将不可用。请检查网络连接或本地模型文件。")
            traceback.print_exc()
            models_dict['face_aligner'] = None
            models_dict['feature_extractor'] = None
            feature_extraction_enabled = False

        # 2.4 疲劳检测 (YOLO)
        fatigue_model_path = config["fatigue_det_model"]
        if not os.path.exists(fatigue_model_path):
            raise FileNotFoundError(f"错误: 疲劳检测模型文件未找到: {fatigue_model_path}")
        fatigue_detector = YOLO(fatigue_model_path).to(device)
        models_dict['fatigue_detector'] = fatigue_detector

        # 尝试从模型加载类别名称
        fatigue_class_names = {}
        fatigue_name_to_id = {}
        try:
            # 尝试获取 names 属性
            if hasattr(fatigue_detector, 'names'):
                model_names = fatigue_detector.names
            elif hasattr(fatigue_detector, 'model') and hasattr(fatigue_detector.model, 'names'):
                 model_names = fatigue_detector.model.names
            else:
                 # 尝试运行一次虚拟推理来触发 names 初始化
                 print("   - 尝试虚拟推理以获取疲劳模型类别名称...")
                 _ = fatigue_detector(np.zeros((64, 64, 3), dtype=np.uint8), verbose=False)
                 if hasattr(fatigue_detector, 'names'):
                     model_names = fatigue_detector.names
                 else:
                     raise AttributeError("无法从模型中获取类别名称属性 'names'")

            if isinstance(model_names, list): fatigue_class_names = {i: name for i, name in enumerate(model_names)}
            elif isinstance(model_names, dict): fatigue_class_names = model_names
            else: raise ValueError(f"无法识别模型名称格式: {type(model_names)}")

            fatigue_name_to_id = {v: k for k, v in fatigue_class_names.items()}
            print(f"  - 疲劳检测模型 ({os.path.basename(fatigue_model_path)}) 加载成功. 自动检测到类别: {fatigue_class_names}")

            # 检查是否包含预期的类别
            expected_names = {config.get('EYE_CLOSED_CLS_NAME', 'eye_closed'), config.get('YAWN_CLS_NAME', 'yawn')}
            actual_names = set(fatigue_class_names.values())
            if not expected_names.issubset(actual_names):
                print(f"警告: 模型类别名称 {actual_names} 中未完全包含预期的 {expected_names}。请确认模型类别与 config.py 中的配置匹配。")
            if config.get('EYE_CLOSED_CLS_NAME', 'eye_closed') not in fatigue_name_to_id: print(f"警告: 类别名 '{config.get('EYE_CLOSED_CLS_NAME', 'eye_closed')}' 不在模型类别中!")
            if config.get('YAWN_CLS_NAME', 'yawn') not in fatigue_name_to_id: print(f"警告: 类别名 '{config.get('YAWN_CLS_NAME', 'yawn')}' 不在模型类别中!")

        except (AttributeError, ValueError, Exception) as e:
            print(f"警告: 无法从疲劳检测模型自动加载类别名称 ({e})，将使用 config.py 中的默认值。请确保默认值与你的模型一致！")
            fatigue_class_names = config.get("default_fatigue_class_names", {0: 'eye_closed', 1: 'yawn'})
            fatigue_name_to_id = {v: k for k, v in fatigue_class_names.items()}
            print(f"  - 使用默认疲劳类别: {fatigue_class_names}")
            # 再次检查默认值
            if config.get('EYE_CLOSED_CLS_NAME', 'eye_closed') not in fatigue_name_to_id: print(f"*** 严重警告: 默认类别名 '{config.get('EYE_CLOSED_CLS_NAME', 'eye_closed')}' 不存在! ***")
            if config.get('YAWN_CLS_NAME', 'yawn') not in fatigue_name_to_id: print(f"*** 严重警告: 默认类别名 '{config.get('YAWN_CLS_NAME', 'yawn')}' 不存在! ***")

        models_dict['fatigue_class_names'] = fatigue_class_names
        models_dict['fatigue_name_to_id'] = fatigue_name_to_id

    except FileNotFoundError as fnf_err:
        print(f"模型文件加载失败: {fnf_err}")
        raise fnf_err # 重新抛出文件未找到错误
    except Exception as load_err:
        print(f"模型加载过程中发生未预料的错误: {load_err}")
        traceback.print_exc()
        # 对于关键模型加载失败，抛出自定义错误
        if 'face_detector' not in models_dict or 'fatigue_detector' not in models_dict:
            raise ModelLoadingError(f"关键模型加载失败: {load_err}")
        # 如果是其他错误，可以选择记录并继续（例如跟踪器或特征提取器失败）
        # raise ModelLoadingError(f"模型加载失败: {load_err}") # 或者只记录

    print("模型加载完成.")
    return {
        'models': models_dict,
        'device': device,
        'feature_extraction_enabled': feature_extraction_enabled
    }