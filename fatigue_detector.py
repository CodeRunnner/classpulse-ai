# -*- coding: utf-8 -*-
"""
疲劳状态检测模块

使用 YOLO 模型检测人脸区域内的疲劳相关特征（如闭眼、打哈欠）。
"""

def detect_fatigue_in_crop(face_crop_bgr, fatigue_detector_model,
                           conf_thres, iou_thres,
                           fatigue_class_names, eye_closed_cls_name, yawn_cls_name):
    """
    在裁剪的人脸图像中检测疲劳状态（闭眼、打哈欠）。

    Args:
        face_crop_bgr (numpy.ndarray): 裁剪出的人脸区域图像 (BGR)。
        fatigue_detector_model: 已加载的 YOLO 疲劳检测模型。
        conf_thres (float): 疲劳检测置信度阈值。
        iou_thres (float): 疲劳检测 IoU 阈值。
        fatigue_class_names (dict): 疲劳模型类别 ID 到名称的映射 {0: 'eye_closed', 1: 'yawn', ...}。
        eye_closed_cls_name (str): 配置中定义的“闭眼”类别名称。
        yawn_cls_name (str): 配置中定义的“打哈欠”类别名称。

    Returns:
        tuple: (bool, bool) - 分别表示是否检测到闭眼、是否检测到打哈欠。
    """
    is_eye_closed = False
    is_yawn = False

    if face_crop_bgr.size == 0:
        return is_eye_closed, is_yawn

    try:
        # 使用疲劳检测模型进行推理
        fatigue_results = fatigue_detector_model(face_crop_bgr, conf=conf_thres, iou=iou_thres, verbose=False)[0]

        # 检查是否有检测结果
        if fatigue_results.boxes:
            # 遍历所有检测到的疲劳相关特征
            for f_box in fatigue_results.boxes:
                f_cls_id = int(f_box.cls[0]) # 获取类别 ID
                # 查找类别名称
                f_cls_name = fatigue_class_names.get(f_cls_id)

                # 判断是否为目标类别
                if f_cls_name == eye_closed_cls_name:
                    is_eye_closed = True
                elif f_cls_name == yawn_cls_name:
                    is_yawn = True

                # 优化: 如果两个状态都已经检测到，可以提前结束循环
                if is_eye_closed and is_yawn:
                    break
    except Exception as e:
        print(f"警告: 在人脸裁剪区域进行疲劳检测时发生错误: {e}")

    return is_eye_closed, is_yawn