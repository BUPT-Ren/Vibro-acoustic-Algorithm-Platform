# -*- coding: utf-8 -*-
"""批处理工作进程入口。

工作进程只负责单文件计算，不写 SQLite；进度和状态统一由主进程更新，
避免多进程同时写数据库。
"""
import os
import sys
import time


WEBAPP_ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(WEBAPP_ROOT)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if WEBAPP_ROOT not in sys.path:
    sys.path.insert(0, WEBAPP_ROOT)


def analyze_file(task):
    """在独立进程中计算单个文件，返回与主进程兼容的结果结构。"""
    started = time.perf_counter()
    import server  # 延迟导入，确保子进程只加载算法所需模块

    row, curves, rms_item, settings = server._batch_metrics(
        task["full_path"],
        task["label"],
        task["display_path"],
        task["params"],
    )
    return {
        "index": int(task["index"]),
        "path": task["path"],
        "label": task["label"],
        "display_path": task["display_path"],
        "row": row,
        "curves": curves,
        "rms_item": rms_item,
        "settings": settings,
        "duration_ms": (time.perf_counter() - started) * 1000.0,
        "cached": False,
    }
