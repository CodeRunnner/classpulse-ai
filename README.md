# ClassPulse AI

ClassPulse AI is a classroom state sensing and smart attendance assistant. It combines face detection, multi-object tracking, face recognition, fatigue signal detection, student management, offline video analysis, realtime camera monitoring, and HTML report generation.

This repository contains the source code only. Runtime outputs, student avatars, local databases, face feature caches, processed videos, model weights, training visualizations, and local dependency folders are intentionally excluded from version control.

## Features

- Student profile management with avatar-based registration.
- Offline classroom video analysis with annotated output video and HTML report generation.
- Realtime camera monitoring through HTTP frame submission.
- Face detection, DeepSORT tracking, MTCNN/FaceNet identity matching, and YOLO-based fatigue signal detection.
- SQLite-backed student metadata storage for local development.

## Architecture

- Backend: Python, Flask, OpenCV, PyTorch, Ultralytics YOLO, DeepSORT, FaceNet/MTCNN.
- Frontend: React, Material UI, Axios.
- Storage: SQLite for metadata, filesystem for runtime uploads and generated reports.

## Repository Hygiene

The following data is not included and should not be committed:

- `api_outputs/`
- `student_data.db`
- `simple_identity_db.pkl`
- model weights such as `*.pt`
- generated videos such as `*.mp4`
- `yolo-face/results/`
- `node_modules/` and other local caches

Prepare your own local demo data before running the system.

## Setup

Install Python dependencies in your preferred virtual environment:

```bash
pip install -r requirements.txt
```

Install frontend dependencies:

```bash
cd client
npm install
```

Run the backend:

```bash
python run.py
```

Run the frontend:

```bash
cd client
npm start
```

Default local endpoints:

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:5001`

## Notes

The original project used private classroom/student test data during development. That data has been removed from this repository. If you publish demos or screenshots, use consented or synthetic data.
