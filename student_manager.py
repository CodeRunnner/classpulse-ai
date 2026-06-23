# -*- coding: utf-8 -*-
"""
学生数据管理模块
"""
import os
import numpy as np
import threading
import uuid
import cv2
import traceback
from datetime import datetime

# ... (cosine_similarity 函数保持不变) ...
def cosine_similarity(vec1, vec2):
    if vec1 is None or vec2 is None: return 0.0
    vec1 = np.asarray(vec1).flatten(); vec2 = np.asarray(vec2).flatten()
    norm_vec1 = np.linalg.norm(vec1); norm_vec2 = np.linalg.norm(vec2)
    if norm_vec1 == 0 or norm_vec2 == 0: return 0.0
    return np.dot(vec1, vec2) / (norm_vec1 * norm_vec2)

class StudentManager:
    """管理学生数据和人脸识别"""

    def __init__(self, config, feature_extractor_func=None):
        self.config = config
        self.students = []
        self.lock = threading.Lock()
        self.recognition_threshold = config.get('face_recognition_threshold', 0.6)
        # 确保使用绝对路径
        self.unknown_faces_dir = config.get('unknown_faces_dir_abs', os.path.join(os.path.abspath(config['output_base_dir']), 'unknown_faces'))
        os.makedirs(self.unknown_faces_dir, exist_ok=True)
        print(f"未知人脸图像将保存到: {self.unknown_faces_dir}")
        print(f"人脸识别相似度阈值: {self.recognition_threshold}")
        self.feature_extractor_func = feature_extractor_func
        if self.feature_extractor_func is None: print("警告: 未提供特征提取函数给 StudentManager。")
        self.load_students()

    def load_students(self):
        with self.lock: print("StudentManager: load_students() - 内存模式。")

    def save_students(self):
        with self.lock: print("StudentManager: save_students() - 内存模式。")

    def find_match(self, query_embedding):
        best_match_student = None; max_similarity = 0.0
        if query_embedding is None: return None, 0.0
        with self.lock:
            for student in self.students:
                if student.get('embedding') is not None and not student.get('name', '').startswith('未知_'):
                    similarity = cosine_similarity(query_embedding, student['embedding'])
                    if similarity > max_similarity:
                        max_similarity = similarity
                        best_match_student = student
        if max_similarity >= self.recognition_threshold:
            return best_match_student, max_similarity
        else:
            return None, max_similarity

    def add_student(self, student_id, name, embedding=None, avatar_path=None, face_image_np=None):
        saved_avatar_path = avatar_path
        with self.lock:
            if any(s['student_id'] == student_id for s in self.students):
                print(f"添加失败：ID '{student_id}' 已存在。")
                return False
            if face_image_np is not None and saved_avatar_path is None:
                 try:
                     timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                     unknown_filename = f"unknown_{student_id}_{timestamp}.jpg"
                     # 使用绝对路径保存
                     saved_avatar_path = os.path.join(self.unknown_faces_dir, unknown_filename)
                     os.makedirs(os.path.dirname(saved_avatar_path), exist_ok=True)
                     success = cv2.imwrite(saved_avatar_path, face_image_np)
                     if success: print(f"已保存未知人员图像: {saved_avatar_path}")
                     else: print(f"警告: 保存未知人员图像失败: {saved_avatar_path}"); saved_avatar_path = None
                 except Exception as e: print(f"错误: 保存未知图像异常: {e}"); traceback.print_exc(); saved_avatar_path = None
            new_student = {'student_id': student_id, 'name': name, 'embedding': embedding, 'avatar_path': saved_avatar_path}
            self.students.append(new_student)
            print(f"学生/未知人员已添加: ID={student_id}, Name={name}, HasEmbedding={embedding is not None}, Avatar={saved_avatar_path}")
            return True
    # ---

    def update_student(self, student_id, name=None, embedding=None, avatar_path=None, new_student_id=None):
        """
        更新现有学生或未知人员的信息。允许更新 student_id (用于提升未知人员)。

        Args:
            student_id (str): 要更新的记录的当前 ID (可能是临时 track_id)。
            name (str, optional): 新的姓名。
            embedding (np.ndarray, optional): 新的特征向量。
            avatar_path (str, optional): 新的头像路径。
            new_student_id (str, optional): 如果提供，则将 student_id 更新为此新 ID。

        Returns:
            bool: 是否成功更新。
        """
        with self.lock:
            student_index = -1
            for i, student in enumerate(self.students):
                if student['student_id'] == student_id:
                    student_index = i
                    break

            if student_index == -1:
                print(f"更新失败：未找到 ID '{student_id}'。")
                return False

            # 检查新的 student_id 是否与除当前记录外的其他记录冲突
            if new_student_id is not None and new_student_id != student_id:
                if any(s['student_id'] == new_student_id for i, s in enumerate(self.students) if i != student_index):
                    print(f"更新失败：新的学生 ID '{new_student_id}' 已被其他记录使用。")
                    return False
                self.students[student_index]['student_id'] = new_student_id
                print(f"记录 ID 已从 '{student_id}' 更新为 '{new_student_id}'")

            # 更新其他字段
            if name is not None:
                self.students[student_index]['name'] = name
            if embedding is not None:
                self.students[student_index]['embedding'] = embedding
            if avatar_path is not None:
                self.students[student_index]['avatar_path'] = avatar_path

            print(f"记录信息已更新: ID={self.students[student_index]['student_id']}")
            # TODO: self.save_students()
            return True

    def delete_student(self, student_id):
        with self.lock:
            initial_len = len(self.students)
            # 找到要删除的学生信息，以便获取头像路径
            student_to_delete = next((s for s in self.students if s['student_id'] == student_id), None)
            avatar_path_to_delete = None
            if student_to_delete and student_to_delete.get('avatar_path'):
                 avatar_path_to_delete = student_to_delete['avatar_path']

            self.students = [s for s in self.students if s['student_id'] != student_id]
            if len(self.students) < initial_len:
                print(f"记录已删除: ID={student_id}")
                # 尝试删除关联的头像文件
                if avatar_path_to_delete and os.path.exists(avatar_path_to_delete):
                     try:
                         os.remove(avatar_path_to_delete)
                         print(f"已删除关联文件: {avatar_path_to_delete}")
                     except OSError as e:
                         print(f"警告: 删除文件失败 {avatar_path_to_delete}: {e}")
                # TODO: self.save_students()
                return True
            else:
                print(f"删除失败：未找到 ID '{student_id}'。")
                return False

    def get_student_info(self, student_id):
        with self.lock:
            for student in self.students:
                if student['student_id'] == student_id: return student.copy()
            return None

    def get_all_students_data(self, include_unknown=False):
        """
        获取所有学生的数据列表（不含特征向量）。

        Args:
            include_unknown (bool): 是否包含名字以 "未知_" 开头的记录。默认为 False。

        Returns:
            list: 学生信息字典列表 (不含 'embedding')。
        """
        with self.lock:
            students_to_return = []
            for student in self.students:
                is_unknown = student.get('name', '').startswith('未知_')
                if include_unknown or not is_unknown:
                     # 创建不包含 embedding 的副本
                    student_info = {k: v for k, v in student.items() if k != 'embedding'}
                    student_info['is_unknown'] = is_unknown # 添加一个标志位方便前端区分
                    students_to_return.append(student_info)
            return students_to_return

    def get_unknown_students_data(self):
        """
        获取所有名字以 "未知_" 开头的记录列表（不含特征向量）。
        """
        with self.lock:
            unknown_students = []
            for student in self.students:
                if student.get('name', '').startswith('未知_'):
                    info = {k: v for k, v in student.items() if k != 'embedding'}
                    info['is_unknown'] = True # 明确标记
                    unknown_students.append(info)
            return unknown_students
    # ---

    def add_student_from_avatar(self, student_id, name, avatar_image_path):
        if self.feature_extractor_func is None: return False, "错误：特征提取功能未初始化。"
        try:
            print(f"从头像提取特征: {avatar_image_path}")
            embedding = self.feature_extractor_func(avatar_image_path)
            if embedding is None: return False, "无法从提供的头像中检测到人脸或提取特征。"
            existing_student = self.get_student_info(student_id)
            if existing_student:
                success = self.update_student(student_id, name=name, embedding=embedding, avatar_path=avatar_image_path)
                return (True, f"学生 {name} ({student_id}) 信息和特征已更新。") if success else (False, "更新学生信息内部错误。")
            else:
                success = self.add_student(student_id, name, embedding=embedding, avatar_path=avatar_image_path)
                return (True, f"新学生 {name} ({student_id}) 已添加并提取特征。") if success else (False, f"添加新学生 {name} ({student_id}) 失败，ID 可能已存在。")
        except Exception as e:
            print(f"从头像添加学生时出错: {e}"); traceback.print_exc()
            return False, f"处理头像时服务器内部错误: {e}"