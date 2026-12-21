# -*- coding: utf-8 -*-
"""Web 工作台的 SQLite 状态库。

数据库只保存元数据、任务状态、参数和结果摘要；原始 CSV、图片和大型
PSD/RMS 数组仍保存在文件系统中。
"""
import json
import os
import sqlite3
from datetime import datetime


DB_PATH = os.environ.get(
    "VIBRO_STATE_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "state.db"),
)


def configure(path):
    """设置数据库路径并在首次使用时建表。"""
    global DB_PATH
    DB_PATH = os.path.abspath(path)
    init_db()


def _now():
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _dumps(value):
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), default=_json_default
    )


def _loads(value, fallback=None):
    if not value:
        return {} if fallback is None else fallback
    try:
        return json.loads(value)
    except Exception:
        return {} if fallback is None else fallback


def _connect():
    directory = os.path.dirname(DB_PATH)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    """创建数据库文件和全部基础表。"""
    connection = _connect()
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS datasets (
                ref TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                name TEXT NOT NULL,
                relative_path TEXT,
                display_path TEXT,
                size INTEGER,
                fs REAL,
                channel_count INTEGER,
                available INTEGER NOT NULL DEFAULT 1,
                last_seen_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS param_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                algorithm_id TEXT NOT NULL,
                name TEXT NOT NULL,
                params_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(algorithm_id, name)
            );

            CREATE TABLE IF NOT EXISTS analysis_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                algorithm_id TEXT,
                dataset_ref TEXT,
                signal_label TEXT,
                signal_json TEXT,
                params_json TEXT,
                status TEXT NOT NULL,
                duration_ms REAL,
                summary_json TEXT,
                result_path TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                finished_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_analysis_runs_kind_created
                ON analysis_runs(kind, created_at DESC);

            CREATE TABLE IF NOT EXISTS batch_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                status TEXT NOT NULL,
                total_files INTEGER NOT NULL DEFAULT 0,
                completed_files INTEGER NOT NULL DEFAULT 0,
                failed_files INTEGER NOT NULL DEFAULT 0,
                params_json TEXT,
                summary_json TEXT,
                result_path TEXT,
                duration_ms REAL,
                error_message TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT
            );

            CREATE TABLE IF NOT EXISTS batch_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL REFERENCES batch_jobs(id) ON DELETE CASCADE,
                item_index INTEGER NOT NULL,
                dataset_ref TEXT NOT NULL,
                display_path TEXT,
                label TEXT,
                status TEXT NOT NULL,
                metrics_json TEXT,
                error_message TEXT,
                duration_ms REAL,
                updated_at TEXT NOT NULL,
                UNIQUE(job_id, item_index)
            );
            CREATE INDEX IF NOT EXISTS idx_batch_items_job
                ON batch_items(job_id, item_index);

            CREATE TABLE IF NOT EXISTS result_cache (
                cache_key TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                params_json TEXT,
                result_path TEXT NOT NULL,
                payload_size INTEGER,
                created_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL
            );
        """)
        connection.commit()
    finally:
        connection.close()


def sync_datasets(items):
    """同步数据源清单；不删除暂时不可用的历史记录。"""
    now = _now()
    connection = _connect()
    try:
        for item in items:
            connection.execute("""
                INSERT INTO datasets (
                    ref, source_id, name, relative_path, display_path,
                    size, available, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(ref) DO UPDATE SET
                    source_id=excluded.source_id,
                    name=excluded.name,
                    relative_path=excluded.relative_path,
                    display_path=excluded.display_path,
                    size=excluded.size,
                    available=1,
                    last_seen_at=excluded.last_seen_at
            """, (
                item.get("path", ""),
                item.get("source", "local"),
                item.get("name", ""),
                item.get("relative_path", ""),
                item.get("display_path", item.get("path", "")),
                int(item.get("size") or 0),
                now,
            ))
        connection.commit()
    finally:
        connection.close()


def list_param_presets(algorithm_id=None):
    connection = _connect()
    try:
        if algorithm_id:
            rows = connection.execute(
                "SELECT * FROM param_presets WHERE algorithm_id = ? ORDER BY name",
                (algorithm_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM param_presets ORDER BY algorithm_id, name"
            ).fetchall()
        return [{
            "id": row["id"],
            "algorithm_id": row["algorithm_id"],
            "name": row["name"],
            "params": _loads(row["params_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        } for row in rows]
    finally:
        connection.close()


def save_param_preset(algorithm_id, name, params):
    now = _now()
    connection = _connect()
    try:
        connection.execute("""
            INSERT INTO param_presets (
                algorithm_id, name, params_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(algorithm_id, name) DO UPDATE SET
                params_json=excluded.params_json,
                updated_at=excluded.updated_at
        """, (algorithm_id, name, _dumps(params), now, now))
        connection.commit()
        row = connection.execute(
            "SELECT * FROM param_presets WHERE algorithm_id=? AND name=?",
            (algorithm_id, name),
        ).fetchone()
        return {
            "id": row["id"],
            "algorithm_id": row["algorithm_id"],
            "name": row["name"],
            "params": _loads(row["params_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        connection.close()


def delete_param_preset(preset_id):
    connection = _connect()
    try:
        cursor = connection.execute(
            "DELETE FROM param_presets WHERE id = ?", (int(preset_id),)
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def create_analysis_run(kind, algorithm_id=None, dataset_ref=None, signal=None,
                        params=None):
    connection = _connect()
    try:
        cursor = connection.execute("""
            INSERT INTO analysis_runs (
                kind, algorithm_id, dataset_ref, signal_json, params_json,
                status, created_at
            ) VALUES (?, ?, ?, ?, ?, 'running', ?)
        """, (
            kind, algorithm_id, dataset_ref, _dumps(signal or {}),
            _dumps(params or {}), _now(),
        ))
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


def finish_analysis_run(run_id, status, duration_ms=None, summary=None,
                        result_path=None, error_message=None, signal_label=None):
    connection = _connect()
    try:
        connection.execute("""
            UPDATE analysis_runs SET
                status=?, duration_ms=?, summary_json=?, result_path=?,
                error_message=?, signal_label=?, finished_at=?
            WHERE id=?
        """, (
            status, duration_ms, _dumps(summary or {}), result_path,
            error_message, signal_label, _now(), int(run_id),
        ))
        connection.commit()
    finally:
        connection.close()


def _run_to_dict(row):
    signal = _loads(row["signal_json"])
    params = _loads(row["params_json"])
    summary = _loads(row["summary_json"])
    return {
        "id": row["id"],
        "kind": row["kind"],
        "algorithm_id": row["algorithm_id"],
        "dataset_ref": row["dataset_ref"],
        "signal_label": row["signal_label"],
        "signal": signal,
        "params": params,
        "status": row["status"],
        "duration_ms": row["duration_ms"],
        "summary": summary,
        "result_path": row["result_path"],
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "finished_at": row["finished_at"],
    }


def list_analysis_runs(kind=None, limit=50):
    limit = max(1, min(int(limit), 500))
    connection = _connect()
    try:
        if kind:
            rows = connection.execute("""
                SELECT * FROM analysis_runs
                WHERE kind = ? ORDER BY id DESC LIMIT ?
            """, (kind, limit)).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM analysis_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_run_to_dict(row) for row in rows]
    finally:
        connection.close()


def delete_analysis_run(run_id):
    connection = _connect()
    try:
        cursor = connection.execute(
            "DELETE FROM analysis_runs WHERE id = ?", (int(run_id),)
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def create_batch_job(items, params, name=None):
    now = _now()
    connection = _connect()
    try:
        cursor = connection.execute("""
            INSERT INTO batch_jobs (
                name, status, total_files, params_json, created_at
            ) VALUES (?, 'queued', ?, ?, ?)
        """, (name or "批量对比", len(items), _dumps(params or {}), now))
        job_id = cursor.lastrowid
        for index, item in enumerate(items):
            connection.execute("""
                INSERT INTO batch_items (
                    job_id, item_index, dataset_ref, display_path, label,
                    status, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'queued', ?)
            """, (
                job_id, index, item.get("path", ""),
                item.get("display_path") or item.get("path", ""),
                item.get("label", "未标注"), now,
            ))
        connection.commit()
        return job_id
    finally:
        connection.close()


def update_batch_job(job_id, status=None, completed_files=None, failed_files=None,
                     summary=None, result_path=None, duration_ms=None,
                     error_message=None, started=False, finished=False):
    fields = []
    values = []
    if status is not None:
        fields.append("status=?")
        values.append(status)
    if completed_files is not None:
        fields.append("completed_files=?")
        values.append(int(completed_files))
    if failed_files is not None:
        fields.append("failed_files=?")
        values.append(int(failed_files))
    if summary is not None:
        fields.append("summary_json=?")
        values.append(_dumps(summary))
    if result_path is not None:
        fields.append("result_path=?")
        values.append(result_path)
    if duration_ms is not None:
        fields.append("duration_ms=?")
        values.append(float(duration_ms))
    if error_message is not None:
        fields.append("error_message=?")
        values.append(error_message)
    if started:
        fields.append("started_at=?")
        values.append(_now())
    if finished:
        fields.append("finished_at=?")
        values.append(_now())
    if not fields:
        return
    values.append(int(job_id))
    connection = _connect()
    try:
        connection.execute(
            "UPDATE batch_jobs SET %s WHERE id=?" % ", ".join(fields), values
        )
        connection.commit()
    finally:
        connection.close()


def update_batch_item(job_id, item_index, status, metrics=None,
                      error_message=None, duration_ms=None):
    connection = _connect()
    try:
        connection.execute("""
            UPDATE batch_items SET
                status=?, metrics_json=?, error_message=?, duration_ms=?,
                updated_at=?
            WHERE job_id=? AND item_index=?
        """, (
            status, _dumps(metrics or {}), error_message, duration_ms, _now(),
            int(job_id), int(item_index),
        ))
        connection.commit()
    finally:
        connection.close()


def list_batch_jobs(limit=30):
    limit = max(1, min(int(limit), 200))
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM batch_jobs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [{
            "id": row["id"],
            "name": row["name"],
            "status": row["status"],
            "total_files": row["total_files"],
            "completed_files": row["completed_files"],
            "failed_files": row["failed_files"],
            "params": _loads(row["params_json"]),
            "summary": _loads(row["summary_json"]),
            "result_path": row["result_path"],
            "duration_ms": row["duration_ms"],
            "error_message": row["error_message"],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        } for row in rows]
    finally:
        connection.close()


def get_batch_job(job_id):
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM batch_jobs WHERE id = ?", (int(job_id),)
        ).fetchone()
        if row is None:
            return None
        items = connection.execute("""
            SELECT * FROM batch_items WHERE job_id = ? ORDER BY item_index
        """, (int(job_id),)).fetchall()
        result = {
            "id": row["id"],
            "name": row["name"],
            "status": row["status"],
            "total_files": row["total_files"],
            "completed_files": row["completed_files"],
            "failed_files": row["failed_files"],
            "params": _loads(row["params_json"]),
            "summary": _loads(row["summary_json"]),
            "result_path": row["result_path"],
            "duration_ms": row["duration_ms"],
            "error_message": row["error_message"],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "items": [{
                "index": item["item_index"],
                "dataset_ref": item["dataset_ref"],
                "display_path": item["display_path"],
                "label": item["label"],
                "status": item["status"],
                "metrics": _loads(item["metrics_json"]),
                "error_message": item["error_message"],
                "duration_ms": item["duration_ms"],
                "updated_at": item["updated_at"],
            } for item in items],
        }
        return result
    finally:
        connection.close()


def mark_interrupted_jobs():
    """服务启动时标记上次进程异常中断的批量任务。"""
    now = _now()
    connection = _connect()
    try:
        connection.execute("""
            UPDATE batch_jobs SET
                status='failed',
                error_message='服务重启，任务未完成',
                finished_at=?
            WHERE status IN ('queued', 'running')
        """, (now,))
        connection.execute("""
            UPDATE batch_items SET
                status='failed',
                error_message='服务重启，任务未完成',
                updated_at=?
            WHERE status IN ('queued', 'running')
        """, (now,))
        connection.commit()
    finally:
        connection.close()


def get_result_cache(cache_key):
    """获取有效的结果缓存记录。"""
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM result_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        if row is None:
            return None
        if not os.path.isfile(row["result_path"]):
            connection.execute(
                "DELETE FROM result_cache WHERE cache_key = ?", (cache_key,)
            )
            connection.commit()
            return None
        connection.execute(
            "UPDATE result_cache SET last_used_at = ? WHERE cache_key = ?",
            (_now(), cache_key),
        )
        connection.commit()
        return {
            "cache_key": row["cache_key"],
            "kind": row["kind"],
            "params": _loads(row["params_json"]),
            "result_path": row["result_path"],
            "payload_size": row["payload_size"],
            "created_at": row["created_at"],
            "last_used_at": _now(),
        }
    finally:
        connection.close()


def put_result_cache(cache_key, kind, params, result_path, payload_size=None):
    now = _now()
    connection = _connect()
    try:
        connection.execute("""
            INSERT INTO result_cache (
                cache_key, kind, params_json, result_path, payload_size,
                created_at, last_used_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                kind=excluded.kind,
                params_json=excluded.params_json,
                result_path=excluded.result_path,
                payload_size=excluded.payload_size,
                last_used_at=excluded.last_used_at
        """, (
            cache_key, kind, _dumps(params), result_path,
            int(payload_size) if payload_size is not None else None,
            now, now,
        ))
        connection.commit()
    finally:
        connection.close()


def status():
    init_db()
    connection = _connect()
    try:
        counts = {}
        for table in (
            "datasets", "param_presets", "analysis_runs",
            "batch_jobs", "batch_items", "result_cache",
        ):
            counts[table] = connection.execute(
                "SELECT COUNT(*) AS n FROM %s" % table
            ).fetchone()["n"]
        return {"path": DB_PATH, "tables": counts}
    finally:
        connection.close()


def health():
    """轻量数据库探针，返回数据库大小和结果缓存占用。"""
    init_db()
    connection = _connect()
    try:
        connection.execute("SELECT 1").fetchone()
        cache_entries = 0
        cache_bytes = 0
        try:
            row = connection.execute("""
                SELECT COUNT(*) AS entries,
                       COALESCE(SUM(payload_size), 0) AS bytes
                FROM result_cache
            """).fetchone()
            cache_entries = int(row["entries"])
            cache_bytes = int(row["bytes"])
        except sqlite3.Error:
            pass
        return {
            "ok": True,
            "size_bytes": os.path.getsize(DB_PATH) if os.path.isfile(DB_PATH) else 0,
            "result_cache_entries": cache_entries,
            "result_cache_bytes": cache_bytes,
        }
    finally:
        connection.close()
