# vibroacoustic 声振算法工作台

`vibroacoustic` 是一个声振一体化信号处理算法库，同时提供一个可在浏览器中直接运行的 Web 工作台。项目覆盖基础谱分析、滤波与去噪、包络解调、时频分解、阶比分析、特征提取和批量诊断。

## 主要能力

- `vibroacoustic` Python 包：当前 Web 算法目录收录 49 个入口、9 个分组，核心依赖仅 numpy / scipy。
- Web 工作台：合成信号、本地 CSV、上传文件、算法参数、交互图表、SQLite 持久化运行历史和结果导出。
- 外接数据源：可直接读取已登记硬盘目录中的 CSV/TXT，不复制原始数据。
- PSD 分析：Welch、周期图、多窗谱、Burg AR，支持 AIN1/AIN2、分段聚合和爆发段。
- 双通道相干分析：同时读取 AIN1/AIN2，计算幅值平方相干 γ²、相位差、相干输出功率和频带摘要。
- 泄漏候选特征：小波包能量熵、LMD 残差占比/PF 包络谱熵、HHT 边际谱熵/峰值频率、包络谱熵；批量分析支持同工况 PSD 基线距离评分。
- 批量对比：任意本地 CSV、按标签分组、后台多进程任务、进度查询、结果缓存、PSD、倒谱、包络谱、特征表和 CSV 导出。
- AI 结果解读：支持简洁解读、技术评审、异常排查三种风格。
- 统一预处理：不处理、仅去均值、去均值 + 线性趋势。
- 部署运行：环境配置、`/api/health` 健康检查、结构化日志、Docker Compose、Nginx/Caddy 示例、备份恢复脚本和可选访问认证（网页登录 Cookie，兼容 HTTP Basic Auth）。

## 快速启动 Web

需要 Python 3.7 或更高版本，建议先安装项目依赖：

```powershell
python -m pip install -e ".[full]"
```

启动本地 Web 服务：

```powershell
python webapp\server.py
```

浏览器打开：

```text
http://127.0.0.1:8000
```

指定端口：

```powershell
python webapp\server.py 9000
```

也可以使用部署脚本后台运行：

```powershell
python -m scripts.deploy.runtime_ctl start
python -m scripts.deploy.runtime_ctl status
python -m scripts.deploy.runtime_ctl stop
```

健康检查地址为 `GET /api/health`。Docker Compose、反向代理、环境变量和备份恢复说明见
[部署与运维](deploy/README.md)。

Web 后端只使用 Python 标准库 `http.server`，不需要额外安装 Flask/FastAPI。

如需直接浏览外接硬盘中的数据，复制 `webapp/data_sources.example.json` 为
`webapp/data_sources.local.json`，填写数据源名称和目录。该本地配置不会进入 Git；
重启后端后即可在“数据源”下拉框中选择。

### Docker 快速启动

已安装 Docker Desktop 或 Docker Engine 时，可在仓库根目录直接运行：

```powershell
docker compose up -d --build
docker compose ps
```

然后访问 `http://127.0.0.1:8000`。首次构建需要下载基础镜像和 Python 依赖；
Docker Hub 或 PyPI 访问不稳定时，可在 `.env` 中配置镜像源。临时对外演示可在
`.env` 中启用 `VIBRO_BASIC_AUTH_USER` 与 `VIBRO_BASIC_AUTH_PASSWORD`，详细步骤
和公网访问注意事项见 [部署与运维](deploy/README.md)。

## AI 结果解读配置

AI 密钥只保存在后端，不会写入前端。首次使用可复制环境变量模板：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，填写实际服务信息：

```text
VIBRO_AI_API_KEY=你的密钥
VIBRO_AI_BASE_URL=https://api.deepseek.com/v1
VIBRO_AI_MODEL=deepseek-chat
```

项目根目录的 `.env` 已加入 `.gitignore`。也可以直接通过同名环境变量覆盖 `.env` 中的配置。

## Python 调用

```python
import numpy as np
from vibroacoustic import welch_psd, detrend_demean, envelope_spectrum

fs = 1000.0
t = np.arange(0, 1.0, 1.0 / fs)
x = np.sin(2 * np.pi * 50 * t)

xd = detrend_demean(x)
f, p = welch_psd(xd, fs)
fe, env_spec = envelope_spectrum(xd, fs)
```

真实 CSV 流水线：

```python
from vibroacoustic.pipeline import analyze

analyze("数据/old_files/放散7/稳压-3KPA.csv", "results")
```

也可以按子模块调用，例如 `vibroacoustic.denoise.ssa(...)`、`vibroacoustic.decompose.ewt(...)`。

## 目录说明

| 路径 | 内容 |
| --- | --- |
| `vibroacoustic/` | 核心算法包及 CSV 流水线 |
| `webapp/` | Web 后端、算法目录和前端三件套 |
| `scripts/` | 按分析、验证、可视化、导出和实验分类的辅助脚本 |
| `deploy/` | Nginx/Caddy 示例与服务器部署运维说明 |
| `Dockerfile`、`docker-compose.yml` | 容器镜像与一键编排配置 |
| `docs/` | 调研、设计、应用场景和阶段成果文档 |
| `notes/算法数学推导/` | 算法公式与推导文档 |
| `数据/` | 原始数据，体积大，不进入 Git |
| `results/` | 分析结果和生成图，不进入 Git |
| `tmp/` | 临时文件，不进入 Git |
| `AGENTS.md` | 开发、测试和 Git 工作流约定 |

## 数据格式

真实 CSV 默认采用以下格式：

1. 第 1 行：采样率与采集时间等元信息。
2. 第 2 行：通道增益等元信息。
3. 第 3 行：列名，如 `Time(s),dev1/AIN1,dev1/AIN2`。
4. 后续行：时间列和信号列。

单通道文件只有 AIN1；双通道文件可选择 AIN1 或 AIN2。原始数据和生成结果均不纳入版本库。

## 文档入口

- [项目文档导航](docs/README.md)
- [Web 前端说明](webapp/README.md)
- [服务器部署与运维](deploy/README.md)
- [算法包模块说明](vibroacoustic/README.md)
- [辅助脚本目录与命令](scripts/README.md)
- [算法数学推导导航](notes/算法数学推导/README.md)
- [完整接口说明与分析报告](docs/design/interface-and-analysis-report.md)
- [算法应用场景速查](docs/design/application-scenarios.md)
- [全栈项目完善过程与阶段总结](docs/design/fullstack-project-evolution.md)
- [管道泄漏声振检测文献方法提取与接口覆盖分析](docs/research/leak-detection-method-gap-analysis.md)
- [泄漏候选算法离线筛选实验](docs/research/leak-detection-offline-screening.md)
- [高可行性泄漏算法重点复核](docs/research/leak-detection-feasible-algorithm-validation.md)
- [项目成果与结论汇总](docs/results/project-outcomes.md)

## 测试与开发

基础检查：

```powershell
python -m compileall -q vibroacoustic webapp
python -c "import vibroacoustic"
node --check webapp/static/app.js
python -m scripts.verification.verify_batch_queue
python -m scripts.verification.verify_deployment_runtime
```

具体算法自测、真实数据验证、Git 提交规范和前端冒烟测试要求见 [AGENTS.md](AGENTS.md)。
