# -*- coding: utf-8 -*-
"""
应用运行入口脚本

负责创建 Flask 应用实例并启动 HTTP 服务。
"""

import os
import traceback

# 从 api 模块导入应用工厂函数
from api import create_app

if __name__ == "__main__":
    print("\n" + "="*50)
    print("--- 启动 Flask 疲劳检测 API 服务 ---")

    try:
        # 调用工厂函数创建 Flask 应用实例
        # 工厂函数内部会处理配置加载和核心组件初始化
        app = create_app()

        # 从 app 对象获取初始化状态和配置信息
        loaded_config = app.loaded_config
        pipeline_initialized = app.pipeline_initialized
        feature_extraction_enabled = app.feature_extraction_enabled

        print(f"配置: 输出目录='{loaded_config['output_base_dir']}'")
        print(f"配置: 上传目录='{loaded_config['upload_dir']}'")
        print(f"配置: 字体路径='{loaded_config['font_path']}'")

        # 检查初始化结果
        if not pipeline_initialized:
            print("\n" + "***"*10)
            print("*** 严重警告: 核心服务未能成功初始化! API 可能无法正常工作。 ***")
            print("*** 请检查之前的错误日志，特别是模型和字体文件路径。 ***")
            print("***"*10 + "\n")
           
        elif not feature_extraction_enabled:
            print("\n*** 警告: 人脸识别/特征提取模型加载失败或未启用! 相关功能将不可用。 ***\n")
        else:
             print("\n核心服务已成功初始化。\n")


        # 获取运行参数
        host = os.environ.get('FLASK_RUN_HOST', '0.0.0.0')
        port = int(os.environ.get('FLASK_RUN_PORT', 5001))
        debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() in ['true', '1', 't', 'yes']

        print(f"Flask 运行模式: {'Debug (调试模式)' if debug_mode else 'Production (生产模式)'}")
        print(f"服务监听地址: http://{host}:{port}")
        print(f"可通过 'http://127.0.0.1:{port}' 或局域网 IP 访问 (如果 host='0.0.0.0')")
        print("提示: 访问 '/' 路径可查看 API 状态。")
        print("按 Ctrl+C 停止服务"); print("="*50 + "\n")

        app.run(host=host, port=port, debug=debug_mode, threaded=True, use_reloader=False)

    except Exception as run_err:
         print(f"\n--- Flask 应用启动失败 ---")
         print(f"错误: {run_err}")
         traceback.print_exc()

    print("\n" + "="*50); print("--- Flask 服务已停止 ---"); print("="*50)