# ClassPulse AI

ClassPulse AI 是一个课堂状态感知与智能考勤系统，用于把课堂视频或实时摄像头画面转化为可回溯、可统计的学生状态数据。

本仓库只保留源码。运行产物、学生头像、本地数据库、人脸特征缓存、处理后视频、模型权重、训练可视化图片、本地依赖目录都已排除，不应提交到 GitHub。

## 核心功能

- 学生信息录入与管理。
- 离线课堂视频分析，输出带标注视频和 HTML 报告。
- 实时摄像头监测，通过 HTTP 上传帧并返回分析结果。
- 基于 YOLO 的人脸检测与疲劳特征检测。
- 基于 DeepSORT 的多目标跨帧跟踪。
- 基于 MTCNN/FaceNet 与余弦距离的人脸身份匹配。
- 基于 SQLite 的本地学生元数据存储。

## 技术栈

- 后端：Python、Flask、OpenCV、PyTorch、Ultralytics YOLO、DeepSORT、FaceNet/MTCNN。
- 前端：React、Material UI、Axios。
- 存储：SQLite 存储元数据，文件系统存储本地运行产物。

## 隐私与数据说明

以下内容不包含在仓库中，也不要提交：

- `api_outputs/`
- `student_data.db`
- `simple_identity_db.pkl`
- `*.pt` 等模型权重
- `*.mp4` 等视频文件
- `yolo-face/results/`
- `node_modules/` 和本地缓存

如需演示，请自行准备已授权或合成的测试数据。

## 安装与运行

安装 Python 依赖：

```bash
pip install -r requirements.txt
```

安装前端依赖：

```bash
cd client
npm install
```

启动后端：

```bash
python run.py
```

启动前端：

```bash
cd client
npm start
```

默认访问地址：

- 前端：`http://localhost:3000`
- 后端 API：`http://localhost:5001`
