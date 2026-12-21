# -*- coding: utf-8 -*-
"""后台批量任务管理：多进程计算、SQLite 进度和结果缓存。"""
import hashlib
import json
import multiprocessing
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import batch_worker
import state_db


CACHE_VERSION = 1


def _json_default(value):
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if hasattr(value, "tolist"):
        try:
            return value.tolist()
        except Exception:
            pass
    return str(value)


class BatchManager(object):
    """持久化后台批处理服务。"""

    def __init__(self, build_payload_fn, resolve_fn, display_fn, output_dir,
                 max_workers=None):
        if max_workers is None:
            try:
                max_workers = int(os.environ.get("VIBRO_BATCH_WORKERS", "2"))
            except ValueError:
                max_workers = 2
        self.max_workers = max(1, min(int(max_workers), 16))
        self.build_payload_fn = build_payload_fn
        self.resolve_fn = resolve_fn
        self.display_fn = display_fn
        self.output_dir = os.path.abspath(output_dir)
        os.makedirs(self.output_dir, exist_ok=True)
        self._events = {}
        self._lock = threading.Lock()
        state_db.mark_interrupted_jobs()
        self._pool = ProcessPoolExecutor(
            max_workers=self.max_workers,
            mp_context=multiprocessing.get_context("spawn"),
        )

    def shutdown(self):
        if self._pool is not None:
            # Python 3.7 在 wait=False 时可能在解释器退出阶段提前关闭句柄。
            self._pool.shutdown(wait=True)
            self._pool = None

    def health(self):
        """返回工作进程池与活动任务状态，供部署健康检查使用。"""
        with self._lock:
            active_jobs = len(self._events)
        return {
            "ok": self._pool is not None,
            "workers": self.max_workers,
            "active_jobs": active_jobs,
        }

    def _prepare(self, items, params):
        tasks = []
        fingerprint = []
        for index, item in enumerate(items):
            ref = item.get("path")
            full_path = self.resolve_fn(ref)
            display_path = self.display_fn(ref)
            stat = os.stat(full_path)
            label = item.get("label", "未标注")
            task = {
                "index": index,
                "path": ref,
                "full_path": full_path,
                "display_path": display_path,
                "label": label,
                "params": params,
            }
            tasks.append(task)
            fingerprint.append({
                "path": ref,
                "display_path": display_path,
                "label": label,
                "size": int(stat.st_size),
                "mtime_ns": int(stat.st_mtime_ns),
            })
        payload = {
            "version": CACHE_VERSION,
            "params": params,
            "items": fingerprint,
        }
        cache_key = hashlib.sha256(
            json.dumps(
                payload, ensure_ascii=False, sort_keys=True,
                default=_json_default,
            ).encode("utf-8")
        ).hexdigest()
        return tasks, cache_key

    def submit(self, items, params, name=None):
        params = dict(params or {})
        params["channel"] = "AIN1"
        tasks, cache_key = self._prepare(items, params)
        db_items = [{
            "path": task["path"],
            "display_path": task["display_path"],
            "label": task["label"],
        } for task in tasks]
        job_id = state_db.create_batch_job(db_items, params, name or "批量对比")
        event = threading.Event()
        with self._lock:
            self._events[job_id] = event

        cached = state_db.get_result_cache(cache_key)
        if cached is not None:
            try:
                with open(cached["result_path"], "r", encoding="utf-8") as fh:
                    payload = json.load(fh)
                rows = payload.get("rows", [])
                for index, row in enumerate(rows):
                    state_db.update_batch_item(
                        job_id, index, "completed", metrics=row,
                        duration_ms=0,
                    )
                for index in range(len(rows), len(tasks)):
                    state_db.update_batch_item(
                        job_id, index, "failed",
                        error_message="缓存结果缺少该文件",
                    )
                state_db.update_batch_job(
                    job_id,
                    status="completed",
                    completed_files=len(rows),
                    failed_files=max(0, len(tasks) - len(rows)),
                    summary={
                        "labels": payload.get("labels", []),
                        "rows": len(rows),
                        "cache_hit": True,
                    },
                    result_path=cached["result_path"],
                    duration_ms=0,
                    finished=True,
                )
                event.set()
                # 缓存命中不会进入 _run_job，需在此移除等待事件避免常驻内存。
                with self._lock:
                    self._events.pop(job_id, None)
                return job_id
            except Exception:
                # 缓存损坏时退回正常计算。
                pass

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, tasks, params, cache_key, event),
            name="batch-job-%d" % job_id,
            daemon=True,
        )
        thread.start()
        return job_id

    def _write_payload(self, job_id, payload):
        result_path = os.path.join(
            self.output_dir, "batch_job_%d.json" % int(job_id)
        )
        temp_path = result_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as fh:
            json.dump(
                payload, fh, ensure_ascii=False, default=_json_default,
            )
        os.replace(temp_path, result_path)
        return result_path

    def _run_job(self, job_id, tasks, params, cache_key, event):
        started = time.perf_counter()
        completed = 0
        failed = 0
        results = []
        errors = []
        try:
            state_db.update_batch_job(
                job_id, status="running", started=True
            )
            futures = {
                self._pool.submit(batch_worker.analyze_file, task): task
                for task in tasks
            }
            for future in as_completed(futures):
                task = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    completed += 1
                    state_db.update_batch_item(
                        job_id,
                        task["index"],
                        "completed",
                        metrics=result["row"],
                        duration_ms=result.get("duration_ms"),
                    )
                except Exception as exc:
                    failed += 1
                    errors.append({
                        "path": task["path"],
                        "label": task["label"],
                        "error": str(exc),
                    })
                    state_db.update_batch_item(
                        job_id,
                        task["index"],
                        "failed",
                        error_message=str(exc),
                    )
                state_db.update_batch_job(
                    job_id,
                    status="running",
                    completed_files=completed,
                    failed_files=failed,
                )

            if not results:
                raise RuntimeError("所有文件均分析失败")
            results.sort(key=lambda item: item["index"])
            payload = self.build_payload_fn(results, params)
            payload["job_id"] = job_id
            payload["cache_hit"] = False
            payload["partial"] = failed > 0
            payload["errors"] = errors
            result_path = self._write_payload(job_id, payload)
            duration_ms = (time.perf_counter() - started) * 1000.0
            if failed == 0:
                state_db.put_result_cache(
                    cache_key,
                    "batch",
                    params,
                    result_path,
                    os.path.getsize(result_path),
                )
            state_db.update_batch_job(
                job_id,
                status="completed" if failed == 0 else "completed_with_errors",
                completed_files=completed,
                failed_files=failed,
                summary={
                    "labels": payload.get("labels", []),
                    "rows": len(payload.get("rows", [])),
                    "cache_hit": False,
                    "partial": failed > 0,
                },
                result_path=result_path,
                duration_ms=duration_ms,
                finished=True,
            )
        except Exception as exc:
            state_db.update_batch_job(
                job_id,
                status="failed",
                completed_files=completed,
                failed_files=failed,
                duration_ms=(time.perf_counter() - started) * 1000.0,
                error_message=str(exc),
                finished=True,
            )
        finally:
            event.set()
            with self._lock:
                self._events.pop(job_id, None)

    def wait(self, job_id, timeout=None):
        with self._lock:
            event = self._events.get(job_id)
        if event is not None:
            event.wait(timeout)
        # 缓存命中或已结束任务直接返回。
        return state_db.get_batch_job(job_id)

    def get_result(self, job_id):
        job = state_db.get_batch_job(job_id)
        if job is None:
            return None, None
        if job["status"] not in ("completed", "completed_with_errors"):
            return job, None
        path = job.get("result_path")
        if not path or not os.path.isfile(path):
            return job, None
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        payload["job_id"] = int(job_id)
        payload["cache_hit"] = bool(
            (job.get("summary") or {}).get("cache_hit", False)
        )
        return job, payload
