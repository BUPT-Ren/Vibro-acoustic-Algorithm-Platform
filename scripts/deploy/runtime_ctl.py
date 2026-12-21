# -*- coding: utf-8 -*-
"""Web 服务运行控制：后台启动、停止、状态、备份与恢复。

该脚本只使用 Python 标准库，可在 Windows、Linux 和容器内运行。
备份采用 SQLite 在线备份 API，不会直接复制正在写入的数据库主文件。
"""
import argparse
import datetime
import errno
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile


try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
BACKUP_FORMAT_VERSION = 1


def _load_dotenv():
    """读取项目根目录 .env；已有环境变量优先。"""
    path = os.path.join(REPO_ROOT, ".env")
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def _absolute(path):
    return os.path.abspath(os.path.expandvars(os.path.expanduser(str(path))))


def _runtime_paths(args=None):
    """解析数据库、上传、输出和进程文件的默认路径。"""
    db = (
        getattr(args, "db", None) if args is not None else None
    ) or os.environ.get("VIBRO_STATE_DB") or os.path.join(
        WEBAPP_ROOT, "data", "state.db"
    )
    uploads = (
        getattr(args, "uploads", None) if args is not None else None
    ) or os.environ.get("VIBRO_UPLOAD_DIR") or os.path.join(
        WEBAPP_ROOT, "uploads"
    )
    outputs = (
        getattr(args, "outputs", None) if args is not None else None
    ) or os.environ.get("VIBRO_OUTPUT_DIR") or os.path.join(
        WEBAPP_ROOT, "outputs"
    )
    run_dir = (
        getattr(args, "run_dir", None) if args is not None else None
    ) or os.environ.get("VIBRO_RUN_DIR") or os.path.join(
        WEBAPP_ROOT, "data", "run"
    )
    return {
        "db": _absolute(db),
        "uploads": _absolute(uploads),
        "outputs": _absolute(outputs),
        "run_dir": _absolute(run_dir),
    }


def _bind_config(args=None):
    host = (
        getattr(args, "host", None) if args is not None else None
    ) or os.environ.get("VIBRO_HOST") or "127.0.0.1"
    port_raw = (
        getattr(args, "port", None) if args is not None else None
    ) or os.environ.get("VIBRO_PORT") or 8000
    try:
        port = int(port_raw)
    except (TypeError, ValueError):
        raise ValueError("端口必须是整数：%r" % port_raw)
    if port < 1 or port > 65535:
        raise ValueError("端口必须在 1–65535 之间")
    return str(host).strip() or "127.0.0.1", port


def _connect_host(host):
    if host in ("0.0.0.0", "*"):
        return "127.0.0.1"
    if host in ("::", "[::]"):
        return "::1"
    return host


def _health_url(host, port):
    connect_host = _connect_host(host)
    if ":" in connect_host and not connect_host.startswith("["):
        connect_host = "[" + connect_host + "]"
    return "http://%s:%d/api/health" % (connect_host, port)


def _fetch_health(host, port, timeout=3.0):
    url = _health_url(host, port)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return int(response.status), payload
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = {"ok": False, "error": "HTTP %d" % exc.code}
        return int(exc.code), payload


def _wait_for_health(host, port, timeout, process=None):
    deadline = time.time() + max(0.5, float(timeout))
    last_error = "尚未收到健康检查响应"
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(
                "服务进程提前退出，退出码 %r" % process.returncode
            )
        try:
            status, payload = _fetch_health(host, port, timeout=2.0)
            if status == 200 and payload.get("ok"):
                return payload
            last_error = "健康检查返回 HTTP %d：%s" % (
                status, payload.get("status") or payload.get("error") or ""
            )
        except Exception as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError("等待服务就绪超时：%s" % last_error)


def _pid_path(run_dir):
    return os.path.join(run_dir, "web.pid")


def _meta_path(run_dir):
    return os.path.join(run_dir, "web.meta.json")


def _read_pid(run_dir):
    path = _pid_path(run_dir)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return None


def _pid_alive(pid):
    if not pid or int(pid) <= 0:
        return False
    pid = int(pid)
    if os.name == "nt":
        import ctypes
        process_query_limited_information = 0x1000
        still_active = 259
        handle = ctypes.windll.kernel32.OpenProcess(
            process_query_limited_information, False, pid
        )
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(
            handle, ctypes.byref(code)
        )
        ctypes.windll.kernel32.CloseHandle(handle)
        return bool(ok) and int(code.value) == still_active
    try:
        os.kill(pid, 0)
        return True
    except OSError as exc:
        return exc.errno == errno.EPERM


def _write_pid(run_dir, pid, host, port, log_path):
    os.makedirs(run_dir, exist_ok=True)
    with open(_pid_path(run_dir), "w", encoding="utf-8") as fh:
        fh.write(str(int(pid)))
    meta = {
        "pid": int(pid),
        "host": host,
        "port": int(port),
        "log_path": log_path,
        "started_at": datetime.datetime.utcnow().isoformat() + "Z",
    }
    with open(_meta_path(run_dir), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)


def _remove_pid(run_dir):
    for path in (_pid_path(run_dir), _meta_path(run_dir)):
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


def _tail(path, max_lines=30):
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
        return "".join(lines[-int(max_lines):])
    except OSError:
        return ""


def start_service(host=None, port=None, run_dir=None, wait_seconds=30.0):
    """以脱离当前终端的方式启动 Web 服务，并等待健康检查通过。"""
    args = argparse.Namespace(host=host, port=port, run_dir=run_dir)
    paths = _runtime_paths(args)
    host, port = _bind_config(args)
    pid = _read_pid(paths["run_dir"])
    if pid and _pid_alive(pid):
        try:
            status, payload = _fetch_health(host, port, timeout=3.0)
        except Exception as exc:
            raise RuntimeError("进程 %d 已存在但健康检查失败：%s" % (pid, exc))
        if status == 200 and payload.get("ok"):
            return {
                "ok": True,
                "already_running": True,
                "pid": pid,
                "url": _health_url(host, port)[:-len("/api/health")],
                "health": payload,
            }
        raise RuntimeError("进程 %d 已存在但服务状态异常" % pid)
    _remove_pid(paths["run_dir"])

    os.makedirs(paths["run_dir"], exist_ok=True)
    log_path = os.path.join(paths["run_dir"], "web.log")
    server_script = os.path.join(WEBAPP_ROOT, "server.py")
    env = os.environ.copy()
    env["VIBRO_HOST"] = host
    env["VIBRO_PORT"] = str(port)
    env["PYTHONUNBUFFERED"] = "1"
    popen_kwargs = {
        "cwd": REPO_ROOT,
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": None,
        "stderr": subprocess.STDOUT,
        "close_fds": True,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    log_handle = open(log_path, "ab")
    try:
        popen_kwargs["stdout"] = log_handle
        proc = subprocess.Popen(
            [sys.executable, server_script],
            **popen_kwargs
        )
    finally:
        log_handle.close()
    _write_pid(paths["run_dir"], proc.pid, host, port, log_path)

    try:
        health = _wait_for_health(host, port, wait_seconds, process=proc)
    except Exception:
        if proc.poll() is None:
            try:
                stop_service(paths["run_dir"], timeout=10.0)
            except Exception:
                pass
        _remove_pid(paths["run_dir"])
        tail = _tail(log_path)
        raise RuntimeError(
            "服务启动失败或未通过健康检查。\n日志末尾：\n%s" % tail
        )
    return {
        "ok": True,
        "already_running": False,
        "pid": proc.pid,
        "url": _health_url(host, port)[:-len("/api/health")],
        "log_path": log_path,
        "health": health,
    }


def stop_service(run_dir=None, timeout=30.0):
    """停止运行控制脚本启动的服务。Windows 使用进程树终止，POSIX 优先 SIGTERM。"""
    paths = _runtime_paths(argparse.Namespace(run_dir=run_dir))
    pid = _read_pid(paths["run_dir"])
    if not pid:
        return {"ok": True, "running": False, "message": "未找到运行中的服务"}
    if not _pid_alive(pid):
        _remove_pid(paths["run_dir"])
        return {"ok": True, "running": False, "message": "已清理过期 PID 文件"}

    graceful = False
    if os.name == "nt":
        subprocess.call(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
            graceful = True
        except OSError:
            pass

    deadline = time.time() + max(0.5, float(timeout))
    while time.time() < deadline and _pid_alive(pid):
        time.sleep(0.2)
    if _pid_alive(pid) and os.name != "nt":
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        graceful = False
        time.sleep(0.5)
    still_alive = _pid_alive(pid)
    if still_alive:
        raise RuntimeError("无法停止进程 %d" % pid)
    _remove_pid(paths["run_dir"])
    return {
        "ok": True,
        "running": False,
        "pid": pid,
        "graceful": graceful,
        "message": "服务已停止",
    }


def status_service(host=None, port=None, run_dir=None):
    """返回进程 PID、健康接口和服务是否正常。"""
    args = argparse.Namespace(host=host, port=port, run_dir=run_dir)
    paths = _runtime_paths(args)
    host, port = _bind_config(args)
    pid = _read_pid(paths["run_dir"])
    process_running = bool(pid and _pid_alive(pid))
    health = None
    error = None
    try:
        status, health = _fetch_health(host, port, timeout=3.0)
        if status != 200:
            error = "健康检查返回 HTTP %d" % status
    except Exception as exc:
        error = str(exc)
    healthy = bool(
        health and health.get("ok") and not error
    )
    return {
        "ok": healthy,
        "process_running": process_running,
        "pid": pid if process_running else None,
        "url": _health_url(host, port)[:-len("/api/health")],
        "health": health,
        "error": error,
    }


def _count_files(root):
    total = 0
    if not os.path.isdir(root):
        return total
    for _dirpath, _dirnames, filenames in os.walk(root):
        total += len(filenames)
    return total


def _copy_dir_contents(source, destination):
    os.makedirs(destination, exist_ok=True)
    if not os.path.isdir(source):
        return 0
    copied = 0
    with os.scandir(source) as entries:
        for entry in entries:
            target = os.path.join(destination, entry.name)
            if entry.is_dir(follow_symlinks=False):
                shutil.copytree(entry.path, target, symlinks=True)
                copied += _count_files(entry.path)
            elif entry.is_file(follow_symlinks=False):
                shutil.copy2(entry.path, target)
                copied += 1
    return copied


def _sqlite_backup(source, destination):
    if not os.path.isfile(source):
        raise RuntimeError("数据库文件不存在：%s" % source)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    source_conn = sqlite3.connect(source, timeout=30.0)
    target_conn = sqlite3.connect(destination)
    try:
        source_conn.backup(target_conn)
        target_conn.commit()
        result = target_conn.execute("PRAGMA quick_check").fetchone()
        if not result or str(result[0]).lower() != "ok":
            raise RuntimeError("数据库备份完整性检查失败：%r" % (result,))
    finally:
        target_conn.close()
        source_conn.close()


def backup_runtime(db=None, uploads=None, outputs=None, destination=None):
    """备份 SQLite、上传目录和输出目录，生成可恢复的 ZIP 压缩包。"""
    paths = _runtime_paths(argparse.Namespace(
        db=db, uploads=uploads, outputs=outputs
    ))
    destination = _absolute(destination or os.path.join(REPO_ROOT, "backups"))
    os.makedirs(destination, exist_ok=True)
    created_at = datetime.datetime.utcnow()
    stamp = created_at.strftime("%Y%m%d_%H%M%S")
    archive = os.path.join(
        destination, "vibroacoustic_runtime_%s.zip" % stamp
    )
    if os.path.exists(archive):
        archive = os.path.join(
            destination, "vibroacoustic_runtime_%s_%s.zip" % (
                stamp, created_at.strftime("%f")
            )
        )
    temp_archive = archive + ".partial"

    with tempfile.TemporaryDirectory(prefix="vibro_backup_") as temp_dir:
        staging = os.path.join(temp_dir, "runtime")
        os.makedirs(staging)
        db_copy = os.path.join(staging, "state.db")
        _sqlite_backup(paths["db"], db_copy)
        upload_files = _copy_dir_contents(
            paths["uploads"], os.path.join(staging, "uploads")
        )
        output_files = _copy_dir_contents(
            paths["outputs"], os.path.join(staging, "outputs")
        )
        manifest = {
            "format_version": BACKUP_FORMAT_VERSION,
            "created_at": created_at.isoformat() + "Z",
            "database": "state.db",
            "uploads_dir": "uploads",
            "outputs_dir": "outputs",
            "upload_files": upload_files,
            "output_files": output_files,
            "database_bytes": os.path.getsize(db_copy),
        }
        with open(
            os.path.join(staging, "manifest.json"), "w", encoding="utf-8"
        ) as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
        try:
            with zipfile.ZipFile(
                temp_archive, "w", zipfile.ZIP_DEFLATED, allowZip64=True
            ) as zf:
                for dirpath, dirnames, filenames in os.walk(staging):
                    rel_dir = os.path.relpath(dirpath, staging).replace("\\", "/")
                    if rel_dir != ".":
                        zf.write(dirpath, rel_dir.rstrip("/") + "/")
                    for filename in filenames:
                        full = os.path.join(dirpath, filename)
                        rel = os.path.relpath(full, staging).replace("\\", "/")
                        zf.write(full, rel)
            os.replace(temp_archive, archive)
        finally:
            if os.path.isfile(temp_archive):
                os.remove(temp_archive)
    return {
        "ok": True,
        "archive": archive,
        "size_bytes": os.path.getsize(archive),
        "manifest": manifest,
    }


def _safe_extract(archive, destination):
    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.infolist():
            name = member.filename.replace("\\", "/")
            parts = [part for part in name.split("/") if part not in ("", ".")]
            if name.startswith("/") or any(part == ".." for part in parts):
                raise RuntimeError("备份包包含非法路径：%s" % member.filename)
            if parts and ":" in parts[0]:
                raise RuntimeError("备份包包含非法盘符：%s" % member.filename)
        zf.extractall(destination)


def _validate_database(path):
    connection = sqlite3.connect(path)
    try:
        result = connection.execute("PRAGMA quick_check").fetchone()
        if not result or str(result[0]).lower() != "ok":
            raise RuntimeError("恢复前数据库完整性检查失败：%r" % (result,))
    finally:
        connection.close()


def _copy_tree_or_empty(source, destination):
    os.makedirs(destination, exist_ok=True)
    if not os.path.isdir(source):
        return
    with os.scandir(source) as entries:
        for entry in entries:
            target = os.path.join(destination, entry.name)
            if entry.is_dir(follow_symlinks=False):
                shutil.copytree(entry.path, target, symlinks=True)
            elif entry.is_file(follow_symlinks=False):
                shutil.copy2(entry.path, target)


def restore_runtime(archive, db=None, uploads=None, outputs=None,
                    run_dir=None, force=False):
    """从 ZIP 备份恢复数据库和结果目录，覆盖前保留当前运行数据。"""
    archive = _absolute(archive)
    if not os.path.isfile(archive):
        raise RuntimeError("备份文件不存在：%s" % archive)
    paths = _runtime_paths(argparse.Namespace(
        db=db, uploads=uploads, outputs=outputs, run_dir=run_dir
    ))
    pid = _read_pid(paths["run_dir"])
    if pid and _pid_alive(pid):
        raise RuntimeError(
            "服务进程 %d 正在运行，请先停止服务再恢复备份" % pid
        )

    targets = [paths["db"], paths["uploads"], paths["outputs"]]
    existing = [path for path in targets if os.path.exists(path)]
    if existing and not force:
        raise RuntimeError(
            "目标位置已有运行数据，请确认后追加 --force 再恢复"
        )

    with tempfile.TemporaryDirectory(prefix="vibro_restore_") as temp_dir:
        _safe_extract(archive, temp_dir)
        manifest_path = os.path.join(temp_dir, "manifest.json")
        if not os.path.isfile(manifest_path):
            raise RuntimeError("备份包缺少 manifest.json")
        with open(manifest_path, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        if int(manifest.get("format_version") or 0) != BACKUP_FORMAT_VERSION:
            raise RuntimeError("不支持的备份格式版本：%r" % manifest.get("format_version"))
        staged_db = os.path.join(temp_dir, str(manifest.get("database") or "state.db"))
        if not os.path.isfile(staged_db):
            raise RuntimeError("备份包中缺少数据库文件")
        _validate_database(staged_db)
        staged_uploads = os.path.join(
            temp_dir, str(manifest.get("uploads_dir") or "uploads")
        )
        staged_outputs = os.path.join(
            temp_dir, str(manifest.get("outputs_dir") or "outputs")
        )

        stamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%S%fZ")
        new_paths = {
            "db": paths["db"] + ".restore_" + stamp,
            "uploads": paths["uploads"] + ".restore_" + stamp,
            "outputs": paths["outputs"] + ".restore_" + stamp,
        }
        previous = []
        try:
            for target in (paths["db"], paths["uploads"], paths["outputs"]):
                parent = os.path.dirname(target)
                if parent:
                    os.makedirs(parent, exist_ok=True)
            shutil.copy2(staged_db, new_paths["db"])
            _copy_tree_or_empty(staged_uploads, new_paths["uploads"])
            _copy_tree_or_empty(staged_outputs, new_paths["outputs"])

            for key in ("db", "uploads", "outputs"):
                target = paths[key]
                sidecars = (
                    [target, target + "-wal", target + "-shm"]
                    if key == "db" else [target]
                )
                for existing_path in sidecars:
                    if os.path.exists(existing_path):
                        old_path = existing_path + ".pre_restore_" + stamp
                        os.replace(existing_path, old_path)
                        previous.append(old_path)
            os.replace(new_paths["db"], paths["db"])
            os.replace(new_paths["uploads"], paths["uploads"])
            os.replace(new_paths["outputs"], paths["outputs"])
        finally:
            for path in new_paths.values():
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                elif os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
    return {
        "ok": True,
        "archive": archive,
        "restored": {
            "database": paths["db"],
            "uploads": paths["uploads"],
            "outputs": paths["outputs"],
        },
        "previous": previous,
    }


def _print_json(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def build_parser():
    parser = argparse.ArgumentParser(
        description="vibroacoustic Web 服务运行控制与备份恢复"
    )
    subparsers = parser.add_subparsers(dest="command")

    start = subparsers.add_parser("start", help="后台启动 Web 服务")
    start.add_argument("--host", default=None)
    start.add_argument("--port", type=int, default=None)
    start.add_argument("--run-dir", default=None)
    start.add_argument("--wait", type=float, default=30.0)

    stop = subparsers.add_parser("stop", help="停止由本脚本启动的服务")
    stop.add_argument("--timeout", type=float, default=30.0)
    stop.add_argument("--run-dir", default=None)

    status = subparsers.add_parser("status", help="检查服务健康状态")
    status.add_argument("--host", default=None)
    status.add_argument("--port", type=int, default=None)
    status.add_argument("--run-dir", default=None)

    backup = subparsers.add_parser("backup", help="备份数据库、上传和输出")
    backup.add_argument("--db", default=None)
    backup.add_argument("--uploads", default=None)
    backup.add_argument("--outputs", default=None)
    backup.add_argument("--destination", default=None)

    restore = subparsers.add_parser("restore", help="从 ZIP 备份恢复运行数据")
    restore.add_argument("--backup", required=True, dest="archive")
    restore.add_argument("--db", default=None)
    restore.add_argument("--uploads", default=None)
    restore.add_argument("--outputs", default=None)
    restore.add_argument("--run-dir", default=None)
    restore.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    _load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    try:
        if args.command == "start":
            result = start_service(
                host=args.host, port=args.port,
                run_dir=args.run_dir, wait_seconds=args.wait,
            )
        elif args.command == "stop":
            result = stop_service(args.run_dir, timeout=args.timeout)
        elif args.command == "status":
            result = status_service(
                host=args.host, port=args.port, run_dir=args.run_dir
            )
        elif args.command == "backup":
            result = backup_runtime(
                db=args.db, uploads=args.uploads,
                outputs=args.outputs, destination=args.destination,
            )
        elif args.command == "restore":
            result = restore_runtime(
                args.archive, db=args.db, uploads=args.uploads,
                outputs=args.outputs, run_dir=args.run_dir,
                force=args.force,
            )
        else:
            parser.error("未知命令：%s" % args.command)
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 1
    _print_json(result)
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
