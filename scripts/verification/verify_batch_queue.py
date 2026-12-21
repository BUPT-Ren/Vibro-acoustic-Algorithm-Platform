# -*- coding: utf-8 -*-
"""用隔离数据库验证后台批处理、结果缓存与服务重启恢复。"""
import csv
import math
import os
import sys
import tempfile


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
for _path in (REPO_ROOT, WEBAPP_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import batch_service  # noqa: E402
import state_db  # noqa: E402


def _write_test_csv(path, fs=2048.0, count=4096):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Sampling", str(fs), "Save start time", "test"])
        writer.writerow(["ax+b", "AIN1"])
        writer.writerow(["Time(s)", "dev1/AIN1"])
        for index in range(count):
            t = index / fs
            value = 0.2 * math.sin(2.0 * math.pi * 50.0 * t)
            writer.writerow([t, value])


def main():
    with tempfile.TemporaryDirectory(prefix="vibro_batch_queue_") as temp_dir:
        database = os.path.join(temp_dir, "state.db")
        output_dir = os.path.join(temp_dir, "outputs")
        os.environ["VIBRO_STATE_DB"] = database
        os.environ["VIBRO_DATA_SOURCES_FILE"] = os.path.join(
            temp_dir, "data_sources.json"
        )

        # server 导入时会按环境变量配置当前进程和 spawn 子进程的数据库路径。
        import server  # noqa: E402

        for name in ("leak.csv", "noise.csv"):
            _write_test_csv(os.path.join(temp_dir, name))

        interrupted_id = state_db.create_batch_job(
            [{"path": "old.csv", "label": "底噪"}],
            {"segment_s": 0.25},
            "服务重启恢复测试",
        )
        state_db.update_batch_job(interrupted_id, status="running", started=True)

        manager = batch_service.BatchManager(
            build_payload_fn=server._build_batch_payload_from_results,
            resolve_fn=lambda ref: os.path.join(temp_dir, ref),
            display_fn=lambda ref: "temp/" + ref,
            output_dir=output_dir,
            max_workers=2,
        )
        try:
            interrupted = state_db.get_batch_job(interrupted_id)
            assert interrupted["status"] == "failed"
            assert "服务重启" in interrupted["error_message"]

            items = [
                {"path": "leak.csv", "label": "泄漏"},
                {"path": "noise.csv", "label": "底噪"},
            ]
            params = {
                "psd_method": "welch",
                "window": "hann",
                "nperseg": 256,
                "aggregate": "mean",
                "segment_s": 0.25,
                "decimate_fs": 1024,
                "burst_strategy": "none",
            }

            job_id = manager.submit(items, params, "后台队列验证")
            job = manager.wait(job_id, timeout=60)
            assert job["status"] == "completed", job
            _job, payload = manager.get_result(job_id)
            assert payload and len(payload["rows"]) == 2
            assert payload["cache_hit"] is False

            cached_job_id = manager.submit(items, params, "缓存命中验证")
            cached_job = manager.wait(cached_job_id, timeout=5)
            assert cached_job["status"] == "completed"
            assert cached_job["summary"]["cache_hit"] is True
            _job, cached_payload = manager.get_result(cached_job_id)
            assert cached_payload["cache_hit"] is True
            assert cached_job_id not in manager._events

            counts = state_db.status()["tables"]
            assert counts["result_cache"] == 1
            print(
                "后台批处理验证通过：",
                {
                    "files": len(payload["rows"]),
                    "workers": manager.max_workers,
                    "cache_hit": cached_payload["cache_hit"],
                    "result_cache": counts["result_cache"],
                },
            )
        finally:
            manager.shutdown()


if __name__ == "__main__":
    main()
