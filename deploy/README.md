# 服务器部署与运维

本项目支持两种运行方式：

- 直接使用 Python 在本机或 Linux 服务器运行；
- 使用 Docker Compose 构建镜像并持久化运行。

## 环境变量

常用变量如下，模板见仓库根目录 `.env.example`：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VIBRO_HOST` | `127.0.0.1` | 后端监听地址，容器内使用 `0.0.0.0` |
| `VIBRO_PORT` | `8000` | 后端监听端口；位置参数端口仍兼容 |
| `VIBRO_BATCH_WORKERS` | `2` | 批量分析工作进程数 |
| `VIBRO_MAX_BATCH_FILES` | `120` | 单次批量任务最多文件数 |
| `VIBRO_LOG_FORMAT` | `text` | 日志格式，可选 `text`、`json` |
| `VIBRO_LOG_LEVEL` | `INFO` | 日志级别 |
| `VIBRO_STATE_DB` | `webapp/data/state.db` | SQLite 数据库文件 |
| `VIBRO_UPLOAD_DIR` | `webapp/uploads` | 上传文件目录 |
| `VIBRO_OUTPUT_DIR` | `webapp/outputs` | 结果图、结果 JSON 目录 |
| `VIBRO_RUN_DIR` | `webapp/data/run` | PID、运行控制日志目录 |
| `VIBRO_DATA_ROOT` | 仓库内 `数据/` | 默认本地数据源根目录 |
| `VIBRO_DATA_SOURCES_FILE` | `webapp/data_sources.local.json` | 外接数据源登记文件 |
| `VIBRO_AI_API_KEY` | 空 | AI 密钥，只保存在服务端 |
| `VIBRO_AI_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `VIBRO_AI_MODEL` | `deepseek-chat` | AI 模型名称 |
| `VIBRO_PUBLISH_ADDRESS` | `127.0.0.1` | Compose 宿主机监听地址 |
| `VIBRO_PUBLISH_PORT` | `8000` | Compose 宿主机端口 |
| `VIBRO_DATA_DIR` | `./数据` | Compose 只读挂载到 `/app/data` 的目录 |
| `VIBRO_BASE_IMAGE` | `python:3.11-slim` | Docker 构建基础镜像，可覆盖为可用镜像源 |
| `VIBRO_PIP_INDEX_URL` | `https://pypi.org/simple` | Docker 构建时 pip 包源 |
| `VIBRO_BASIC_AUTH_USER` | 空 | 可选访问认证用户名；与密码同时填写才启用 |
| `VIBRO_BASIC_AUTH_PASSWORD` | 空 | 可选访问认证密码 |
| `VIBRO_CORS_ORIGIN` | `*` | API 允许的跨域来源；正式部署建议限制为实际站点域名 |

健康检查接口为 `GET /api/health`。服务正常返回 HTTP 200；数据库、批处理工作进程、
上传目录或输出目录异常时返回 HTTP 503，并给出具体异常组件。

## 方式一：Python 直接运行

运行控制脚本使用 Python 标准库：

```powershell
python -m scripts.deploy.runtime_ctl start
python -m scripts.deploy.runtime_ctl status
python -m scripts.deploy.runtime_ctl stop
```

默认后台日志和 PID 文件写入 `webapp/data/run/`，默认监听
`http://127.0.0.1:8000`。指定地址和端口：

```powershell
python -m scripts.deploy.runtime_ctl start --host 0.0.0.0 --port 9000
```

在 Linux 上也可以直接交给 systemd 管理：

```ini
[Unit]
Description=Vibroacoustic Web
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/vibroacoustic
EnvironmentFile=/opt/vibroacoustic/.env
ExecStart=/usr/bin/python3 webapp/server.py
Restart=on-failure
RestartSec=3
KillSignal=SIGTERM
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
```

## 方式二：Docker Compose

在仓库根目录执行：

```powershell
docker compose up -d --build
docker compose ps
```

Docker Desktop 的账号登录页可以直接跳过，本地构建与运行镜像不需要登录 Docker
Hub。Compose 已设置固定的英文项目名 `vibroacoustic-platform`，因此仓库即使位于
中文目录下也可以正常识别。

如果 Docker Hub 或 PyPI 访问不稳定，可在仓库根目录的 `.env` 中覆盖构建源
（配置项见 `.env.example`）：

```dotenv
VIBRO_BASE_IMAGE=docker.1ms.run/library/python:3.11-slim
VIBRO_PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
```

修改后重新执行 `docker compose up -d --build`。首次构建需要下载基础镜像和
Python 依赖，耗时会明显长于后续增量构建。第三方镜像源可用性可能变化，若地址
失效请更换为当前可访问的 Docker 镜像源。

临时对外演示时，可在 `.env` 中启用访问认证：

```dotenv
VIBRO_BASIC_AUTH_USER=mentor
VIBRO_BASIC_AUTH_PASSWORD=change-this-password
```

启用后浏览器打开首页会显示登录表单，登录成功写入 HttpOnly 会话 Cookie；后续
页面和 API 请求用 Cookie 认证，不再重复弹窗。`curl -u` 或带 `Authorization:
Basic` 的脚本仍可直接调用 API；`/api/health` 保持匿名供探针使用。演示结束应
删除这两项并重新启动服务。不要把真实企业数据和长期 API Key 暴露在无认证的
公开链接中。

### 临时公网演示

如果只是临时给导师或同事演示，可以在本机保持 Docker 运行，并使用临时 HTTPS
隧道把远端地址转发到 `127.0.0.1:8000`。操作顺序：

1. 在 `.env` 中启用访问认证，确认未登录 API 返回 401、登录后 Cookie 访问返回 200；
2. 启动临时隧道，并验证页面、静态资源和 `/api/catalog` 可以通过公网访问；
3. 只把链接和账号密码发送给需要演示的人，不要发布到公开群或仓库；
4. 演示结束后立即关闭隧道，并清理临时凭据或更换 AI Key。

临时隧道属于第三方中继，线路延迟、连接稳定性和可用时间没有保证；真实企业数据
应先脱敏。需要长期或稳定公网服务时，应使用云服务器和 Nginx/Caddy 正式部署。

默认仅发布到宿主机 `127.0.0.1:8000`，供本机 Nginx/Caddy 反向代理访问。
实验室内网直接访问时可设置：

```powershell
$env:VIBRO_PUBLISH_ADDRESS = "0.0.0.0"
docker compose up -d
```

Compose 使用两个挂载：

- 命名卷 `vibro_runtime`：保存 SQLite、上传文件、输出结果、日志与备份；
- `${VIBRO_DATA_DIR:-./数据}`：只读挂载到容器 `/app/data`。

日志使用 JSON 格式，可用以下命令查看：

```powershell
docker compose logs -f --tail=200 web
```

停止服务：

```powershell
docker compose down
```

`docker compose down` 不会删除命名卷。只有显式执行 `docker compose down -v`
才会删除运行数据，该命令会清空数据库、上传、输出和容器内备份，必须谨慎使用。

### 外接数据目录

可以把硬盘目录只读挂载到容器，并在 Compose 的 `volumes` 中追加，例如：

```yaml
- "/mnt/field-data:/app/data/field:ro"
```

然后把 `deploy/data_sources.docker.example.json` 复制进运行卷：

```powershell
docker compose cp deploy/data_sources.docker.example.json web:/app/runtime/data_sources.json
docker compose restart web
```

## Nginx 与 HTTPS

`deploy/nginx/vibroacoustic.conf.example` 提供 HTTP 自动跳转 HTTPS、反向代理、
大文件上传限制和 `X-Request-ID` 透传示例。将域名和证书路径替换为实际值后放入
`/etc/nginx/conf.d/`，再执行：

```bash
nginx -t && systemctl reload nginx
```

使用 Caddy 时可采用 `deploy/caddy/Caddyfile.example`，域名解析正确后 Caddy 会自动
申请和续期 HTTPS 证书。

反向代理只需转发到 `127.0.0.1:8000`，不要直接把 Docker 端口暴露到公网。当前版本
提供可选的访问认证（`VIBRO_BASIC_AUTH_USER` / `VIBRO_BASIC_AUTH_PASSWORD`）：
浏览器使用内嵌登录页 + HttpOnly 会话 Cookie，同时兼容 HTTP Basic Auth。它适合
临时演示，但没有角色和细粒度权限系统。正式外网部署仍建议放在公司 VPN、内网或
统一身份认证网关之后。

## 备份与恢复

备份包包含 SQLite 一致性快照、上传目录、输出目录和 `manifest.json`。SQLite
使用标准库在线备份 API，服务运行中也能得到一致快照。

本机或 Linux 模式：

```powershell
# 备份到 backups/，然后停止服务
python -m scripts.deploy.runtime_ctl backup
python -m scripts.deploy.runtime_ctl stop

# 从指定 ZIP 恢复；已有数据会被移到同目录的 .pre_restore_* 文件/目录中
python -m scripts.deploy.runtime_ctl restore --backup backups/vibroacoustic_runtime_YYYYMMDD_HHMMSS.zip --force
python -m scripts.deploy.runtime_ctl start
```

Docker Compose 模式：

```powershell
docker compose exec -T web python -m scripts.deploy.runtime_ctl backup --destination /app/runtime/backups
docker compose ps
New-Item -ItemType Directory -Force backups | Out-Null
docker compose cp web:/app/runtime/backups/vibroacoustic_runtime_YYYYMMDD_HHMMSS.zip ./backups/

docker compose stop web
docker compose run --rm --no-deps web python -m scripts.deploy.runtime_ctl restore --backup /app/runtime/backups/vibroacoustic_runtime_YYYYMMDD_HHMMSS.zip --force
docker compose start web
```

恢复脚本在服务 PID 仍存活时会拒绝执行；覆盖前会把现有数据库（含 WAL 文件）、上传
目录和输出目录重命名为 `.pre_restore_<时间>`，方便人工回退。
数据库中的批量结果路径指向当前部署目录，跨机器恢复时应保持相同的目录布局。

## 日常检查

```powershell
# 本机
python -m scripts.deploy.runtime_ctl status
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 6

# Docker
docker compose ps
docker inspect --format "{{json .State.Health}}" (docker compose ps -q web)
```

建议至少备份以下内容：

- `vibro_runtime` 卷中的 `state.db`、`uploads/`、`outputs/`；
- 根目录 `.env`；
- 外接数据登记文件和原始数据（原始数据可按现场备份制度单独处理）。
