# -*- coding: utf-8 -*-
"""
人脸处理模块

负责人脸图像的裁剪、对齐（使用 MTCNN）和特征提取（使用 FaceNet/InceptionResnetV1）。
"""

import cv2
import torch
import traceback

def align_and_extract_feature(frame, bbox, face_aligner, feature_extractor, device):
    """
    对指定区域的人脸进行对齐，并提取特征向量。

    Args:
        frame (numpy.ndarray): 完整的原始帧图像 (BGR)。
        bbox (list): 人脸边界框 [x1, y1, x2, y2]。
        face_aligner: 已加载的 MTCNN 模型实例 (用于对齐)。
        feature_extractor: 已加载的 InceptionResnetV1 模型实例 (用于提取特征)。
        device: 计算设备 (torch.device('cpu') 或 torch.device('cuda'))。

    Returns:
        numpy.ndarray or None: 提取到的人脸特征向量 (NumPy 数组)，如果处理失败则返回 None。
    """
    if not face_aligner or not feature_extractor:
        return None

    x1, y1, x2, y2 = map(int, bbox)
    # 确保坐标有效
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame.shape[1] - 1, x2), min(frame.shape[0] - 1, y2)
    w, h = x2 - x1, y2 - y1

    if w <= 0 or h <= 0:
        return None

    try:
        # 1. 裁剪人脸区域
        face_crop_bgr = frame[y1:y2, x1:x2]
        if face_crop_bgr.size == 0:
            print("调试: 裁剪后的人脸区域为空。")
            return None

        # 2. 转换颜色空间 (MTCNN 通常需要 RGB)
        face_crop_rgb = cv2.cvtColor(face_crop_bgr, cv2.COLOR_BGR2RGB)

        # 3. 人脸对齐 (MTCNN)
        # face_aligner 通常直接处理 PIL Image 或 NumPy array
        # 它返回一个归一化并对齐后的人脸 Tensor
        aligned_face_tensor = face_aligner(face_crop_rgb) # MTCNN 返回值可能需要调整

        if aligned_face_tensor is not None:
            # 确保张量在正确的设备上
            aligned_face_tensor = aligned_face_tensor.to(device)

            # 4. 特征提取 (FaceNet/InceptionResnetV1)
            # feature_extractor 需要一个 batch 维度的输入
            # 使用 torch.no_grad() 提高效率，因为我们只是推理
            with torch.no_grad():
                embedding = feature_extractor(aligned_face_tensor.unsqueeze(0)) # 添加 batch 维度 [1, C, H, W]

            # 5. 将特征向量转换为 NumPy 数组并返回 (去掉 batch 维度)
            return embedding.detach().cpu().numpy()[0]
        else:
            # MTCNN 未能检测或对齐人脸
            print(f"调试: MTCNN 未能对齐边界框 {bbox} 中的人脸。") 
            return None
    except Exception as feat_err:
        print(f"警告: 提取特征时出错 (边界框: {bbox}): {feat_err}")
        # traceback.print_exc() # 取消注释以获得详细堆栈跟踪
        return None