# -*- coding: utf-8 -*-
"""
人脸检测模块

使用 YOLO 模型检测图像中的人脸。
"""

import cv2

def detect_faces(frame, face_detector_model, min_face_size, conf_thres, iou_thres):
    """
    从帧中检测人脸。

    Args:
        frame (numpy.ndarray): 输入的图像帧 (BGR)。
        face_detector_model: 已加载的 YOLO 人脸检测模型。
        min_face_size (int): 接受的最小人脸尺寸（宽度或高度）。
        conf_thres (float): 人脸检测的置信度阈值。
        iou_thres (float): 人脸检测的 IoU 阈值。

    Returns:
        list: 检测到的脸部信息列表，每个元素格式为:
              ([x, y, w, h], confidence, class_id)
              其中 (x, y) 是左上角坐标，w, h 是宽度和高度。
              如果未检测到，则返回空列表。
    """
    detections_for_tracker = []
    # 使用模型进行推理
    results = face_detector_model(frame, conf=conf_thres, iou=iou_thres, verbose=False)[0] # verbose=False 减少控制台输出
    # 检查是否有检测结果
    if results.boxes:
        # 遍历检测到的边界框
        for box in results.boxes:
            # 获取坐标、置信度和类别
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist()) # 左上角和右下角坐标
            w = x2 - x1 # 宽度
            h = y2 - y1 # 高度
            conf = float(box.conf[0]) # 置信度
            cls = int(box.cls[0]) # 类别 ID (人脸通常是 0)

            # 过滤掉尺寸过小的人脸
            if w >= min_face_size and h >= min_face_size:
                # 将结果转换为 DeepSORT 需要的格式: ([x, y, w, h], conf, cls)
                detections_for_tracker.append(([x1, y1, w, h], conf, cls))

    return detections_for_tracker