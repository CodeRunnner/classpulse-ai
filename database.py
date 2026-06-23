# -*- coding: utf-8 -*-
"""
数据库交互模块

处理与 SQLite 数据库（用于存储学生信息）的所有交互。
包括初始化数据库、添加、查询、更新和删除学生记录。
"""

import sqlite3
import os
import base64
import uuid
import traceback
import mimetypes
from flask import url_for, request # 需要 request 来构建完整 URL
from werkzeug.utils import secure_filename

# --- 数据库辅助函数 ---

def get_db_connection(db_path):
    """建立并返回数据库连接对象，启用行工厂以便按列名访问"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row # 允许通过列名访问数据
    return conn

def init_db(config):
    """初始化数据库，创建 students 表（如果不存在）"""
    db_path = config["db_path"]
    avatar_dir = config["student_avatar_dir"]
    try:
        # 确保头像目录存在
        os.makedirs(avatar_dir, exist_ok=True)
        print(f"确认学生头像目录存在: {os.path.abspath(avatar_dir)}")

        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            avatar_path TEXT,         -- 存储头像文件的相对路径
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        conn.commit()
        print(f"数据库 '{db_path}' 初始化成功，'students' 表已确认存在。")
    except sqlite3.Error as e:
        print(f"*** 数据库初始化错误: {e} ***")
        traceback.print_exc()
    except OSError as e:
        print(f"*** 创建头像目录时发生错误: {e} ***")
        traceback.print_exc()
    finally:
        if conn:
            conn.close()

def _save_avatar_image(config, student_id, image_base64):
    """
    解码 Base64 图片数据，保存为文件，并返回相对路径。

    Args:
        config (dict): 应用程序配置。
        student_id (str): 学生 ID，用于生成文件名。
        image_base64 (str): Base64 编码的图像数据 (可能带有 data URI 前缀)。

    Returns:
        str or None: 保存成功则返回相对文件路径 (相对于 output_base_dir)，否则返回 None。
    """
    try:
        # 1. 分离 Base64 数据和可能的头部
        header, encoded = image_base64.split(',', 1) if ',' in image_base64 else (None, image_base64)

        # 2. 解码 Base64
        img_data = base64.b64decode(encoded)

        # 3. 确定文件扩展名
        ext = '.png' # 默认扩展名
        if header and header.startswith('data:image/'):
            mime_type = header.split(';')[0].split(':')[1] # 例如 'image/jpeg'
            guessed_ext = mimetypes.guess_extension(mime_type)
            if guessed_ext:
                ext = guessed_ext

        # 4. 构建保存路径
        avatar_dir_basename = os.path.basename(config["student_avatar_dir"].rstrip('/\\')) # 如 'student_avatars'
        filename = f"{secure_filename(student_id)}{ext}" # 使用 secure_filename 清理学号作为文件名
        # 完整物理路径
        save_path = os.path.join(config["student_avatar_dir"], filename)
        # 相对于 api_outputs 的路径 (用于 URL 生成)
        relative_path = os.path.join(avatar_dir_basename, filename).replace(os.sep, '/')

        # 5. 确保目录存在 
        os.makedirs(config["student_avatar_dir"], exist_ok=True)

        # 6. 保存文件
        with open(save_path, 'wb') as f:
            f.write(img_data)
        print(f"学生 {student_id} 的头像已保存至: {save_path}")
        return relative_path

    except (base64.binascii.Error, ValueError) as decode_err:
        print(f"*** Base64 解码错误 (学生ID: {student_id}): {decode_err} ***")
    except IOError as io_err:
        print(f"*** 保存头像文件时发生 IO 错误 (学生ID: {student_id}): {io_err} ***")
        traceback.print_exc()
    except Exception as e:
        print(f"*** 保存头像时发生未知错误 (学生ID: {student_id}): {e} ***")
        traceback.print_exc()
    return None # 保存失败

def _delete_avatar_image(config, relative_avatar_path):
    """删除指定的头像文件"""
    if not relative_avatar_path:
        return True # 没有路径，无需删除
    try:
        # 构建完整物理路径
        full_path = os.path.join(config["output_base_dir"], relative_avatar_path.lstrip('/\\'))
        if os.path.exists(full_path):
            os.remove(full_path)
            print(f"已删除旧头像文件: {full_path}")
            return True
        else:
            print(f"警告: 尝试删除不存在的头像文件: {full_path}")
            return True # 文件本就不在，也算成功
    except OSError as e:
        print(f"*** 删除头像文件时出错 ({relative_avatar_path}): {e} ***")
        traceback.print_exc()
        return False # 删除失败

# --- CRUD 操作 ---

def add_student(config, student_id, name, image_base64):
    """
    添加新学生记录到数据库，并保存头像。

    Args:
        config (dict): 应用配置。
        student_id (str): 学号 (主键)。
        name (str): 姓名。
        image_base64 (str): Base64 编码的头像数据。

    Returns:
        tuple: (bool, str or dict) - (操作是否成功, 成功时返回学生数据字典或失败时返回错误信息)
    """
    db_path = config["db_path"]
    conn = None
    relative_avatar_path = None
    try:
        # 1. 保存头像图片
        relative_avatar_path = _save_avatar_image(config, student_id, image_base64)
        if not relative_avatar_path:
            return False, "保存头像图片失败。"

        # 2. 插入数据库记录
        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO students (student_id, name, avatar_path) VALUES (?, ?, ?)",
            (student_id, name, relative_avatar_path)
        )
        conn.commit()
        print(f"学生信息已成功插入数据库: ID={student_id}, Name={name}")

        # 3. 构建返回给前端的数据（包含完整的头像 URL）
        avatar_url = None
        if relative_avatar_path:
             # 需要在 Flask 请求上下文中调用 url_for
             # 这里暂时只返回相对路径，由 API 路由处理 URL 构建
             pass # URL construction handled in API route

        # 获取刚插入的数据
        new_student_data = {
            "studentId": student_id,
            "name": name,
            "avatarPath": relative_avatar_path # 暂时返回相对路径
            # "faceImageUrl" 由 API 路由构建
        }
        return True, new_student_data

    except sqlite3.IntegrityError:
        # 学号已存在 (因为 student_id 是 PRIMARY KEY)
        print(f"添加学生失败: 学号 '{student_id}' 已存在。")
        # 如果头像已保存，需要删除
        if relative_avatar_path:
             _delete_avatar_image(config, relative_avatar_path)
        return False, f"学号 '{student_id}' 已存在。"
    except sqlite3.Error as db_err:
        print(f"*** 添加学生时数据库错误 (ID: {student_id}): {db_err} ***")
        traceback.print_exc()
        # 如果头像已保存，需要删除
        if relative_avatar_path:
             _delete_avatar_image(config, relative_avatar_path)
        return False, f"数据库操作失败: {db_err}"
    except Exception as e:
        print(f"*** 添加学生时发生未知错误 (ID: {student_id}): {e} ***")
        traceback.print_exc()
        # 如果头像已保存，需要删除
        if relative_avatar_path:
             _delete_avatar_image(config, relative_avatar_path)
        return False, f"服务器内部错误: {e}"
    finally:
        if conn:
            conn.close()

def get_all_students(config):
    """获取所有学生的信息"""
    db_path = config["db_path"]
    conn = None
    students = []
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT student_id, name, avatar_path FROM students ORDER BY created_at DESC")
        rows = cursor.fetchall()
        host_url = request.host_url.rstrip('/') # 获取当前请求的基础 URL
        for row in rows:
            avatar_url = None
            if row['avatar_path']:
                # 构建完整的头像 URL
                avatar_url = f"{host_url}{url_for('send_output_file', subpath=row['avatar_path'])}"

            students.append({
                "id": row['student_id'], # 前端需要一个唯一的 'id' 字段
                "studentId": row['student_id'],
                "name": row['name'],
                "faceImageUrl": avatar_url # 使用完整的 URL
            })
        return students
    except sqlite3.Error as e:
        print(f"*** 获取所有学生列表时数据库错误: {e} ***")
        traceback.print_exc()
        return [] # 返回空列表表示出错
    except Exception as e:
        print(f"*** 获取所有学生列表时未知错误: {e} ***")
        traceback.print_exc()
        return []
    finally:
        if conn:
            conn.close()

def get_student_by_id(config, student_id):
    """根据学号获取单个学生信息"""
    db_path = config["db_path"]
    conn = None
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT student_id, name, avatar_path FROM students WHERE student_id = ?", (student_id,))
        row = cursor.fetchone()
        if row:
            avatar_url = None
            if row['avatar_path']:
                 host_url = request.host_url.rstrip('/')
                 avatar_url = f"{host_url}{url_for('send_output_file', subpath=row['avatar_path'])}"

            return {
                "id": row['student_id'],
                "studentId": row['student_id'],
                "name": row['name'],
                "faceImageUrl": avatar_url
            }
        else:
            return None
    except sqlite3.Error as e:
        print(f"*** 获取学生信息时数据库错误 (ID: {student_id}): {e} ***")
        traceback.print_exc()
        return None
    finally:
        if conn:
            conn.close()


def update_student(config, student_id, name, image_base64=None):
    """
    更新学生信息。如果提供了 image_base64，则更新头像。

    Args:
        config (dict): 应用配置。
        student_id (str): 要更新的学生的学号。
        name (str): 新的姓名。
        image_base64 (str, optional): 新的 Base64 头像数据。如果为 None，则不更改头像。

    Returns:
        tuple: (bool, str or dict) - (操作是否成功, 成功时返回更新后的学生数据或失败时返回错误信息)
    """
    db_path = config["db_path"]
    conn = None
    new_relative_avatar_path = None
    old_relative_avatar_path = None
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()

        # 1. 获取旧头像路径，以便稍后删除
        cursor.execute("SELECT avatar_path FROM students WHERE student_id = ?", (student_id,))
        row = cursor.fetchone()
        if not row:
            return False, f"学号 '{student_id}' 不存在，无法更新。"
        old_relative_avatar_path = row['avatar_path']

        # 2. 如果提供了新头像，保存新头像并获取路径
        if image_base64:
            new_relative_avatar_path = _save_avatar_image(config, student_id, image_base64)
            if not new_relative_avatar_path:
                return False, "保存新头像图片失败。"
            # 使用新路径更新数据库
            cursor.execute(
                "UPDATE students SET name = ?, avatar_path = ? WHERE student_id = ?",
                (name, new_relative_avatar_path, student_id)
            )
        else:
            # 仅更新姓名，保持旧头像路径不变
            cursor.execute(
                "UPDATE students SET name = ? WHERE student_id = ?",
                (name, student_id)
            )
            new_relative_avatar_path = old_relative_avatar_path # 更新后路径仍是旧路径

        conn.commit()
        print(f"学生信息已成功更新: ID={student_id}, New Name={name}")

        # 3. 如果成功更新了头像，删除旧头像文件
        if image_base64 and old_relative_avatar_path and old_relative_avatar_path != new_relative_avatar_path:
            _delete_avatar_image(config, old_relative_avatar_path)

        # 4. 构建返回给前端的数据
        updated_student_data = get_student_by_id(config, student_id) # 重新获取以确保数据一致性
        if updated_student_data:
             return True, updated_student_data
        else:
             # 理论上不应发生，因为上面检查过存在性
             return False, "更新后无法重新获取学生数据。"

    except sqlite3.Error as db_err:
        print(f"*** 更新学生时数据库错误 (ID: {student_id}): {db_err} ***")
        traceback.print_exc()
        # 如果保存了新头像但数据库更新失败，删除新头像
        if new_relative_avatar_path and new_relative_avatar_path != old_relative_avatar_path:
            _delete_avatar_image(config, new_relative_avatar_path)
        return False, f"数据库操作失败: {db_err}"
    except Exception as e:
        print(f"*** 更新学生时发生未知错误 (ID: {student_id}): {e} ***")
        traceback.print_exc()
        if new_relative_avatar_path and new_relative_avatar_path != old_relative_avatar_path:
            _delete_avatar_image(config, new_relative_avatar_path)
        return False, f"服务器内部错误: {e}"
    finally:
        if conn:
            conn.close()


def delete_student(config, student_id):
    """
    删除学生记录及其头像文件。

    Args:
        config (dict): 应用配置。
        student_id (str): 要删除的学生的学号。

    Returns:
        tuple: (bool, str) - (操作是否成功, 消息)
    """
    db_path = config["db_path"]
    conn = None
    relative_avatar_path = None
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()

        # 1. 获取头像路径以便删除文件
        cursor.execute("SELECT avatar_path FROM students WHERE student_id = ?", (student_id,))
        row = cursor.fetchone()
        if not row:
            return False, f"学号 '{student_id}' 不存在，无法删除。"
        relative_avatar_path = row['avatar_path']

        # 2. 从数据库删除记录
        cursor.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
        conn.commit()

        if cursor.rowcount == 0:
             # 理论上不应发生，因为上面已找到记录
             return False, f"未能从数据库删除学号 '{student_id}' 的记录。"

        print(f"已从数据库删除学生记录: ID={student_id}")

        # 3. 删除头像文件
        if relative_avatar_path:
            delete_success = _delete_avatar_image(config, relative_avatar_path)
            if not delete_success:
                # 数据库记录已删，但文件删除失败，仅记录警告
                print(f"警告: 数据库记录已删除，但删除头像文件 {relative_avatar_path} 失败。")
                return True, f"学生 {student_id} 的记录已删除，但头像文件删除失败。"

        return True, f"学生 {student_id} 的信息和头像已成功删除。"

    except sqlite3.Error as db_err:
        print(f"*** 删除学生时数据库错误 (ID: {student_id}): {db_err} ***")
        traceback.print_exc()
        return False, f"数据库操作失败: {db_err}"
    except Exception as e:
        print(f"*** 删除学生时发生未知错误 (ID: {student_id}): {e} ***")
        traceback.print_exc()
        return False, f"服务器内部错误: {e}"
    finally:
        if conn:
            conn.close()


def get_all_students_internal(config):
    """获取所有学生的基础信息 (不含完整 URL)，用于内部处理如特征加载"""
    db_path = config["db_path"]
    conn = None
    students = []
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        # 选择需要的核心字段
        cursor.execute("SELECT student_id, name, avatar_path FROM students ORDER BY created_at DESC")
        rows = cursor.fetchall()
        for row in rows:
            students.append({
                "id": row['student_id'],
                "studentId": row['student_id'],
                "name": row['name'],
                "avatarPath": row['avatar_path'] # 返回相对路径
            })
        return students
    except sqlite3.Error as e:
        print(f"*** 获取内部学生列表时数据库错误: {e} ***"); traceback.print_exc()
        return []
    except Exception as e:
        print(f"*** 获取内部学生列表时未知错误: {e} ***"); traceback.print_exc()
        return []
    finally:
        if conn: conn.close()