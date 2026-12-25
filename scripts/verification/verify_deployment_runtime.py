# -*- coding: utf-8 -*-
"""验证部署配置、健康检查、备份和安全恢复流程。"""
import base64
import glob
import json
import os
import sqlite3
import sys
import tempfile
import threading
from urllib import request as urlrequest
from urllib import error as urlerror


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
for _path in (REPO_ROOT, WEBAPP_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from scripts.deploy import runtime_ctl  # noqa: E402


def _request_json(url, headers=None):
    req = urlrequest.Request(url, headers=headers or {})
    with urlrequest.urlopen(req, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
        return response.status, dict(response.headers), payload


def main():
    with tempfile.TemporaryDirectory(prefix="vibro_deploy_check_") as temp_dir:
        db_path = os.path.join(temp_dir, "state.db")
        uploads = os.path.join(temp_dir, "uploads")
        outputs = os.path.join(temp_dir, "outputs")
        data_root = os.path.join(temp_dir, "data")
        run_dir = os.path.join(temp_dir, "run")
        backups = os.path.join(temp_dir, "backups")
        os.makedirs(data_root)

        os.environ["VIBRO_STATE_DB"] = db_path
        os.environ["VIBRO_UPLOAD_DIR"] = uploads
        os.environ["VIBRO_OUTPUT_DIR"] = outputs
        os.environ["VIBRO_DATA_ROOT"] = data_root
        os.environ["VIBRO_DATA_SOURCES_FILE"] = os.path.join(
            temp_dir, "data_sources.json"
        )
        os.environ["VIBRO_LOG_FORMAT"] = "json"
        os.environ["VIBRO_LOG_LEVEL"] = "WARNING"
        os.environ["VIBRO_HOST"] = "127.0.0.1"
        os.environ["VIBRO_PORT"] = "8123"
        os.environ["VIBRO_BASIC_AUTH_USER"] = "verify-user"
        os.environ["VIBRO_BASIC_AUTH_PASSWORD"] = "verify-pass"

        # server 会在导入时读取以上环境变量，避免触碰真实运行数据库。
        import server  # noqa: E402

        host, port = server._parse_bind_config([])
        assert (host, port) == ("127.0.0.1", 8123)
        assert server._parse_bind_config(["9001", "--host", "0.0.0.0"]) == (
            "0.0.0.0", 9001
        )

        httpd = server.create_server("127.0.0.1", 0)
        actual_port = int(httpd.server_address[1])
        thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            daemon=True,
        )
        thread.start()
        try:
            status, headers, health = _request_json(
                "http://127.0.0.1:%d/api/health" % actual_port
            )
            assert status == 200
            assert health["ok"] is True
            assert health["database"]["ok"] is True
            assert health["batch_workers"]["ok"] is True
            assert health["storage"]["uploads"]["writable"] is True
            assert health["storage"]["outputs"]["writable"] is True
            assert headers.get("X-Request-ID")
            assert headers.get("X-Content-Type-Options") == "nosniff"

            try:
                _request_json(
                    "http://127.0.0.1:%d/api/catalog" % actual_port
                )
                raise AssertionError("未认证请求不应通过")
            except urlerror.HTTPError as exc:
                assert exc.code == 401
                # 不再发送 WWW-Authenticate，避免浏览器反复弹原生登录框
                assert not (exc.headers.get("WWW-Authenticate") or "")

            # 未登录访问首页应返回内嵌登录表单
            login_page_req = urlrequest.Request(
                "http://127.0.0.1:%d/" % actual_port,
                headers={"Accept": "text/html"},
            )
            with urlrequest.urlopen(login_page_req, timeout=10) as response:
                page_body = response.read().decode("utf-8")
                assert response.status == 200
                assert "loginForm" in page_body
                assert "声振算法工作台" in page_body

            # 错误密码不能拿到 Cookie
            bad_login = urlrequest.Request(
                "http://127.0.0.1:%d/api/login" % actual_port,
                data=json.dumps({
                    "username": "verify-user", "password": "wrong",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urlrequest.urlopen(bad_login, timeout=10)
                raise AssertionError("错误密码不应登录成功")
            except urlerror.HTTPError as exc:
                assert exc.code == 401

            # 正确账号密码应写入 HttpOnly 会话 Cookie，并可直接访问 API
            good_login = urlrequest.Request(
                "http://127.0.0.1:%d/api/login" % actual_port,
                data=json.dumps({
                    "username": "verify-user", "password": "verify-pass",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlrequest.urlopen(good_login, timeout=10) as response:
                assert response.status == 200
                set_cookie = response.headers.get("Set-Cookie") or ""
                assert "vibro_session=" in set_cookie
                assert "HttpOnly" in set_cookie
                cookie_pair = set_cookie.split(";", 1)[0]

            status, headers, _payload = _request_json(
                "http://127.0.0.1:%d/api/catalog" % actual_port,
                headers={"Cookie": cookie_pair},
            )
            assert status == 200

            auth_header = "Basic " + base64.b64encode(
                b"verify-user:verify-pass"
            ).decode("ascii")
            status, headers, _payload = _request_json(
                "http://127.0.0.1:%d/api/catalog" % actual_port,
                headers={
                    "X-Request-ID": "deployment-check-001",
                    "Authorization": auth_header,
                },
            )
            assert status == 200
            assert headers.get("X-Request-ID") == "deployment-check-001"
        finally:
            httpd.shutdown()
            thread.join(timeout=5)
            httpd.server_close()
            if server._BATCH_MANAGER is not None:
                server._BATCH_MANAGER.shutdown()

        os.makedirs(os.path.join(uploads, "nested"))
        with open(
            os.path.join(uploads, "nested", "upload.csv"),
            "w", encoding="utf-8",
        ) as fh:
            fh.write("upload")
        os.makedirs(outputs, exist_ok=True)
        with open(
            os.path.join(outputs, "result.json"), "w", encoding="utf-8"
        ) as fh:
            fh.write('{"ok":true}')

        backup = runtime_ctl.backup_runtime(
            db=db_path, uploads=uploads, outputs=outputs,
            destination=backups,
        )
        assert backup["ok"] is True
        assert os.path.isfile(backup["archive"])
        assert backup["manifest"]["upload_files"] == 1
        assert backup["manifest"]["output_files"] == 1

        connection = sqlite3.connect(db_path)
        try:
            connection.execute("CREATE TABLE changed_after_backup (value TEXT)")
            connection.commit()
        finally:
            connection.close()
        os.remove(os.path.join(uploads, "nested", "upload.csv"))
        os.remove(os.path.join(outputs, "result.json"))

        refused = False
        try:
            runtime_ctl.restore_runtime(
                backup["archive"], db=db_path, uploads=uploads,
                outputs=outputs, run_dir=run_dir, force=False,
            )
        except RuntimeError:
            refused = True
        assert refused, "已有运行数据时恢复必须要求 --force"

        restored = runtime_ctl.restore_runtime(
            backup["archive"], db=db_path, uploads=uploads,
            outputs=outputs, run_dir=run_dir, force=True,
        )
        assert restored["ok"] is True
        assert os.path.isfile(os.path.join(uploads, "nested", "upload.csv"))
        assert os.path.isfile(os.path.join(outputs, "result.json"))
        connection = sqlite3.connect(db_path)
        try:
            table = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='changed_after_backup'"
            ).fetchone()
            assert table is None
        finally:
            connection.close()
        assert glob.glob(db_path + ".pre_restore_*")
        assert glob.glob(uploads + ".pre_restore_*")
        assert glob.glob(outputs + ".pre_restore_*")

        for relative in (
            "Dockerfile",
            ".dockerignore",
            "docker-compose.yml",
            "deploy/nginx/vibroacoustic.conf.example",
            "deploy/caddy/Caddyfile.example",
        ):
            assert os.path.isfile(os.path.join(REPO_ROOT, relative)), relative

        print(
            "部署运行层验证通过：",
            {
                "health": health["status"],
                "backup_bytes": backup["size_bytes"],
                "restored": True,
            },
        )


if __name__ == "__main__":
    main()
