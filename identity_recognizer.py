# -*- coding: utf-8 -*-
"""
身份识别模块
根据提取的人脸特征向量与已知的学生特征进行比对，识别身份。
负责在启动时从数据库加载学生头像并提取特征。
"""

import os
import cv2
import numpy as np
import traceback
from scipy.spatial.distance import cosine # 使用余弦距离比较特征向量
import face_processor

# --- 已知特征数据库 ---

KNOWN_STUDENT_DATA = {} # 存储特征和姓名

# 识别阈值
RECOGNITION_THRESHOLD = 0.42 

def load_known_features(config, db_module, face_aligner_model, feature_extractor_model, device):
    """
    从数据库加载学生信息，读取头像图片，提取特征并缓存。
    在应用启动时调用一次。

    Args:
        config (dict): 应用程序配置。
        db_module: 已导入的 database 模块。
        face_aligner_model: 已加载的 MTCNN 模型实例。
        feature_extractor_model: 已加载的 InceptionResnetV1 模型实例。
        device: 计算设备 (torch.device)。
    """
    global KNOWN_STUDENT_DATA
    print("\n--- 开始加载已知学生特征库 ---")
    KNOWN_STUDENT_DATA = {} # 清空旧数据

    if not face_aligner_model or not feature_extractor_model:
        print("警告: 人脸对齐或特征提取模型未加载，无法构建已知特征库。身份识别将不可用。")
        return

    try:
        students = db_module.get_all_students_internal(config) 
        if not students:
             print("数据库中没有找到学生记录。")
             return

        print(f"从数据库获取到 {len(students)} 条学生记录，开始处理头像...")
        loaded_count = 0
        skipped_count = 0

        # 2. 遍历学生，加载头像并提取特征
        for student in students:
            student_id = student.get('studentId') or student.get('id') # 兼容不同键名
            name = student.get('name')
            relative_avatar_path = student.get('avatarPath') # 需要数据库函数返回这个相对路径

            if not student_id or not name:
                print(f"警告: 跳过记录，缺少 studentId 或 name: {student}")
                skipped_count += 1
                continue

            if not relative_avatar_path:
                # print(f"信息: 学生 {student_id} ({name}) 没有头像路径，跳过特征提取。")
                skipped_count += 1
                continue

            # 构建头像完整物理路径
            # output_base_dir 是 api_outputs
            full_avatar_path = os.path.normpath(os.path.join(config["output_base_dir"], relative_avatar_path))

            if not os.path.exists(full_avatar_path):
                print(f"警告: 学生 {student_id} ({name}) 的头像文件不存在: {full_avatar_path}")
                skipped_count += 1
                continue

            try:
                # 读取头像图片
                avatar_img_bgr = cv2.imread(full_avatar_path)
                if avatar_img_bgr is None:
                    print(f"警告: 无法读取学生 {student_id} ({name}) 的头像文件: {full_avatar_path}")
                    skipped_count += 1
                    continue

                # 提取特征 (使用 face_processor 模块)
                # 将整个头像图片作为输入帧
                # Bbox 可以设为整个图像区域 [0, 0, width, height]
                img_height, img_width = avatar_img_bgr.shape[:2]
                if img_width == 0 or img_height == 0:
                     print(f"警告: 学生 {student_id} ({name}) 的头像文件尺寸无效: {full_avatar_path}")
                     skipped_count +=1; continue

                # 调用特征提取函数
                feature_vector = face_processor.align_and_extract_feature(
                    avatar_img_bgr, # 头像作为帧
                    [0, 0, img_width, img_height], # 边界框是整个图像
                    face_aligner_model,
                    feature_extractor_model,
                    device
                )

                if feature_vector is not None:
                    # 存储特征和姓名
                    KNOWN_STUDENT_DATA[student_id] = {
                        'feature': feature_vector,
                        'name': name
                    }
                    # print(f"  - 成功加载学生 {student_id} ({name}) 的特征。")
                    loaded_count += 1
                else:
                    print(f"警告: 未能从学生 {student_id} ({name}) 的头像提取特征: {full_avatar_path}")
                    skipped_count += 1

            except Exception as e:
                print(f"处理学生 {student_id} ({name}) 头像时发生错误: {e}")
                traceback.print_exc()
                skipped_count += 1

        print(f"--- 已知学生特征库加载完成 ---")
        print(f"  成功加载特征: {loaded_count} 条")
        print(f"  跳过或失败: {skipped_count} 条")
        if loaded_count == 0 and skipped_count > 0:
            print("警告: 未能成功加载任何学生特征。身份识别将不可用。")

    except Exception as load_err:
        print(f"*** 加载已知特征库时发生严重错误: {load_err} ***")
        traceback.print_exc()
        KNOWN_STUDENT_DATA = {} # 出错时清空

def recognize_identity(feature_vector, recognition_threshold=RECOGNITION_THRESHOLD):
    """
    将提取到的特征向量与已知特征库进行比对。

    Args:
        feature_vector (numpy.ndarray): 从当前帧提取的人脸特征向量。
        recognition_threshold (float): 识别阈值 (余弦距离)。

    Returns:
        str: 识别到的学生 ID，如果未识别或库为空则返回 "Unknown"。
    """
    if feature_vector is None or not KNOWN_STUDENT_DATA:
        return "Unknown" # 无法识别

    min_distance = float('inf')
    recognized_id = "Unknown"

    for student_id, data in KNOWN_STUDENT_DATA.items():
        known_feature = data['feature']
        # 计算余弦距离 (1 - 余弦相似度)
        # 确保两个向量都是一维的
        if feature_vector.ndim == 1 and known_feature.ndim == 1:
            try:
                distance = cosine(feature_vector, known_feature)
                if distance < min_distance:
                    min_distance = distance
                    # 只有当距离小于阈值时才认为是同一个人
                    if distance < recognition_threshold:
                        recognized_id = student_id
            except Exception as dist_err:
                print(f"警告: 计算与学生 {student_id} 的特征距离时出错: {dist_err}")
        else:
             print(f"警告: 特征向量维度不匹配或无效 ({feature_vector.ndim} vs {known_feature.ndim})。跳过与 {student_id} 的比较。")

    # print(f"调试: 最近距离 {min_distance:.4f}, 识别结果 ID: {recognized_id}") 
    return recognized_id

def get_recognized_name(student_id):
    """
    根据识别到的学生 ID 从缓存中获取姓名。

    Args:
        student_id (str): 识别到的学生 ID。

    Returns:
        str: 学生姓名，如果 ID 未知或无效则返回 "Unknown"。
    """
    if student_id == "Unknown" or student_id not in KNOWN_STUDENT_DATA:
        return "Unknown"
    return KNOWN_STUDENT_DATA[student_id].get('name', "Name N/A") # 返回缓存的名字