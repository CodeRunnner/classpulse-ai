# -*- coding: utf-8 -*-
"""
核心分析流水线编排模块
包含 FatigueAnalysisPipeline 类，负责协调调用各个子模块 (检测、跟踪、处理、识别、疲劳分析)，
执行视频文件和实时帧的处理流程。
它依赖于外部加载的模型和会话管理器。
"""

import os
import cv2
import torch
import numpy as np
import math
import time
import traceback
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename

# --- 从解耦后的模块导入 ---
import utils
import reporting # <--- 已更新的 reporting 模块
import face_detector
import face_tracker
import face_processor
import fatigue_detector
import identity_recognizer
import database as db_module 

class SessionNotFoundError(Exception):
    pass

class FatigueAnalysisPipeline:
    """执行疲劳分析的核心逻辑编排器"""
    def __init__(self, config, loaded_models_data, session_manager, feature_extraction_enabled):
        """
        初始化分析流水线编排器。

        Args:
            config (dict): 应用程序配置。
            loaded_models_data (dict): 包含已加载模型和设备信息的字典。
            session_manager (SessionManager): 会话管理器实例。
            feature_extraction_enabled (bool): 特征提取功能是否成功加载并启用。
        """
        self.config = config
        self.session_manager = session_manager
        self.feature_extraction_enabled = feature_extraction_enabled # 用于控制是否执行特征提取

        # 从loaded_models_data获取模型和设备
        self.models = loaded_models_data['models']
        self.device = loaded_models_data['device']

        # 解包常用模型 (供子模块调用)
        self.face_detector_model = self.models.get('face_detector')
        self.tracker_instance = self.models.get('tracker')
        self.fatigue_detector_model = self.models.get('fatigue_detector')
        self.face_aligner_model = self.models.get('face_aligner')
        self.feature_extractor_model = self.models.get('feature_extractor')

        # 获取配置和模型元数据
        self.fatigue_class_names = self.models.get('fatigue_class_names', {})
        self.fatigue_name_to_id = self.models.get('fatigue_name_to_id', {})
        self.EYE_CLOSED_CLS_NAME = config.get('EYE_CLOSED_CLS_NAME', 'eye_closed')
        self.YAWN_CLS_NAME = config.get('YAWN_CLS_NAME', 'yawn')

        self.font_path = config["font_path"]
        self.min_face_size = config["min_face_size"]
        self.conf_thres_face = config["conf_thres_face"]
        self.iou_thres_face = config["iou_thres_face"]
        self.conf_thres_fatigue = config["conf_thres_fatigue"]
        self.iou_thres_fatigue = config["iou_thres_fatigue"]
        self.fatigue_states_map = config["fatigue_states_map"]
        self.EYE_CLOSED_THRESH = config["fatigue_eye_closed_thresh"]
        self.YAWN_THRESH = config["fatigue_yawn_thresh"]

        print("疲劳分析流水线编排器初始化完成。")
        print(f"  - 特征提取/身份识别功能状态: {'启用' if self.feature_extraction_enabled else '禁用'}")
        print(f"  - 已知学生特征库状态: {'已加载 ' + str(len(identity_recognizer.KNOWN_STUDENT_DATA)) + ' 条' if identity_recognizer.KNOWN_STUDENT_DATA else '未加载或为空'}")


    # --- 视频文件处理 ---
    def process_uploaded_video(self, input_video_path):
        """
        处理上传的视频文件，进行跳帧分析，保存包含签到信息的处理后视频和 HTML 报告。
        """
        print(f"开始处理上传的视频 (包含签到分析): {input_video_path}")
        cap = None; video_writer = None; output_video_path = None; stats_filepath = None; run_output_dir = None
        frames_written_count = 0; processing_error_occurred = False
        total_frames = 0; fps = 0; frame_width = 0; frame_height = 0

        # +++ 获取完整学生列表 +++
        all_students = []
        try:
            # 注意：get_all_students_internal 不应依赖 Flask request 上下文
            all_students = db_module.get_all_students_internal(self.config)
            if not all_students:
                print("警告: 未能从数据库获取学生列表，签到功能将受限。")
            else:
                print(f"已加载 {len(all_students)} 名学生用于签到比对。")
        except Exception as db_err:
            print(f"*** 获取学生列表时出错: {db_err} ***")
            # 继续处理，但签到功能会缺失或不准确

        try:
            cap = cv2.VideoCapture(input_video_path)
            if not cap.isOpened(): raise IOError(f"无法打开视频文件: {input_video_path}")

            frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if not (frame_width > 0 and frame_height > 0): raise ValueError(f"无效的视频尺寸: {frame_width}x{frame_height}")
            if fps <= 0: print(f"警告: 视频 FPS({fps}) 无效, 使用默认值 25.0"); fps = 25.0
            time_per_frame = 1.0 / fps if fps > 0 else 0.04
            print(f"视频属性: {frame_width}x{frame_height} @ {fps:.2f} FPS, 总帧数: {total_frames if total_frames > 0 else '未知'}")

            analysis_interval_seconds = self.config.get("analysis_interval_seconds", 0.5)
            frames_per_analysis = max(1, math.ceil(fps * analysis_interval_seconds)) if fps > 0 else 1
            print(f"疲劳与身份识别分析间隔: 每 {frames_per_analysis} 帧分析一次。")

            timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S"); unique_id = uuid.uuid4().hex[:8]
            try:
                base_filename = secure_filename(os.path.splitext(os.path.basename(input_video_path))[0])
                if not base_filename: base_filename = f"video_{timestamp_str}"
            except Exception as e:
                print(f"警告: 获取安全文件名失败 ({e}), 使用默认名称。")
                base_filename = f"video_{timestamp_str}"
            output_video_filename = f"output_{base_filename}_{unique_id}.mp4"
            stats_filename = f"stats_{base_filename}_{unique_id}.html" # 报告文件名不变
            run_output_dir = os.path.join(self.config["output_base_dir"], f"run_{timestamp_str}_{unique_id}")
            os.makedirs(run_output_dir, exist_ok=True)
            output_video_path = os.path.join(run_output_dir, output_video_filename)
            stats_filepath = os.path.join(run_output_dir, stats_filename) # 报告路径
            print(f"输出目录: {run_output_dir}")

            codec_choice = self.config.get("video_codec", "avc1").upper()
            fourcc = cv2.VideoWriter_fourcc(*codec_choice)
            video_writer = cv2.VideoWriter(output_video_path, fourcc, fps, (frame_width, frame_height))
            if not video_writer.isOpened(): raise IOError(f"无法创建视频写入器，检查 Codec: {codec_choice}")

            # 初始化状态 (包含 identities)
            tracked_info_video = {
                'fatigue_counters': {},
                'fatigue_stats': {},
                'last_known_status': {},
                'identities': {} # <--- 存储 {track_id: recognized_name}
            }

            # --- 逐帧处理 ---
            frame_idx = 0
            while True:
                ret, frame = cap.read()
                if not ret: break

                if frame.shape[1] != frame_width or frame.shape[0] != frame_height:
                    try: frame = cv2.resize(frame, (frame_width, frame_height))
                    except Exception as resize_err:
                        print(f"警告: 帧 {frame_idx} 调整尺寸失败 ({resize_err}), 跳过。"); continue

                vis_frame = frame.copy()
                process_heavy_tasks_this_frame = (frame_idx % frames_per_analysis == 0)

                # --- 1. 人脸检测 ---
                detections_for_tracker = face_detector.detect_faces(
                    frame, self.face_detector_model, self.min_face_size,
                    self.conf_thres_face, self.iou_thres_face
                )

                # --- 2. 人脸跟踪 ---
                tracks = face_tracker.update_tracks(self.tracker_instance, frame, detections_for_tracker)

                # --- 3. 处理每个跟踪目标 ---
                current_frame_active_ids = set()
                if tracks:
                    for track in tracks:
                        if not track.is_confirmed() or track.time_since_update > 1: continue
                        track_id = track.track_id; current_frame_active_ids.add(track_id)
                        ltrb = track.to_ltrb(); x1, y1, x2, y2 = map(int, ltrb)
                        x1,y1 = max(0,x1), max(0,y1); x2,y2 = min(frame_width-1,x2), min(frame_height-1,y2)
                        w, h = x2 - x1, y2 - y1
                        if w <= 0 or h <= 0 or w < self.min_face_size: continue

                        cv2.rectangle(vis_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        id_text_pos = (x1, y1 - 35 if y1 > 35 else y1 + 15)
                        vis_frame = utils.draw_chinese_text_pil(vis_frame, f"ID:{track_id}", id_text_pos, (0, 255, 0), self.font_path, 18)

                        # --- 4. 特征提取与身份识别 ---
                        recognized_name = tracked_info_video['identities'].get(track_id, "Unknown")
                        if self.feature_extraction_enabled and process_heavy_tasks_this_frame:
                            # 仅在需要识别（当前未知或策略要求重识别）时提取特征
                            # (简单策略：只在未知时识别一次)
                            if recognized_name == "Unknown":
                                feature_vector = face_processor.align_and_extract_feature(
                                    frame, [x1, y1, x2, y2],
                                    self.face_aligner_model, self.feature_extractor_model, self.device
                                )
                                if feature_vector is not None:
                                    student_id = identity_recognizer.recognize_identity(feature_vector)
                                    if student_id != "Unknown":
                                        newly_recognized_name = identity_recognizer.get_recognized_name(student_id)
                                        # 如果识别结果有效，则更新
                                        if newly_recognized_name != "Unknown" and newly_recognized_name != "Name N/A":
                                             recognized_name = newly_recognized_name # 更新当前帧显示的名字
                                             tracked_info_video['identities'][track_id] = recognized_name # 存储识别结果
                                        # else: # 可选：识别到了ID但名字无效，仍标记为 Unknown 或特定标记
                                        #    tracked_info_video['identities'][track_id] = "ID识别但无名"
                                    # else: # 可选：如果识别函数返回 Unknown，是否覆盖之前的缓存？一般不覆盖
                                    #    pass
                        # else: # 如果本帧不处理或未启用特征提取，使用缓存的名字

                        # 绘制身份信息 (使用更新后的 recognized_name)
                        name_text_pos = (x1, y1 - 55 if y1 > 55 else y1 + 35)
                        name_color = (255, 165, 0) if recognized_name != "Unknown" else (150, 150, 150)
                        vis_frame = utils.draw_chinese_text_pil(vis_frame, f"{recognized_name}", name_text_pos, name_color, self.font_path, 18)

                        # --- 5. 疲劳状态处理与统计 (代码不变) ---
                        # ... (之前的疲劳检测、状态判断、统计累加逻辑保持不变) ...
                        current_fatigue_level = 0; fatigue_status_text = "状态: --"; fatigue_color = (200, 200, 200)
                        if process_heavy_tasks_this_frame:
                            face_crop_bgr = frame[y1:y2, x1:x2]
                            if face_crop_bgr.size > 0:
                                try:
                                    is_eye_closed, is_yawn = fatigue_detector.detect_fatigue_in_crop(
                                        face_crop_bgr, self.fatigue_detector_model,
                                        self.conf_thres_fatigue, self.iou_thres_fatigue,
                                        self.fatigue_class_names, self.EYE_CLOSED_CLS_NAME, self.YAWN_CLS_NAME
                                    )
                                    if is_eye_closed: current_fatigue_level = 2
                                    elif is_yawn: current_fatigue_level = 1
                                    else: current_fatigue_level = 0

                                    fatigue_info = self.fatigue_states_map.get(current_fatigue_level, {'name':'未知', 'color':(200,200,200)})
                                    fatigue_status_text = f"状态: {fatigue_info['name']}"
                                    details = []
                                    if is_eye_closed: details.append("闭眼")
                                    if is_yawn: details.append("哈欠")
                                    if details: fatigue_status_text += f" ({' + '.join(details)})"
                                    fatigue_color = fatigue_info['color']
                                    tracked_info_video['last_known_status'][track_id] = {'level': current_fatigue_level, 'text': fatigue_status_text, 'color': fatigue_color}
                                except Exception as fatigue_err:
                                     print(f"错误 (帧 {frame_idx}, ID {track_id}): 疲劳检测失败 - {fatigue_err}"); processing_error_occurred = True
                                     fatigue_status_text = "检测错误"; fatigue_color = (0, 0, 0)
                                     tracked_info_video['last_known_status'][track_id] = {'level': -1, 'text': fatigue_status_text, 'color': fatigue_color}
                            else:
                                 print(f"警告 (帧 {frame_idx}, ID {track_id}): 人脸裁剪无效")
                                 fatigue_status_text = "裁剪失败"; fatigue_color = (0, 0, 0); processing_error_occurred = True
                                 tracked_info_video['last_known_status'][track_id] = {'level': -1, 'text': fatigue_status_text, 'color': fatigue_color}
                        else: # 非分析帧，显示上次状态
                            if track_id in tracked_info_video['last_known_status']:
                                last_status = tracked_info_video['last_known_status'][track_id]
                                current_fatigue_level = last_status['level']
                                fatigue_status_text = last_status['text']
                                fatigue_color = last_status['color']

                        # 绘制状态文本
                        status_text_pos = (x1, y1 - 15 if y1 > 15 else y1 + 55)
                        vis_frame = utils.draw_chinese_text_pil(vis_frame, fatigue_status_text, status_text_pos, (fatigue_color[2], fatigue_color[1], fatigue_color[0]), self.font_path, 18)

                        # 更新统计
                        stats = tracked_info_video['fatigue_stats'].setdefault(track_id, {level: 0.0 for level in self.fatigue_states_map})
                        valid_level = current_fatigue_level if current_fatigue_level in self.fatigue_states_map else 0
                        if time_per_frame > 0: stats[valid_level] += time_per_frame


                # 清理不再出现的 track_id 的临时状态
                stale_ids_status = set(tracked_info_video['last_known_status'].keys()) - current_frame_active_ids
                for stale_id in stale_ids_status: del tracked_info_video['last_known_status'][stale_id]
                # identities 不需要主动清理，除非内存考虑，因为它代表历史识别结果
                # stale_ids_identities = set(tracked_info_video['identities'].keys()) - current_frame_active_ids
                # for stale_id in stale_ids_identities: del tracked_info_video['identities'][stale_id]

                cv2.putText(vis_frame, f"Frame: {frame_idx}", (frame_width - 150, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

                if video_writer and video_writer.isOpened():
                    try: video_writer.write(vis_frame); frames_written_count += 1
                    except Exception as write_err: print(f"错误 (帧 {frame_idx}): 写入视频帧失败 - {write_err}"); processing_error_occurred = True; break
                else: print(f"错误 (帧 {frame_idx}): 视频写入器无效。"); processing_error_occurred = True; break

                frame_idx += 1
                if frame_idx % 100 == 0: print(f"  已处理 {frame_idx} 帧...", end='\r')

            # --- 循环结束后 ---
            print(f"\n视频处理结束。总处理帧: {frame_idx}, 写入帧: {frames_written_count}。")

            # --- 6. 生成 HTML 报告 (传递新参数) ---
            report_generated = False; relative_stats_path = None
            if stats_filepath and not processing_error_occurred:
                # +++ 调用更新后的 reporting 函数 +++
                report_generated = reporting.generate_html_report(
                    fatigue_stats=tracked_info_video['fatigue_stats'],
                    stats_filepath=stats_filepath,
                    fatigue_states_map=self.fatigue_states_map,
                    all_students=all_students, # <--- 传递学生列表
                    recognized_identities=tracked_info_video['identities'], # <--- 传递识别结果
                    report_title=f"课堂状态与签到报告 ({os.path.basename(input_video_path)})", # 更新标题
                    source_info=f"视频: {os.path.basename(input_video_path)}",
                    video_info=f"尺寸:{frame_width}x{frame_height}, FPS:{fps:.2f}, 帧数:{frame_idx}"
                )
                if report_generated:
                    run_dir_basename = os.path.basename(run_output_dir)
                    relative_stats_path = os.path.join(run_dir_basename, stats_filename).replace(os.sep, '/')
                else: print("警告: HTML 统计与签到报告生成失败。")
            elif processing_error_occurred: print("警告: 因处理错误跳过生成统计报告。")
            else: print("警告: 统计文件路径无效，无法生成报告。")

            # --- 7. 返回结果 (与之前相同) ---
            is_successful = (frames_written_count > 0) and (not processing_error_occurred)
            if not is_successful:
                 print(f"*** 视频处理失败或未写入有效帧 ***")
                 if output_video_path and os.path.exists(output_video_path) and frames_written_count == 0:
                     try: os.remove(output_video_path); print(f"已删除空输出视频: {output_video_path}")
                     except OSError as e: print(f"警告: 删除空文件失败: {e}")
                 return None, None

            run_dir_basename = os.path.basename(run_output_dir)
            relative_video_path = os.path.join(run_dir_basename, output_video_filename).replace(os.sep, '/')

            print(f"视频处理成功。Video='{relative_video_path}', Stats='{relative_stats_path}'")
            return relative_video_path, relative_stats_path

        except Exception as e:
            print(f"\n--- 处理视频时发生严重异常 ---"); traceback.print_exc()
            return None, None
        finally:
            print("清理视频处理资源...")
            if cap is not None: cap.release(); print("  - 视频捕获释放。")
            if video_writer is not None and video_writer.isOpened(): video_writer.release(); print("  - 视频写入释放。")
            print("资源清理完毕。")


    # --- 实时会话处理 ---
    @torch.no_grad()
    def process_frame_for_session(self, session_id, frame):
        # 1. 获取会话数据
        try:
            session_data = self.session_manager.get_session(session_id)
        except SessionNotFoundError:
            return {"status": "错误", "error": f"会话 ID 无效或已过期: {session_id}", "session_id": session_id, "details": []}
        except Exception as e:
            print(f"获取会话 {session_id} 数据时出错: {e}")
            return {"status": "错误", "error": f"获取会话数据时出错: {e}", "session_id": session_id, "details": []}

        if frame is None: return {"status": "错误", "error": "输入帧为空", "session_id": session_id, "details": []}
        frame_height, frame_width = frame.shape[:2]
        if frame_height == 0 or frame_width == 0:
             return {"status": "错误", "error": "输入帧尺寸无效", "session_id": session_id, "details": []}

        # 计算时间增量
        now = datetime.now()
        time_delta = 0.0
        last_frame_time = session_data.get('last_frame_time')
        if last_frame_time:
             time_delta = min((now - last_frame_time).total_seconds(), 1.0); time_delta = max(time_delta, 0.0)
        session_data['last_frame_time'] = now

        # 获取会话中的跟踪信息 (包含 'features', 'fatigue_counters', 'fatigue_stats', 'identities')
        tracked_info = session_data['tracked_info']
        results = {"status": "清醒", "details": [], "session_id": session_id}
        highest_fatigue_level_this_frame = 0

        try:
            # 2. 人脸检测
            detections_for_tracker = face_detector.detect_faces(
                frame, self.face_detector_model, self.min_face_size,
                self.conf_thres_face, self.iou_thres_face
            )

            # 3. 人脸跟踪
            tracks = face_tracker.update_tracks(self.tracker_instance, frame, detections_for_tracker)

            # 4. 处理每个有效跟踪
            current_frame_active_ids = set()
            if tracks:
                for track in tracks:
                    if not track.is_confirmed() or track.time_since_update > 1: continue
                    track_id = track.track_id; current_frame_active_ids.add(track_id)
                    ltrb = track.to_ltrb(); x1,y1,x2,y2=map(int, ltrb);
                    x1,y1=max(0,x1),max(0,y1); x2,y2=min(frame_width-1,x2),min(frame_height-1,y2);
                    w,h=x2-x1,y2-y1
                    if w <= 0 or h <= 0 or w < self.min_face_size: continue

                    # --- 5. 人脸特征提取与身份识别 ---
                    recognized_name = tracked_info['identities'].get(track_id, "Unknown") # 尝试从会话获取缓存的身份
                    feature_vector = None # 本帧是否提取了特征

                    if self.feature_extraction_enabled and recognized_name == "Unknown":
                        feature_vector = face_processor.align_and_extract_feature(
                            frame, [x1, y1, x2, y2],
                            self.face_aligner_model, self.feature_extractor_model, self.device
                        )
                        if feature_vector is not None:
                            student_id = identity_recognizer.recognize_identity(feature_vector)
                            if student_id != "Unknown":
                                newly_recognized_name = identity_recognizer.get_recognized_name(student_id)
                                if newly_recognized_name != "Unknown" and newly_recognized_name != "Name N/A":
                                    recognized_name = newly_recognized_name
                                    tracked_info['identities'][track_id] = recognized_name # 存储身份结果

                    # --- 6. 疲劳检测与状态更新 ---
                    current_fatigue_level = 0; fatigue_status_text = "状态: --"; closed_count=0; yawn_count=0
                    face_crop_bgr = frame[y1:y2, x1:x2]
                    if face_crop_bgr.size > 0:
                        try:
                            is_eye_closed, is_yawn = fatigue_detector.detect_fatigue_in_crop(
                                face_crop_bgr, self.fatigue_detector_model,
                                self.conf_thres_fatigue, self.iou_thres_fatigue,
                                self.fatigue_class_names, self.EYE_CLOSED_CLS_NAME, self.YAWN_CLS_NAME
                            )
                            counters = tracked_info['fatigue_counters'].setdefault(track_id, {'eye_closed_frames': 0, 'yawn_frames': 0})
                            counters['eye_closed_frames'] = counters['eye_closed_frames'] + 1 if is_eye_closed else 0
                            counters['yawn_frames'] = counters['yawn_frames'] + 1 if is_yawn else 0
                            closed_count = counters['eye_closed_frames']; yawn_count = counters['yawn_frames']

                            if closed_count >= self.EYE_CLOSED_THRESH: current_fatigue_level = 2
                            elif yawn_count >= self.YAWN_THRESH: current_fatigue_level = 2
                            elif is_yawn: current_fatigue_level = 1
                            else: current_fatigue_level = 0

                            fatigue_info = self.fatigue_states_map.get(current_fatigue_level, {'name':'未知'})
                            fatigue_status_text = f"{fatigue_info['name']}"
                            details_list = []
                            if current_fatigue_level == 2:
                                if closed_count >= self.EYE_CLOSED_THRESH: details_list.append(f"闭眼≥{self.EYE_CLOSED_THRESH}帧")
                                if yawn_count >= self.YAWN_THRESH: details_list.append(f"哈欠≥{self.YAWN_THRESH}帧")
                            elif current_fatigue_level == 1:
                                if is_yawn: details_list.append(f"哈欠({yawn_count}帧)")
                            if details_list: fatigue_status_text += f" ({' + '.join(details_list)})"

                            stats = tracked_info['fatigue_stats'].setdefault(track_id, {level: 0.0 for level in self.fatigue_states_map})
                            if time_delta > 0: stats[current_fatigue_level] += time_delta

                            results["details"].append({
                                "bbox": [x1, y1, x2, y2], "track_id": track_id,
                                "identity": recognized_name, # 加入识别结果
                                "instant_status": fatigue_status_text, "level": current_fatigue_level
                            })
                            highest_fatigue_level_this_frame = max(highest_fatigue_level_this_frame, current_fatigue_level)

                        except Exception as fatigue_err:
                             print(f"错误 (会话 {session_id}, ID {track_id}): 疲劳检测失败 - {fatigue_err}")
                             results["details"].append({"bbox": [x1, y1, x2, y2], "track_id": track_id, "identity": recognized_name, "instant_status": "检测错误", "level": -1})
                    else:
                         print(f"警告 (会话 {session_id}, ID {track_id}): 人脸裁剪区域无效")
                         results["details"].append({"bbox": [x1, y1, x2, y2], "track_id": track_id, "identity": recognized_name, "instant_status": "裁剪失败", "level": -1})

            # 7. 清理不再活跃的 track_id 的状态
            stale_ids_session = set(tracked_info['fatigue_counters'].keys()) - current_frame_active_ids
            for stale_id in stale_ids_session:
                if stale_id in tracked_info['fatigue_counters']: del tracked_info['fatigue_counters'][stale_id]
                if stale_id in tracked_info['identities']: del tracked_info['identities'][stale_id]

            # 8. 设置最终总体状态
            overall_status_info = self.fatigue_states_map.get(highest_fatigue_level_this_frame, {'name': '未知'})
            results["status"] = overall_status_info['name']
            if highest_fatigue_level_this_frame > 0:
                 causes = set()
                 for d in results['details']:
                      if d['level'] == highest_fatigue_level_this_frame:
                           if "闭眼" in d.get('instant_status',''): causes.add("闭眼")
                           if "哈欠" in d.get('instant_status',''): causes.add("哈欠")
                 if causes: results["status"] += f" ({' + '.join(sorted(list(causes)))})"

        except Exception as e:
            results["status"] = "分析错误"; results["error"] = str(e)
            print(f"错误: 处理会话 {session_id} 帧 {session_data.get('frame_count', 0)} 时发生异常: {e}")
            traceback.print_exc()

        # 9. 更新会话元数据
        session_data['frame_count'] += 1
        return results


    # --- 无状态单帧分析 ---
    @torch.no_grad()
    def analyze_single_frame_for_api(self, frame):
        if frame is None: return {"status": "错误", "error": "输入帧为空", "details": []}
        frame_height, frame_width = frame.shape[:2]
        if frame_height == 0 or frame_width == 0:
            return {"status": "错误", "error": "输入帧尺寸无效", "details": []}
        results = {"status": "清醒", "details": []} ; highest_fatigue_level = 0
        try:
            face_results = self.face_detector_model(frame, conf=self.conf_thres_face, iou=self.iou_thres_face, verbose=False)[0]
            if face_results.boxes:
                for box in face_results.boxes:
                    x1,y1,x2,y2=map(int, box.xyxy[0].tolist());
                    x1,y1=max(0,x1),max(0,y1); x2,y2=min(frame_width-1,x2),min(frame_height-1,y2);
                    w,h=x2-x1,y2-y1
                    if w <= 0 or h <= 0 or w < self.min_face_size: continue
                    face_crop_bgr = frame[y1:y2, x1:x2];
                    if face_crop_bgr.size == 0: continue
                    current_face_fatigue_level = 0; detected_state_name = "清醒"
                    is_eye_closed, is_yawn = fatigue_detector.detect_fatigue_in_crop(
                         face_crop_bgr, self.fatigue_detector_model,
                         self.conf_thres_fatigue, self.iou_thres_fatigue,
                         self.fatigue_class_names, self.EYE_CLOSED_CLS_NAME, self.YAWN_CLS_NAME
                     )
                    level_info_0 = self.fatigue_states_map.get(0, {'name':'清醒'})
                    level_info_1 = self.fatigue_states_map.get(1, {'name':'轻度疲劳'})
                    level_info_2 = self.fatigue_states_map.get(2, {'name':'严重疲劳'})
                    if is_eye_closed:
                        current_face_fatigue_level = 2; detected_state_name = f"{level_info_2['name']} (检测到闭眼)"
                    elif is_yawn:
                        current_face_fatigue_level = 1; detected_state_name = f"{level_info_1['name']} (检测到哈欠)"
                    else:
                        current_face_fatigue_level = 0; detected_state_name = level_info_0['name']
                    highest_fatigue_level = max(highest_fatigue_level, current_face_fatigue_level)
                    results["details"].append({
                        "bbox": [x1, y1, x2, y2],
                        "instant_status": detected_state_name,
                        "level": current_face_fatigue_level
                    })
            overall_status_info = self.fatigue_states_map.get(highest_fatigue_level, {'name': '未知'})
            results["status"] = overall_status_info['name']
            if highest_fatigue_level > 0:
                 causes = set()
                 for d in results['details']:
                      if d['level'] == highest_fatigue_level:
                           if "闭眼" in d.get('instant_status',''): causes.add("闭眼")
                           if "哈欠" in d.get('instant_status',''): causes.add("哈欠")
                 if causes: results["status"] += f" (检测到 {' + '.join(sorted(list(causes)))})"
        except Exception as e:
            results["status"] = "分析错误"; results["error"] = str(e)
            print(f"错误: 分析单帧时发生异常: {e}"); traceback.print_exc()
        return results