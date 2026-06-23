# -*- coding: utf-8 -*-
"""
人脸跟踪模块

使用 DeepSORT 算法跟踪检测到的人脸。
"""

import cv2
import traceback # 用于打印更详细的错误信息

def update_tracks(tracker_instance, frame, detections):
    """
    更新人脸跟踪器状态。

    Args:
        tracker_instance: DeepSORT 跟踪器实例。
        frame (numpy.ndarray): 当前帧图像 (BGR)。
        detections (list): 由 face_detector.detect_faces 返回的检测结果列表。
                           格式: [([x, y, w, h], confidence, class_id), ...]

    Returns:
        list: 当前活跃的跟踪轨迹列表。每个元素是 DeepSORT 的 Track 对象。
              如果跟踪失败或无有效跟踪，可能返回空列表。
    """
    try:
        # 调用 DeepSORT 的 update_tracks 方法
        # 它需要原始检测结果列表和当前帧
        tracks = tracker_instance.update_tracks(detections, frame=frame)
        return tracks
    except Exception as track_err:
        # 记录跟踪过程中可能出现的错误
        print(f"错误: DeepSORT 跟踪器更新失败 - {track_err}")
        traceback.print_exc() # 打印详细的堆栈跟踪
        return [] # 发生错误时返回空列表，避免后续处理失败