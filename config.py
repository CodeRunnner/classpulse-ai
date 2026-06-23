# -*- coding: utf-8 -*-
"""
配置模块

存储应用程序的所有配置参数，并确保相关目录存在。
"""

import os

# --- 基础路径 ---
# 使用 __file__ 获取当前文件所在目录，然后构建绝对路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_BASE_DIR = os.path.join(BASE_DIR, "api_outputs")
UPLOAD_DIR = os.path.join(BASE_DIR, "api_uploads")
STUDENT_AVATAR_DIR = os.path.join(OUTPUT_BASE_DIR, "student_avatars") # 头像存储在输出目录下
DB_PATH = os.path.join(BASE_DIR, "student_data.db") # 数据库文件放在项目根目录

CONFIG = {
    # --- 模型和资源路径 ---
    "face_det_model": "yolov11n-face.pt",  
    "fatigue_det_model": "datasets/yolo11n_datasets/runs/detect/train/weights/best.pt", 
    "font_path": "C:\\Windows\\Fonts\\simhei.ttf",

    # --- 数据库和存储路径 ---
    "db_path": DB_PATH,                         # SQLite数据库文件路径
    "output_base_dir": OUTPUT_BASE_DIR,         # 处理结果输出基础目录
    "upload_dir": UPLOAD_DIR,                   # 上传文件临时存储目录
    "student_avatar_dir": STUDENT_AVATAR_DIR,   # 学生头像存储目录

    # --- 检测和处理参数 ---
    "conf_thres_face": 0.5,             # 人脸检测置信度阈值
    "iou_thres_face": 0.45,             # 人脸检测IoU阈值
    "conf_thres_fatigue": 0.5,          # 疲劳检测置信度阈值
    "iou_thres_fatigue": 0.45,          # 疲劳检测IoU阈值
    "min_face_size": 40,                # YOLO和DeepSORT跟踪的最小人脸尺寸
    "use_cuda": True,                   # 是否尝试使用CUDA
    "analysis_interval_seconds": 0.5,   # 视频文件处理跳帧逻辑用 (每秒分析2次)
    "video_codec": "avc1",              # 输出视频的编码器
    "realtime_session_timeout_minutes": 30, # 实时会话自动清理超时时间（分钟）

    # DeepSORT 相关参数
    "deepsort_max_age": 30,
    "deepsort_n_init": 3,
    "deepsort_nms_max_overlap": 1.0,
    "deepsort_max_cosine_distance": 0.3,
    "deepsort_nn_budget": None,
    "deepsort_embedder": "mobilenet",

    # MTCNN 相关参数
    "mtcnn_keep_all": False,
    "mtcnn_min_face_size": 20,
    "mtcnn_thresholds": [0.6, 0.7, 0.7],

    # FaceNet 相关参数
    "facenet_pretrained": "casia-webface",

    # 疲劳状态阈值
    "fatigue_eye_closed_thresh": 3, # 连续闭眼帧数阈值
    "fatigue_yawn_thresh": 3,       # 连续打哈欠帧数阈值

    # 疲劳状态定义 (中文)
    "fatigue_states_map": {
        0: {'name': '清醒', 'color': (0, 255, 0)},       # 绿
        1: {'name': '轻度疲劳', 'color': (0, 165, 255)}, # 橙
        2: {'name': '严重疲劳', 'color': (0, 0, 255)}    # 红
    },
    # 默认疲劳类别名称
    "default_fatigue_class_names": {0: 'eye_closed', 1: 'yawn'},
    "EYE_CLOSED_CLS_NAME": 'eye_closed',
    "YAWN_CLS_NAME": 'yawn'
}

# --- 目录检查与创建 ---
# 确保所有需要的目录都存在
required_dirs = [
    CONFIG["output_base_dir"],
    CONFIG["upload_dir"],
    CONFIG["student_avatar_dir"] # 添加头像目录检查
]
for dir_path in required_dirs:
    try:
        os.makedirs(dir_path, exist_ok=True)
        print(f"确认目录存在: {os.path.abspath(dir_path)}")
    except OSError as e:
        print(f"*** 严重错误: 创建目录 '{dir_path}' 失败: {e} ***")
        # 这里可以考虑抛出异常或退出程序，因为目录问题很严重
        # raise e

# --- 字体文件检查 ---
if not os.path.exists(CONFIG["font_path"]):
    print(f"*** 严重警告: 字体文件 '{CONFIG['font_path']}' 未找到! 中文标签可能无法正确显示。***")

# --- 数据库初始化 (在这里调用一次，确保表结构存在) ---
# 导入 database 模块并调用初始化函数
try:
    import database # 导入database.py
    database.init_db(CONFIG) # 传入配置字典进行初始化
except ImportError:
    print("*** 严重错误: 无法导入 'database' 模块。请确保 database.py 文件存在。 ***")
except Exception as db_init_err:
    print(f"*** 严重错误: 初始化数据库时发生错误: {db_init_err} ***")
    traceback.print_exc()