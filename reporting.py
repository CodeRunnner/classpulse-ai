# -*- coding: utf-8 -*-
"""
报告生成模块

负责根据分析结果生成 HTML 格式的统计报告，并包含签到信息。
"""

import os
import traceback
from datetime import datetime

def generate_html_report(fatigue_stats, stats_filepath, fatigue_states_map,
                         all_students, 
                         recognized_identities,
                         report_title="课堂状态与签到报告", 
                         source_info="N/A", video_info="N/A"):
    """
    根据疲劳统计和身份识别数据生成包含签到信息的 HTML 报告 (中文)。

    Args:
        fatigue_stats (dict): 疲劳统计数据 {track_id: {level: duration_seconds}}.
        stats_filepath (str): HTML 报告的保存路径。
        fatigue_states_map (dict): 疲劳状态的定义 {level: {'name': str, 'color': tuple}}.
        all_students (list): 完整的学生列表，每个元素是包含 'studentId' 和 'name' 的字典。
        recognized_identities (dict): 视频/会话中识别出的身份映射 {track_id: recognized_name}。
                                      "Unknown" 表示未识别。
        report_title (str): 报告标题。
        source_info (str): 数据来源信息 (如视频文件名或会话 ID)。
        video_info (str): 视频或会话的详细信息。

    Returns:
        bool: 报告是否成功生成。
    """
    print(f"正在生成 HTML 统计与签到报告至: {stats_filepath}")
    try:
        # --- 准备签到数据 ---
        expected_students = {s['name']: s['studentId'] for s in all_students} # 预期学生姓名 -> ID 映射
        expected_student_names = set(expected_students.keys())

        # 从识别结果中提取有效姓名
        detected_valid_names = {name for name in recognized_identities.values() if name != "Unknown"}

        # 计算签到和缺勤名单
        present_names = expected_student_names.intersection(detected_valid_names)
        absent_names = expected_student_names - present_names
        # 未识别的跟踪ID (被过滤掉，但可以记录)
        unknown_track_ids = {track_id for track_id, name in recognized_identities.items() if name == "Unknown"}

        num_expected = len(expected_student_names)
        num_present = len(present_names)
        num_absent = len(absent_names)
        num_unknown = len(unknown_track_ids) # 检测到但未识别的人数
        attendance_rate = (num_present / num_expected * 100) if num_expected > 0 else 0

        # --- HTML 模板和样式 (与之前类似，稍作调整) ---
        html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{report_title}</title>
    <style>
        body {{ font-family: 'Segoe UI', 'Microsoft YaHei', Tahoma, Geneva, Verdana, sans-serif; margin: 20px; background-color: #f9f9f9; color: #333; }}
        .container {{ max-width: 900px; margin: auto; background-color: #fff; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        h1, h2 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; margin-bottom: 20px; }}
        h1 {{ text-align: center; font-size: 1.8em; }}
        h2 {{ font-size: 1.4em; }}
        p {{ line-height: 1.6; }}
        strong {{ color: #34495e; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; margin-bottom: 30px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
        th, td {{ border: 1px solid #e0e0e0; padding: 12px 15px; text-align: left; word-wrap: break-word; }}
        th {{ background-color: #3498db; color: #ffffff; font-weight: bold; text-transform: uppercase; font-size: 0.9em; letter-spacing: 0.5px; }}
        tr:nth-child(even) {{ background-color: #f2f9fc; }}
        tr:hover {{ background-color: #eaf5fc; }}
        .summary-table th {{ width: 25%; text-align: center; }} /* Adjusted for 4 columns */
        .summary-table td {{ text-align: center; font-size: 1.1em; }}
        .details-table th:first-child {{ width: 25%; }} /* ID / Name */
        .details-table th:nth-child(2) {{ width: 20%; }} /* Status */
        .details-table th:nth-child(3) {{ width: 25%; }} /* Duration */
        .details-table th:nth-child(4) {{ width: 30%; }} /* Percentage */
        .signin-list {{ list-style-type: none; padding: 0; column-count: 3; column-gap: 20px; }} /* Multi-column list */
        .signin-list li {{ margin-bottom: 8px; background-color: #ecf0f1; padding: 5px 10px; border-radius: 4px; font-size: 0.95em; }}
        .present {{ color: #27ae60; font-weight: bold; }}
        .absent {{ color: #c0392b; font-weight: bold; }}
        .footer {{ margin-top: 40px; text-align: center; font-size: 0.85em; color: #7f8c8d; }}
        .status-清醒 {{ color: #2ecc71; font-weight: bold; }} /* Green */
        .status-轻度疲劳 {{ color: #f39c12; font-weight: bold; }} /* Orange */
        .status-严重疲劳 {{ color: #e74c3c; font-weight: bold; }} /* Red */
        .status-未知状态 {{ color: #95a5a6; font-style: italic; }} /* Gray */
        .info-box {{ background-color: #ecf0f1; border-left: 5px solid #3498db; padding: 15px; margin-bottom: 20px; border-radius: 4px; }}
        .info-box p {{ margin: 5px 0; }}
        .note {{ font-size: 0.9em; color: #7f8c8d; margin-top: 10px; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{report_title}</h1>
        <div class="info-box">
            <p><strong>报告生成时间:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>处理来源:</strong> {source_info}</p>
            <p><strong>视频/会话信息:</strong> {video_info}</p>
        </div>

        <!-- 新增：签到统计 -->
        <h2>签到统计</h2>
        <table class="summary-table">
          <thead><tr><th>应到人数</th><th>实到人数</th><th>缺勤人数</th><th>出勤率</th></tr></thead>
          <tbody>
            <tr>
              <td>{num_expected}</td>
              <td class="present">{num_present}</td>
              <td class="absent">{num_absent}</td>
              <td>{attendance_rate:.1f}%</td>
            </tr>
          </tbody>
        </table>
        <p class="note">注：实到人数基于视频中成功识别出的学生姓名与学生名单比对得出。检测到但未能识别身份的人 ({num_unknown} 人) 未计入实到。签到名单基于姓名匹配，若存在重名可能影响准确性。</p>

        <h3>已签到学生 ({num_present} 人)</h3>
        """
        if present_names:
            html_content += "<ul class='signin-list'>"
            for name in sorted(list(present_names)):
                student_id = expected_students.get(name, "ID N/A") # 获取学号
                html_content += f"<li>{name} ({student_id})</li>"
            html_content += "</ul>"
        else:
            html_content += "<p>无已签到学生。</p>"

        html_content += f"""
        <h3 class="absent">缺勤学生 ({num_absent} 人)</h3>
        """
        if absent_names:
            html_content += "<ul class='signin-list'>"
            for name in sorted(list(absent_names)):
                student_id = expected_students.get(name, "ID N/A") # 获取学号
                html_content += f"<li>{name} ({student_id})</li>"
            html_content += "</ul>"
        else:
            html_content += "<p>无缺勤学生。</p>"


        html_content += "<h2>疲劳状态总体统计摘要</h2>"
        if not fatigue_stats:
            html_content += "<p>未检测到或未成功跟踪任何目标，无疲劳统计数据。</p>"
        else:
            overall_total_duration = 0.0
            overall_duration_by_state = {level: 0.0 for level in fatigue_states_map}
            num_tracked_ids_fatigue = len(fatigue_stats) # 参与疲劳统计的ID数

            for track_id, durations in fatigue_stats.items():
                id_total_duration = sum(durations.values())
                overall_total_duration += id_total_duration
                for level, duration in durations.items():
                    if level in overall_duration_by_state:
                        overall_duration_by_state[level] += duration
                    else:
                        # 如果track_id未识别，记录为unknown的统计；如果已识别，也按level统计
                        print(f"警告: 报告生成时发现未知疲劳等级 '{level}' (Track ID: {track_id}), 已忽略。")

  
            html_content += f"<p><strong>共检测到 {num_tracked_ids_fatigue} 个不同的跟踪目标参与疲劳统计。</strong></p>"
            html_content += f"<p><strong>总计分析时长 (所有目标合计): {overall_total_duration:.2f} 秒</strong></p>"
            html_content += "<table class='summary-table'><thead><tr><th>状态</th><th>总时长 (秒)</th><th>总占比 (%)</th></tr></thead><tbody>"
            if overall_total_duration > 0.001:
                for level in sorted(fatigue_states_map.keys()):
                    duration = overall_duration_by_state.get(level, 0.0)
                    state_info = fatigue_states_map[level]
                    state_name = state_info['name']; state_class = f"status-{state_name.replace(' ', '')}"
                    percentage = (duration / overall_total_duration * 100)
                    html_content += f"""
                    <tr><td class='{state_class}'>{state_name}</td><td>{duration:.2f}</td><td>{percentage:.1f}%</td></tr>"""
            else:
                 html_content += "<tr><td colspan='3'>无有效分析时长。</td></tr>"
            html_content += "</tbody></table>"

            # --- 各跟踪目标详细统计 (加入姓名) ---
            html_content += "<h2>各跟踪目标疲劳详细统计</h2>"
            html_content += "<table class='details-table'><thead><tr><th>跟踪 ID / 姓名</th><th>状态</th><th>持续时长 (秒)</th><th>占该目标总时长 (%)</th></tr></thead><tbody>"
            # 按 track_id 排序
            for track_id in sorted(fatigue_stats.keys()):
                durations = fatigue_stats[track_id]
                total_duration_this_id = sum(durations.values())
                # 尝试获取识别的姓名
                recognized_name = recognized_identities.get(track_id, "Unknown")
                display_id_name = f"ID: {track_id}<br><small>姓名: {recognized_name}</small>"
                if recognized_name == "Unknown":
                     display_id_name = f"ID: {track_id}<br><small>(未识别)</small>"

                valid_durations = {k: v for k, v in durations.items() if k in fatigue_states_map and v > 0.001}
                rowspan = len(valid_durations) if valid_durations else 1

                html_content += f"<tr><td rowspan='{rowspan}'><strong>{display_id_name}</strong><br><small>(总计: {total_duration_this_id:.2f}s)</small></td>"

                if not valid_durations:
                    html_content += "<td colspan='3'><i>无疲劳状态记录或时长过短</i></td></tr>"; continue

                first_row = True
                for level in sorted(valid_durations.keys()):
                    duration = valid_durations[level]
                    state_info = fatigue_states_map[level]
                    state_name = state_info['name']; state_class = f"status-{state_name.replace(' ', '')}"
                    percentage = (duration / total_duration_this_id * 100) if total_duration_this_id > 0.001 else 0

                    if not first_row: html_content += "<tr>"
                    html_content += f"""
                        <td class='{state_class}'>{state_name}</td><td>{duration:.2f}</td><td>{percentage:.1f}%</td></tr>"""
                    first_row = False

            html_content += "</tbody></table>"

        # --- 页脚 ---
        html_content += f"""
        <p class="footer">报告由课堂状态分析系统 ({datetime.now().year}) 自动生成。</p>
    </div></body></html>"""

        # 写入文件
        with open(stats_filepath, 'w', encoding='utf-8') as f:
            f.write(html_content)
        print("HTML 统计与签到报告保存成功。")
        return True
    except Exception as e:
        print(f"错误: 无法将 HTML 报告保存到文件 {stats_filepath}: {e}")
        traceback.print_exc()
        return False