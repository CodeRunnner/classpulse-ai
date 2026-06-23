# -*- coding: utf-8 -*-
"""
API 模块

使用 Flask 构建 Web API 服务。
包含 API 路由定义、请求处理、与核心流水线和会话管理器的交互。
使用工厂模式 create_app() 来创建和配置 Flask 应用实例。
"""

import os
import cv2
import torch
import numpy as np
import uuid
import base64
import time
import traceback
import mimetypes
from datetime import datetime

from flask import Flask, request, jsonify, send_from_directory, abort, Response, url_for
from flask_cors import CORS
from werkzeug.utils import secure_filename

# --- 从解耦后的模块导入 ---
import config as app_config 
import models
import sessions
import pipeline_orchestrator as fatigue_pipeline 
import reporting
import utils
import database 
import identity_recognizer 



# --- Flask 应用工厂 ---
def create_app():
    """
    创建并配置 Flask 应用实例。
    处理核心组件（模型、会话管理器、流水线、数据库、已知特征库）的初始化。
    """
    app = Flask(__name__)
    CORS(app) # 启用 CORS

    # 加载配置
    app.config['CONFIG'] = app_config.CONFIG
    loaded_config = app.config['CONFIG'] # 本地引用方便使用
    print("数据库应该已由 config.py 初始化。")

    # 初始化核心组件
    pipeline_instance = None
    session_manager_instance =  None
    initialization_success = False
    feature_extraction_enabled = False
    models_loaded_info = {}
    known_features_loaded_count = 0 # 用于记录加载的特征数量

    try:
        print("\n--- 初始化核心服务组件 ---")
        # 1. 初始化会话管理器
        session_manager_instance = sessions.SessionManager(loaded_config)
        print("  - 会话管理器初始化完成。")

        # 2. 加载模型
        print("  - 开始加载机器学习模型...")
        loaded_models_data = models.load_models(loaded_config)
        feature_extraction_enabled = loaded_models_data.get('feature_extraction_enabled', False)
        models_loaded_info = { # 准备信息给 '/' 路由
            "face_detector": os.path.basename(loaded_config["face_det_model"]) if loaded_config.get("face_det_model") else "未配置",
            "fatigue_detector": os.path.basename(loaded_config["fatigue_det_model"]) if loaded_config.get("fatigue_det_model") else "未配置",
            "face_aligner": "MTCNN (已加载)" if loaded_models_data['models'].get('face_aligner') else "MTCNN (失败或未启用)",
            "feature_extractor": "InceptionResnetV1 (已加载)" if loaded_models_data['models'].get('feature_extractor') else "InceptionResnetV1 (失败或未启用)",
            "device": str(loaded_models_data['device'])
        }
        print(f"  - 机器学习模型加载完成。特征提取状态: {'启用' if feature_extraction_enabled else '禁用'} ({models_loaded_info['device']})")

        # 3. 加载已知学生特征库 (在模型加载后执行)
        if feature_extraction_enabled:
            print("  - 开始加载已知学生身份特征库...")
            # 调用 identity_recognizer 的加载函数，传入所需依赖
            identity_recognizer.load_known_features(
                config=loaded_config,
                db_module=database, # 传入 database 模块
                face_aligner_model=loaded_models_data['models'].get('face_aligner'),
                feature_extractor_model=loaded_models_data['models'].get('feature_extractor'),
                device=loaded_models_data['device']
            )
            known_features_loaded_count = len(identity_recognizer.KNOWN_STUDENT_DATA)
            print(f"  - 已知学生身份特征库加载完成，共 {known_features_loaded_count} 条有效记录。")
        else:
            print("  - 跳过加载已知学生特征库，因为特征提取功能未启用。")


        # 4. 初始化分析流水线编排器，注入依赖
        print("  - 开始初始化分析流水线编排器...")
        pipeline_instance = fatigue_pipeline.FatigueAnalysisPipeline(
            loaded_config,
            loaded_models_data, # 传递整个字典
            session_manager_instance,
            feature_extraction_enabled # 传递状态
        )
        print("  - 分析流水线编排器初始化完成。")

        print("--- 核心服务组件初始化成功 ---")
        initialization_success = True

    except FileNotFoundError as fnf_error:
        print(f"*** 严重初始化错误 (文件未找到): {fnf_error} ***")
        print("*** API 服务可能无法正常工作。请检查 config.py 中的路径配置。 ***")
    except models.ModelLoadingError as model_err:
        print(f"*** 严重初始化错误 (模型加载失败): {model_err} ***")
        print("*** API 服务可能无法正常工作。 ***")
    except Exception as init_err:
        print(f"*** 启动时发生未预料的严重初始化错误: {init_err} ***")
        traceback.print_exc()
        print("*** API 服务可能无法正常工作。 ***")

    # 将初始化状态和实例附加到app对象
    app.pipeline = pipeline_instance
    app.session_manager = session_manager_instance
    app.pipeline_initialized = initialization_success
    app.feature_extraction_enabled = feature_extraction_enabled
    app.models_loaded_info = models_loaded_info
    app.loaded_config = loaded_config
    app.known_features_count = known_features_loaded_count # 存储加载的特征数

    # --- 注册 API 路由 ---
    register_routes(app) # 保持不变，因为路由逻辑是独立的

    return app


# --- 路由注册函数 ---
def register_routes(app):
    """将所有 API 路由注册到 Flask app 实例"""

    # 健康检查路由 (GET /) - 更新以显示特征库状态
    @app.route('/')
    def index():
        if app.pipeline_initialized:
            status_code = 200
            response_data = {
                "message": f"疲劳检测与学生管理 API 服务正在运行",
                "status": "ok",
                "device": app.models_loaded_info.get('device', '未知'),
                "models_loaded": {k:v for k,v in app.models_loaded_info.items() if k != 'device'},
                "feature_extraction_enabled": app.feature_extraction_enabled,
                "known_identities_loaded": app.known_features_count, # <--- 添加特征库数量
                "active_realtime_sessions": app.session_manager.get_active_session_count() if app.session_manager else '未知'
            }
            if not app.feature_extraction_enabled:
                response_data["status"] = "warning"
                response_data["message"] += " (注意: 人脸特征提取模型加载失败或未启用，身份识别不可用)"
            elif app.known_features_count == 0 and app.feature_extraction_enabled:
                 response_data["status"] = "warning"
                 response_data["message"] += " (注意: 特征提取已启用，但未能加载任何学生身份特征，身份识别可能无效)"
        else:
            status_code = 503 # Service Unavailable
            response_data = {
                "message": "API 服务当前不可用或初始化失败。",
                "status": "error"
            }
        return jsonify(response_data), status_code

    # --- 学生信息管理 API ---

    @app.route('/api/students', methods=['POST'])
    def handle_add_student():
        """处理添加新学生的请求"""
        try:
            data = request.get_json()
            if not data or 'studentId' not in data or 'name' not in data or 'faceImageUrl' not in data:
                return jsonify({"error": "请求体需包含 'studentId', 'name', 和 'faceImageUrl' (Base64)"}), 400
            student_id = data['studentId']
            name = data['name']
            image_base64 = data['faceImageUrl']
            if not student_id or not name or not image_base64:
                 return jsonify({"error": "学号、姓名和头像图片不能为空"}), 400

            success, result = database.add_student(app.loaded_config, student_id, name, image_base64)

            if success:
                print("信息: 学生添加成功，将重新加载已知身份特征库...")
                if app.feature_extraction_enabled:
                     identity_recognizer.load_known_features(
                         config=app.loaded_config,
                         db_module=database,
                         face_aligner_model=app.models_loaded_info.get('face_aligner'), # 从 app 获取模型引用可能不安全，最好从 loaded_models_data 获取
                         feature_extractor_model=app.models_loaded_info.get('feature_extractor'), # 同上
                         device=app.models_loaded_info.get('device') # 同上
                     )
                     app.known_features_count = len(identity_recognizer.KNOWN_STUDENT_DATA) # 更新计数
                     print(f"信息: 特征库已刷新，当前 {app.known_features_count} 条。")
                else:
                    print("信息: 特征提取未启用，跳过特征库刷新。")

                student_data = result
                if student_data.get("avatarPath"):
                     host_url = request.host_url.rstrip('/')
                     student_data["faceImageUrl"] = f"{host_url}{url_for('send_output_file', subpath=student_data['avatarPath'])}"
                else: student_data["faceImageUrl"] = None
                student_data.pop("avatarPath", None)
                return jsonify({ "message": "学生信息添加成功", "student": student_data }), 201
            else:
                status_code = 409 if "已存在" in result else 500
                return jsonify({"error": result}), status_code
        except Exception as e:
            print(f"添加学生时出错: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500

    @app.route('/api/students', methods=['GET'])
    def handle_get_all_students():
        """获取所有学生信息的列表"""
        try:
            students_list = database.get_all_students_internal(app.loaded_config) # 使用内部版本获取基本数据
            host_url = request.host_url.rstrip('/')
            for student in students_list:
                if student.get('avatarPath'):
                     student['faceImageUrl'] = f"{host_url}{url_for('send_output_file', subpath=student['avatarPath'])}"
                else:
                    student['faceImageUrl'] = None
                student.pop('avatarPath', None)
                student['id'] = student.get('studentId') or student.get('id')

            return jsonify(students_list), 200
        except Exception as e:
            print(f"获取学生列表时发生错误: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500


    @app.route('/api/students/<string:student_id>', methods=['GET'])
    def handle_get_student(student_id):
        """获取指定学号的学生信息"""
        try:
            student_data = database.get_student_by_id_internal(app.loaded_config, student_id) # 假设有内部版本
            if student_data:
                 # 构建 URL
                 if student_data.get('avatarPath'):
                      host_url = request.host_url.rstrip('/')
                      student_data['faceImageUrl'] = f"{host_url}{url_for('send_output_file', subpath=student_data['avatarPath'])}"
                 else: student_data['faceImageUrl'] = None
                 student_data.pop('avatarPath', None)
                 student_data['id'] = student_data.get('studentId')
                 return jsonify(student_data), 200
            else:
                return jsonify({"error": f"学号为 '{student_id}' 的学生未找到"}), 404
        except Exception as e:
            print(f"获取学生 {student_id} 时出错: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500


    @app.route('/api/students/<string:student_id>', methods=['PUT'])
    def handle_update_student(student_id):
        """更新指定学号的学生信息"""
        try:
            data = request.get_json()
            if not data or 'name' not in data or 'studentId' not in data:
                 return jsonify({"error": "请求体需包含 'name' 和 'studentId'"}), 400
            student_id_from_body = data['studentId']
            if student_id != student_id_from_body:
                return jsonify({"error": "URL学号与请求体学号不匹配"}), 400
            name = data['name']
            image_base64 = data.get('faceImageUrl')

            success, result = database.update_student(app.loaded_config, student_id, name, image_base64)

            if success:
                 if image_base64: # 只有头像更新时才强制刷新
                     print("信息: 学生信息(含头像)更新成功，将重新加载已知身份特征库...")
                     if app.feature_extraction_enabled:
                          identity_recognizer.load_known_features(
                              config=app.loaded_config, db_module=database,
                              face_aligner_model=app.models_loaded_info.get('face_aligner'), # 同上，注意引用
                              feature_extractor_model=app.models_loaded_info.get('feature_extractor'), # 同上
                              device=app.models_loaded_info.get('device') # 同上
                          )
                          app.known_features_count = len(identity_recognizer.KNOWN_STUDENT_DATA)
                          print(f"信息: 特征库已刷新，当前 {app.known_features_count} 条。")
                     else: print("信息: 特征提取未启用，跳过特征库刷新。")

                 # result 是更新后的学生数据 (需要构建 URL)
                 student_data = result
                 if student_data.get("avatarPath"):
                     host_url = request.host_url.rstrip('/')
                     student_data["faceImageUrl"] = f"{host_url}{url_for('send_output_file', subpath=student_data['avatarPath'])}"
                 else: student_data["faceImageUrl"] = None
                 student_data.pop("avatarPath", None)
                 student_data['id'] = student_data.get('studentId')

                 return jsonify({ "message": "学生信息更新成功", "student": student_data }), 200
            else:
                status_code = 404 if "不存在" in result else 500
                return jsonify({"error": result}), status_code
        except Exception as e:
            print(f"更新学生 {student_id} 时出错: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500

    @app.route('/api/students/<string:student_id>', methods=['DELETE'])
    def handle_delete_student(student_id):
        """删除指定学号的学生信息"""
        try:
            success, message = database.delete_student(app.loaded_config, student_id)
            if success:
                print("信息: 学生删除成功，将重新加载已知身份特征库...")
                if app.feature_extraction_enabled:
                     identity_recognizer.load_known_features(
                         config=app.loaded_config, db_module=database,
                         face_aligner_model=app.models_loaded_info.get('face_aligner'), # 同上
                         feature_extractor_model=app.models_loaded_info.get('feature_extractor'), # 同上
                         device=app.models_loaded_info.get('device') # 同上
                     )
                     app.known_features_count = len(identity_recognizer.KNOWN_STUDENT_DATA)
                     print(f"信息: 特征库已刷新，当前 {app.known_features_count} 条。")
                else: print("信息: 特征提取未启用，跳过特征库刷新。")
                return jsonify({"message": message}), 200
            else:
                status_code = 404 if "不存在" in message else 500
                return jsonify({"error": message}), status_code
        except Exception as e:
            print(f"删除学生 {student_id} 时出错: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500


    # --- 疲劳检测相关 API ---

    @app.route('/api/process_video', methods=['POST'])
    def handle_process_video():
        if not app.pipeline_initialized: return jsonify({"error": "API 服务不可用 (初始化失败)"}), 503
        if 'video' not in request.files: return jsonify({"error": "请求中缺少 'video' 文件部分"}), 400
        file = request.files['video']
        if not file or file.filename == '': return jsonify({"error": "未选择文件或文件名为空"}), 400
        start_time = time.time()
        original_filename = file.filename
        safe_basename = secure_filename(original_filename) if original_filename else "unknown_video"
        unique_filename = f"{uuid.uuid4().hex}_{safe_basename}"
        temp_input_path = os.path.join(app.loaded_config["upload_dir"], unique_filename)
        try:
            print(f"接收视频上传: {original_filename}, 保存至: {temp_input_path}")
            file.save(temp_input_path)
            relative_video_path, relative_stats_path = app.pipeline.process_uploaded_video(temp_input_path)
            processing_duration = time.time() - start_time
            if relative_video_path:
                host_url = request.host_url.rstrip('/')
                output_video_url = f"{host_url}{url_for('send_output_file', subpath=relative_video_path)}"
                stats_url = f"{host_url}{url_for('send_output_file', subpath=relative_stats_path)}" if relative_stats_path else None
                print(f"视频处理完成。耗时: {processing_duration:.2f}s。 URLs: Video='{output_video_url}', Stats='{stats_url}'")
                return jsonify({
                    "message": "视频处理完成" + ("。" if stats_url else "，但统计报告生成失败或跳过。"),
                    "outputVideoUrl": output_video_url,
                    "statsUrl": stats_url,
                    "durationSeconds": round(processing_duration, 2)
                }), 200
            else:
                print(f"视频处理失败。耗时: {processing_duration:.2f}s")
                return jsonify({"error": "视频处理失败，请检查服务器日志。"}), 500
        except IOError as ioe:
            print(f"视频上传 IO 错误: {ioe}"); traceback.print_exc()
            return jsonify({"error": f"文件保存/读取错误: {ioe}"}), 500
        except Exception as e:
            print(f"处理视频上传未知错误: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器内部错误: {e}"}), 500
        finally:
            if os.path.exists(temp_input_path):
                try: os.remove(temp_input_path); print(f"删除临时上传文件: {temp_input_path}")
                except OSError as e: print(f"警告: 删除临时文件 {temp_input_path} 失败: {e}")


    @app.route('/api/realtime/start', methods=['POST'])
    def handle_start_realtime():
        if not app.pipeline_initialized: return jsonify({"error": "API 服务不可用"}), 503
        if not app.session_manager: return jsonify({"error": "会话管理器未初始化"}), 503
        try:
            session_id = app.session_manager.create_session()
            return jsonify({"message": "实时会话已启动", "sessionId": session_id}), 201
        except Exception as e:
            print(f"启动实时会话出错: {e}"); traceback.print_exc()
            return jsonify({"error": f"无法启动会话: {e}"}), 500


    @app.route('/api/realtime/analyze', methods=['POST'])
    def handle_analyze_frame_session():
        if not app.pipeline_initialized: return jsonify({"error": "API 服务不可用"}), 503
        if not app.pipeline: return jsonify({"error": "分析流水线未初始化"}), 503
        try:
            data = request.get_json()
            if not data or 'image' not in data or 'sessionId' not in data:
                return jsonify({"error": "请求需包含 'image' (Base64) 和 'sessionId'"}), 400
            image_b64 = data['image']
            session_id = data['sessionId']
            if not isinstance(image_b64, str) or not isinstance(session_id, str):
                return jsonify({"error": "'image' 和 'sessionId' 必须是字符串"}), 400
            if len(session_id) != 32 or not all(c in '0123456789abcdef' for c in session_id.lower()):
                 return jsonify({"error": f"sessionId 格式无效: {session_id}"}), 400
        except Exception as e: return jsonify({"error": f"解析 JSON 请求失败: {e}"}), 400
        try:
            if ',' in image_b64: header, encoded = image_b64.split(',', 1)
            else: encoded = image_b64
            img_bytes = base64.b64decode(encoded)
            frame = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
            if frame is None: raise ValueError("无法解码 Base64 图像")
        except (base64.binascii.Error, ValueError) as decode_err:
            return jsonify({"error": f"图像解码失败: {decode_err}"}), 400
        except Exception as generic_decode_err:
             return jsonify({"error": f"处理图像数据未知错误: {generic_decode_err}"}), 400
        try:
            # 调用更新后的 pipeline 方法
            analysis_result = app.pipeline.process_frame_for_session(session_id, frame)
            if analysis_result.get("error") and "会话 ID 无效" in analysis_result["error"]:
                 return jsonify(analysis_result), 404
            elif analysis_result.get("status") == "分析错误":
                 return jsonify(analysis_result), 500
            else:
                 return jsonify(analysis_result), 200
        except sessions.SessionNotFoundError:
             return jsonify({"error": f"会话 ID 无效或已过期: {session_id}", "status": "错误"}), 404
        except Exception as e:
            print(f"处理会话帧内部错误 (会话 {session_id}): {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器分析帧时严重错误: {e}", "status": "分析错误"}), 500


    @app.route('/api/realtime/stop', methods=['POST'])
    def handle_stop_realtime():
        if not app.pipeline_initialized: return jsonify({"error": "API 服务不可用"}), 503
        if not app.session_manager: return jsonify({"error": "会话管理器未初始化"}), 503
        try:
            data = request.get_json()
            if not data or 'sessionId' not in data: return jsonify({"error": "请求需包含 'sessionId'"}), 400
            session_id = data['sessionId']
            if not isinstance(session_id, str) or len(session_id) != 32: return jsonify({"error": "sessionId 格式无效"}), 400
            print(f"请求停止会话 ID: {session_id}")
        except Exception as e: return jsonify({"error": f"解析 JSON 请求失败: {e}"}), 400
        try:
            session_data = app.session_manager.get_session_data_for_reporting(session_id)
            if not session_data:
                print(f"停止会话失败: ID 未找到 {session_id}")
                return jsonify({"error": f"会话 ID 未找到或已停止: {session_id}"}), 404
            report_generated, relative_report_path, report_filepath = _generate_session_report_on_stop(
                session_id, session_data, app.loaded_config
            )
            removed = app.session_manager.remove_session(session_id)
            if not removed: print(f"警告: 获取数据后未能移除会话 {session_id}")
            if report_generated and relative_report_path:
                host_url = request.host_url.rstrip('/')
                report_url = f"{host_url}{url_for('send_output_file', subpath=relative_report_path)}"
                print(f"会话 {session_id} 成功停止，报告 URL: {report_url}")
                return jsonify({ "message": "实时会话已成功停止。", "reportUrl": report_url }), 200
            else:
                print(f"会话 {session_id} 已停止，但报告生成失败。")
                return jsonify({"message": "实时会话已停止，但无法生成 HTML 报告。", "reportUrl": None}), 200
        except sessions.SessionNotFoundError:
             print(f"停止会话失败: ID 未找到 {session_id}")
             return jsonify({"error": f"会话 ID 未找到或已停止: {session_id}"}), 404
        except Exception as e:
            print(f"停止会话 {session_id} 时内部错误: {e}"); traceback.print_exc()
            return jsonify({"error": f"服务器停止会话时严重错误: {e}"}), 500

    # 提供输出文件路由 (GET /outputs/<path:subpath>)
    @app.route('/outputs/<path:subpath>')
    def send_output_file(subpath):
        base_dir = os.path.abspath(app.loaded_config["output_base_dir"])
        requested_path = os.path.normpath(os.path.join(base_dir, subpath.lstrip('/\\')))
        common_prefix = os.path.commonpath([requested_path, base_dir])
        if common_prefix != base_dir:
             print(f"*** 安全警告: 路径遍历尝试 '{requested_path}' 超出允许目录 '{base_dir}'！ ***")
             abort(404)
        if not os.path.isfile(requested_path):
            print(f"错误: 请求文件不存在: '{requested_path}'")
            abort(404)
        directory = os.path.dirname(requested_path);
        filename = os.path.basename(requested_path)
        # print(f"发送文件: 目录='{directory}', 文件名='{filename}'") # 减少日志噪音
        try:
            mimetype, _ = mimetypes.guess_type(requested_path)
            mimetype = mimetype or 'application/octet-stream'
            return send_from_directory(directory, filename, mimetype=mimetype, as_attachment=False)
        except Exception as e:
            print(f"发送文件 '{subpath}' 时出错: {e}"); traceback.print_exc()
            abort(500)


# --- 辅助函数 (用于 handle_stop_realtime) ---
def _generate_session_report_on_stop(session_id, session_data, config):
    try:
        end_time = datetime.now()
        start_time = session_data.get('start_time', end_time)
        total_session_duration = (end_time - start_time).total_seconds()
        total_frames_processed = session_data.get('frame_count', 0)
        timestamp_str = end_time.strftime("%Y%m%d_%H%M%S")
        session_short_id = session_id[:8]
        report_filename = f"report_session_{session_short_id}_{timestamp_str}.html"
        run_output_dir = os.path.join(config["output_base_dir"], f"session_{session_short_id}_{timestamp_str}")
        os.makedirs(run_output_dir, exist_ok=True)
        report_filepath = os.path.join(run_output_dir, report_filename)
        fatigue_stats_data = session_data.get('tracked_info', {}).get('fatigue_stats', {})
        fatigue_states_map = config.get("fatigue_states_map", {})
        success = reporting.generate_html_report(
            fatigue_stats_data, report_filepath, fatigue_states_map,
            report_title=f"实时疲劳监测会话报告 (ID: {session_short_id})",
            source_info=f"会话 ID: {session_id}",
            video_info=(f"开始: {start_time.strftime('%Y-%m-%d %H:%M:%S')}, "
                        f"结束: {end_time.strftime('%Y-%m-%d %H:%M:%S')}, "
                        f"时长: {total_session_duration:.1f}s, "
                        f"帧数: {total_frames_processed}")
        )
        if success:
            run_dir_basename = os.path.basename(run_output_dir)
            relative_path = os.path.join(run_dir_basename, report_filename).replace(os.sep, '/')
            return True, relative_path, report_filepath
        else:
            return False, None, None
    except Exception as report_err:
        print(f"停止会话 {session_id} 生成报告出错: {report_err}"); traceback.print_exc()
        return False, None, None
