# -*- coding: utf-8 -*-
"""
实时会话管理模块

负责创建、存储、检索、更新和清理实时分析会话。
使用线程锁保证并发安全。
"""

import threading
import time
import uuid
from datetime import datetime, timedelta
import traceback # 用于打印清理时的错误

class SessionNotFoundError(Exception):
    """当尝试访问不存在的会话时抛出"""
    pass

class SessionManager:
    """管理实时分析会话"""
    def __init__(self, config):
        """
        初始化会话管理器。

        Args:
            config (dict): 包含配置项的字典，特别是 'realtime_session_timeout_minutes'。
        """
        self.config = config
        self.active_sessions = {}  # 存储活动会话数据: session_id -> session_data
        self.session_lock = threading.Lock() # 线程锁，用于安全地访问 active_sessions
        self._start_session_cleanup_thread() # 启动后台线程清理过期会话
        print("会话管理器初始化完成，已启动后台清理线程。")

    def _start_session_cleanup_thread(self):
        """启动一个后台守护线程，定期清理超时的会话"""
        def cleanup_loop():
            """清理线程的主循环"""
            cleanup_interval_minutes = self.config.get("session_cleanup_interval_minutes", 5) # 从配置或默认值获取清理间隔
            print(f"会话清理线程: 将每隔 {cleanup_interval_minutes} 分钟检查一次超时会话。")
            while True:
                time.sleep(60 * cleanup_interval_minutes)
                try:
                    self.cleanup_expired_sessions()
                except Exception as e:
                    # 捕获清理过程中的异常，防止线程崩溃
                    print(f"*** 会话清理线程发生错误: {e} ***")
                    traceback.print_exc()


        # 创建并启动清理线程
        cleanup_thread = threading.Thread(target=cleanup_loop, daemon=True, name="SessionCleanupThread")
        cleanup_thread.start()
        print("后台会话清理线程已启动。")

    def cleanup_expired_sessions(self):
        """清理超时的会话"""
        with self.session_lock:
            now = datetime.now()
            # 从配置读取超时时间
            timeout_minutes = self.config.get("realtime_session_timeout_minutes", 30)
            timeout_threshold = timedelta(minutes=timeout_minutes)
            expired_sessions = []

            # 遍历活动会话的副本键列表
            for session_id in list(self.active_sessions.keys()):
                # 再次检查会话是否仍然存在，防止在迭代期间被其他线程移除
                if session_id in self.active_sessions:
                    data = self.active_sessions[session_id]
                    # 使用最后API调用时间，如果不存在则用开始时间
                    last_active = data.get('last_api_call_time', data.get('start_time'))
                    if last_active and (now - last_active > timeout_threshold):
                        expired_sessions.append(session_id)

            # 清理已超时的会话
            if expired_sessions:
                print(f"会话清理: 发现 {len(expired_sessions)} 个超时会话 (阈值: {timeout_minutes} 分钟)...")
                removed_count = 0
                for session_id in expired_sessions:
                    if session_id in self.active_sessions: # 再次检查确保存在
                        print(f"  - 会话 {session_id} 因不活跃超时，正在清理。")
                        # 可以在这里添加清理前的额外逻辑，如保存状态到文件或数据库
                        try:
                             del self.active_sessions[session_id]
                             removed_count += 1
                             # print(f"会话 {session_id} 已移除。") # 减少日志噪音
                        except KeyError:
                             print(f"  - 警告: 尝试清理会话 {session_id} 时发现已被移除。")
                print(f"会话清理: 完成，共移除 {removed_count} 个超时会话。当前活动会话数: {len(self.active_sessions)}")

    def create_session(self):
        """启动一个新的实时会话，并返回会话 ID"""
        session_id = uuid.uuid4().hex # 生成唯一的会话 ID
        now = datetime.now()
        # 初始化会话数据结构
        session_data = {
            'session_id': session_id,
            'start_time': now,
            'last_api_call_time': now, # 初始化时最后活动时间就是开始时间
            'tracked_info': {
                'fatigue_counters': {}, # 实时计数器: {track_id: {'eye_closed_frames': 0, 'yawn_frames': 0}}
                'fatigue_stats': {},    # 累计时长统计: {track_id: {level: duration}}
                'features': {},         #人脸特征向量: {track_id: numpy_array}
                'identities': {}        #初始为空字典: {track_id: "recognized_name"}
            },
            'frame_count': 0,
            'last_frame_time': None # 第一帧时为 None，用于计算时间差
        }
        # 使用锁安全地添加新会话
        with self.session_lock:
            self.active_sessions[session_id] = session_data
        print(f"新的实时会话已创建: {session_id}")
        return session_id

    def get_session(self, session_id):
        """
        获取指定 session_id 的会话数据。获取时更新最后活动时间戳。

        Args:
            session_id (str): 要获取的会话 ID。

        Returns:
            dict: 会话数据字典。

        Raises:
            SessionNotFoundError: 如果会话 ID 无效或已过期。
        """
        with self.session_lock:
            if session_id in self.active_sessions:
                session_data = self.active_sessions[session_id]
                # 更新最后 API 调用时间戳
                session_data['last_api_call_time'] = datetime.now()
                return session_data
            else:
                raise SessionNotFoundError(f"会话 ID 无效或已过期/被清理: {session_id}")

    def update_session_data(self, session_id, frame_count_increment=1):
        """
        更新会话的元数据，如帧计数和最后活动时间。
        目前主要由 get_session 更新活动时间，pipeline 直接修改帧计数。

        Args:
            session_id (str): 会话 ID。
            frame_count_increment (int): 帧计数增加量。

        Raises:
            SessionNotFoundError: 如果会话 ID 无效。
        """
        now = datetime.now()
        with self.session_lock:
            if session_id in self.active_sessions:
                session_data = self.active_sessions[session_id]
                session_data['last_api_call_time'] = now # 确保每次交互都更新
            else:
                raise SessionNotFoundError(f"尝试更新无效的会话 ID: {session_id}")

    def get_session_data_for_reporting(self, session_id):
        """
        获取会话数据用于生成报告，获取后不立即删除会话。

        Args:
            session_id (str): 会话 ID。

        Returns:
            dict or None: 如果会话存在则返回会话数据字典，否则返回 None。
        """
        with self.session_lock:
            # 返回数据的副本可能更安全，防止报告生成期间数据被修改
            # 但如果报告生成很快或者接受轻微不一致，直接返回引用性能更好
            session_data = self.active_sessions.get(session_id)
            # return session_data.copy() if session_data else None # 返回副本
            return session_data # 返回引用

    def remove_session(self, session_id):
        """
        停止并移除指定的实时会话。

        Args:
            session_id (str): 要停止的会话 ID。

        Returns:
            bool: 如果成功移除返回 True，如果会话不存在返回 False。
        """
        with self.session_lock:
            if session_id in self.active_sessions:
                try:
                    del self.active_sessions[session_id]
                    print(f"实时会话已手动移除: {session_id}")
                    return True
                except KeyError:
                     print(f"警告: 移除会话 {session_id} 时发生 KeyError (可能已被并发移除)。")
                     return False
            else:
                print(f"尝试手动移除不存在或已过期的会话 ID: {session_id}")
                return False

    def get_active_session_count(self):
        """返回当前活动会话的数量"""
        with self.session_lock:
            return len(self.active_sessions)