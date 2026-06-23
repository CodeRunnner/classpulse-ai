# -*- coding: utf-8 -*-
"""
工具模块

包含通用的辅助函数，例如在图像上绘制中文文本。
"""

import os
import cv2
import numpy as np
from PIL import ImageFont, ImageDraw, Image

def draw_chinese_text_pil(img_np, text, pos, color_rgb, font_path, font_size=20):
    """
    使用 PIL 在 NumPy 图像上绘制中文文本。

    Args:
        img_np (numpy.ndarray): 输入的 OpenCV 图像 (BGR 格式)。
        text (str): 要绘制的文本。
        pos (tuple): 文本左上角坐标 (x, y)。
        color_rgb (tuple): 文本颜色 (R, G, B)。
        font_path (str): 字体文件路径。
        font_size (int): 字体大小。

    Returns:
        numpy.ndarray: 绘制了文本的 OpenCV 图像 (BGR 格式)。
    """
    try:
        if not os.path.exists(font_path):
            # 字体文件不存在，使用 OpenCV 默认字体绘制英文错误提示
            print(f"警告: 字体文件未找到 '{font_path}'，将使用默认字体显示错误提示。")
            cv2.putText(img_np, "Font Missing!", (pos[0], pos[1] + font_size // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1)
            return img_np

        # 加载字体
        font = ImageFont.truetype(font_path, font_size)
        # 将 OpenCV BGR 图像转换为 PIL RGB 图像
        img_pil = Image.fromarray(cv2.cvtColor(img_np, cv2.COLOR_BGR2RGB))
        # 创建绘制对象
        draw = ImageDraw.Draw(img_pil)
        # 在指定位置绘制文本
        draw.text(pos, text, font=font, fill=color_rgb)
        # 将 PIL RGB 图像转换回 OpenCV BGR 图像
        img_cv2 = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)
        return img_cv2
    except IOError:
        # 字体加载失败，使用 OpenCV 默认字体绘制英文错误提示
        print(f"警告: 无法加载字体 {font_path}。中文可能无法显示。将使用默认字体显示错误提示。")
        cv2.putText(img_np, "Font Load Error!", (pos[0], pos[1] + font_size // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1)
        return img_np
    except Exception as e:
        # 其他绘制错误
        print(f"绘制文本时发生错误: {e}")
        cv2.putText(img_np, "Draw Error!", (pos[0], pos[1] + font_size // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1)
        return img_np