# vibroacoustic 算法 Web 前端

把 `vibroacoustic` 包里当前收录的 49 个算法入口、9 个分组包装成浏览器里可以直接调用的
全栈工作台：支持合成/本地/上传信号、PSD、批量对比、SQLite 状态库、后台任务与缓存、
AI 结果解读，以及曲线 / 热力图 / 表格 / 完整流水线图。

## 运行

在仓库根目录（`vibroacoustic` 包所在目录，即本 `webapp` 的上一级）下执行：

```powershell
python webapp/server.py
```

然后浏览器打开 <http://127.0.0.1:8000>。

指定端口：

```powershell
python webapp/server.py 9000
```

也可以配置默认监听地址并后台启动：

```powershell
$env:VIBRO_HOST = "127.0.0.1"
$env:VIBRO_PORT = "8000"
python -m scripts.deploy.runtime_ctl start
python -m scripts.deploy.runtime_ctl status
python -m scripts.deploy.runtime_ctl stop
```

服务器 Docker Compose、反向代理、日志、备份与恢复见
[部署与运维](../deploy/README.md)。

## 原理

后端只用 Python 标准库 `http.server`，没有 Flask/FastAPI 依赖，避免额外安装；算法内核复用已装好的 `vibroacoustic`（numpy/scipy），CSV 读取复用 `vibroacoustic.pipeline`（需要 pandas）。

接口：

- `GET /api/health` 健康检查（数据库、批处理工作进程、上传/输出目录与缓存状态）
- `GET /api/catalog` 算法目录（分组、参数、结果类型）
- `GET /api/presets` 合成信号预设
- `GET /api/datasets` 已登记数据源中的 CSV/TXT 文件列表（批量对比界面只展示 CSV）
- `POST /api/upload` 上传 CSV（原始字节流）
- `POST /api/preview` 物化信号并返回降采样波形
- `POST /api/run` 执行算法，返回 JSON（摘要 + 可绘制数据）
- `GET /api/batch/files` 默认载入的放散7 标注文件（正常 / 泄漏）
- `POST /api/batch/jobs` 创建后台批量任务并立即返回 `job_id`；`GET /api/batch/jobs/<id>` 查询进度；`GET /api/batch/jobs/<id>/result` 获取最终结果
- `POST /api/batch` 兼容旧调用方式：内部同样使用后台任务和结果缓存，但等待完成后直接返回结果
- `POST /api/psd` 计算单边 PSD（Welch / 周期图 / 多窗谱 / Burg），支持 AIN1/AIN2、分段聚合与爆发段筛选
- `POST /api/coherence` 计算双通道相干性，返回 AIN1×AIN2 幅值平方相干 γ²、相位差、相干输出功率和频带摘要
- `GET /api/ai/status` 返回 AI 是否已配置、当前模型与服务地址
- `POST /api/ai/analyze` 把当前结果的结构化摘要发送给 AI，并返回中文解读
- `GET /api/param-presets`、`POST /api/param-presets`、`DELETE /api/param-presets/<id>` 读取、保存和删除参数方案
- `GET /api/runs` 查询算法、PSD 和 AI 运行记录
- `GET /api/batch/jobs`、`GET /api/batch/jobs/<id>` 查询批量任务及逐文件状态
- `GET /api/db/status` 返回 SQLite 数据库路径和各表记录数

所有 JSON 响应都带有 `X-Request-ID`。5xx 错误会在响应中返回 `error_id` 并写入
结构化日志，便于根据编号追踪服务端异常。

## 状态数据库

后端使用 Python 自带 SQLite，默认数据库文件为 `webapp/data/state.db`，可用环境变量
`VIBRO_STATE_DB` 指定其他路径。数据库只保存元数据、参数、任务状态和结果摘要；
原始 CSV、图片、逐文件 CSV 和大型数组仍保存在文件系统中。

数据表：

- `datasets`：数据源文件索引和基本元信息；
- `param_presets`：按算法保存的参数方案；
- `analysis_runs`：算法、PSD、AI 调用记录和运行状态；
- `batch_jobs`：批量任务总体状态、进度和参数；
- `batch_items`：批量任务中每个文件的状态、标签和指标。
- `result_cache`：按文件指纹和参数生成的批处理结果缓存索引。

数据库目录已加入 `.gitignore`，运行数据不会提交到 Git。

批量任务默认由后台线程调度，并使用独立工作进程并行计算多个文件；工作进程数量由
`VIBRO_BATCH_WORKERS` 控制，默认 2。相同文件内容、标签和参数会命中结果缓存，
重复任务可快速返回。页面刷新后会继续查询并显示尚未完成的任务。

可运行 `python -m scripts.verification.verify_batch_queue` 在临时数据库中验证
后台队列、多进程计算、缓存命中和服务重启恢复。

## 部署运行

服务默认监听 `127.0.0.1:8000`，支持以下环境变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VIBRO_HOST` | `127.0.0.1` | 监听地址；容器内为 `0.0.0.0` |
| `VIBRO_PORT` | `8000` | 监听端口 |
| `VIBRO_STATE_DB` | `webapp/data/state.db` | SQLite 数据库 |
| `VIBRO_UPLOAD_DIR` | `webapp/uploads` | 上传目录 |
| `VIBRO_OUTPUT_DIR` | `webapp/outputs` | 结果输出目录 |
| `VIBRO_RUN_DIR` | `webapp/data/run` | 后台运行 PID 与日志目录 |
| `VIBRO_DATA_ROOT` | `数据/` | 默认本地数据目录 |
| `VIBRO_DATA_SOURCES_FILE` | `webapp/data_sources.local.json` | 外接数据源登记文件 |
| `VIBRO_BATCH_WORKERS` | `2` | 批量分析工作进程数 |
| `VIBRO_MAX_BATCH_FILES` | `120` | 单次批量任务最多文件数 |
| `VIBRO_LOG_FORMAT` | `text` | 日志格式：`text` 或 `json` |
| `VIBRO_LOG_LEVEL` | `INFO` | 日志级别 |
| `VIBRO_AI_API_KEY` | 空 | AI 服务密钥，仅由后端读取 |
| `VIBRO_AI_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `VIBRO_AI_MODEL` | `deepseek-chat` | AI 模型名称 |
| `VIBRO_BASIC_AUTH_USER` | 空 | 可选访问认证用户名；与密码同时填写才启用 |
| `VIBRO_BASIC_AUTH_PASSWORD` | 空 | 可选访问认证密码 |

容器方式在仓库根目录执行 `docker compose up -d --build`；默认使用命名卷保存运行
数据并记录 JSON 日志。完整部署步骤见 [部署与运维](../deploy/README.md)。

启用访问认证后，未登录打开首页会显示登录表单；登录成功写入 HttpOnly 会话 Cookie，
后续页面刷新和 API 请求不再重复要求输入。API 同时兼容 curl 的 HTTP Basic Auth；
`/api/health` 保持匿名供容器探针使用。该功能用于临时对外演示，不等同于完整的用户
权限系统。

## 普通算法工作区

- 信号来源支持合成信号、本地 CSV 和上传 CSV；
- 真实数据可选择不处理、仅去除均值或去除均值 + 线性趋势；
- 算法参数支持命名方案保存和加载，方案保存在后端 SQLite，不再只依赖浏览器；
- 结果支持曲线、热力图、表格、文本和完整流水线图；
- 每次运行写入 SQLite，刷新或更换浏览器后仍可读取历史并回放参数和信号；
- 结果可按类型导出 PNG、CSV、JSON 或 TXT。
- 分解与时频分组新增包络谱熵、WPT 能量熵、LMD 分解/LMD 特征和 HHT 边际谱特征。

## 数据目录

| 路径 | 说明 |
| --- | --- |
| `数据/old_files/放散7/` | 批量对比默认载入的放散7标注数据 |
| `数据/山东燃气管网/过2个阀门/` | 双通道底噪与小泄漏数据 |
| `数据/实验室/` | 单通道安静数据和双通道敲击数据 |
| `数据/CWRU/12k_DE/` | CWRU 轴承数据及清单 |

`数据/`、`results/` 和 `webapp/uploads/` 均不进入 Git。

### 外接硬盘数据源

外接硬盘中的数据可以直接读取，不会复制到项目目录。复制配置模板：

```powershell
Copy-Item webapp\data_sources.example.json webapp\data_sources.local.json
```

在 `webapp/data_sources.local.json` 中登记数据源：

```json
{
  "sources": [
    {
      "id": "field-disk",
      "name": "聊城东阀测试",
      "path": "E:\\聊城东阀测试"
    }
  ]
}
```

重启 `python webapp/server.py` 后，“本地数据”和“批量对比”区域会出现“数据源”
下拉框。页面只展示该目录下的相对路径，后端会校验最终路径必须位于登记目录内，
并仅允许 CSV/TXT。`data_sources.local.json` 已加入 `.gitignore`，不会提交；
也可以通过环境变量 `VIBRO_DATA_SOURCES_FILE` 指定其他配置文件。

## 批量对比

Web 页面“⑤ 批量对比”默认载入放散7 的 8 个标注文件，也可以按数据源和路径搜索，从项目数据或已登记的外接目录勾选任意 CSV。文件选择使用逐行复选框，普通单击即可连续多选，不依赖 Ctrl/Shift。添加后可逐项修改标签或移除，只运行勾选的文件，一次默认最多分析 120 个文件；服务端可用环境变量 `VIBRO_MAX_BATCH_FILES` 调整。功率谱支持 Welch、周期图、多窗谱和 Burg AR；结果同时提供实倒谱、包络倒谱和包络谱对比。批量运行后输出：

标签可选“正常 / 不泄露 / 泄漏 / 底噪 / 敲击 / 未标注”；`不泄露` 与 `泄漏` 会优先按路径自动识别，`实验室/安静` 自动标为底噪，`实验室/敲击` 自动标为敲击。

- 逐文件指标表（RMS、SNR、峭度、样本熵、频带能量占比、谱质心、包络主峰，以及按完整采集时长逐 0.5 s 窗口计算的 WPT 能量熵/最大熵、LMD 残差比/最小残差、LMD PF2 包络熵/熵跨度、HHT 边际谱熵/峰值频率、覆盖窗口数，以及同工况 PSD-ISD/对数 L2 基线距离等）；
- 按标签汇总的指标，以及 50 ms 重叠滑动 RMS、所选 PSD 算法、实倒谱、包络倒谱、可选爆发段 PSD 和包络谱的同坐标对比图；RMS 图先把每个文件完整时长归一化为 0–100%，再显示组中位数及 P25/P75；
- 两种倒谱横轴均为倒频率 ms，跳过 0–0.2 ms 的强零倒频分量，每个文件按 0.2–50 ms 中位数归一化，再按标签取组中位数；“实倒谱（原始信号）”直接处理去趋势信号，“包络倒谱（Hilbert 包络）”先提取包络再计算，两者绝对高度不可直接比较；
- 双通道 CSV 的 AIN1/AIN2 是两个传感器；批量对比固定读取第一通道 AIN1（传感器 1），避免传感器差异混入工况比较。单独 PSD 模块仍可查看 AIN2；
- 分段长度支持 0.5/1/2/5/10 秒；聚合支持均值、中位数、P95、最大值；
- 批量任务区显示实时运行时长，完成后保留总耗时；
- 爆发段支持 Top-k RMS 或 RMS 阈值筛选，留空阈值时自动使用中位数 + 5×MAD；
- Welch 支持窗函数和分段点数；周期图支持窗函数；多窗谱自动使用 DPSS（NW=3.5、K=5）；Burg AR 支持 16/32/64 阶；
- “每文件最大行数”默认留空，表示读取完整文件；如需限制运行时间，可手动填入行数；
- 可解释的单阈值分类器（留一交叉验证，样本少时仅作流程演示）；
- 一键导出 CSV 特征表。

SNR 使用分段稳健估计：最高 10% 分段 RMS 作为信号参考，最低 30% 分段 RMS 作为噪声参考，按 `20·log10(信号RMS/噪声RMS)` 计算；不足 2 个分段时显示 `—`。

## PSD 分析

本地数据或上传文件时会显示“PSD 分析”面板：

- 方法：Welch、周期图、多窗谱、Burg AR；
- 通道：AIN1 / AIN2（单通道 CSV 选 AIN2 会提示不支持）；
- 分段长度与聚合：均值 / 中位数 / P95 / 最大值；
- 爆发段模式：按当前分段长度计算 RMS，再按阈值筛选高能量段，适合间歇性泄漏；
- 可选第二种方法叠加对比，图表支持缩放、平移、悬停读数与导出 PNG。

## 双通道相干分析

本地数据或上传文件为双通道 CSV 时显示“双通道相干分析”面板，直接读取 AIN1 与
AIN2，以 AIN1 为参考、AIN2 为响应：

- 方法：Welch 自谱/互谱估计，可选 Hann/Hamming/Blackman 窗、每段点数和跨段聚合；
- 输出：幅值平方相干 γ²（0–1）、互谱相位差（−180°～180°）和相干输出功率 Pyy·γ²；
- 摘要：相干度均值/最大峰、最大峰频率与相位、高相干频点占比、四个频带平均相干和
  连续高相干频段；
- 单通道 CSV 会明确报错；双通道数据必须时间同步。

γ² 接近 1 表示两个传感器在该频率具有稳定线性共同成分，不等于一定是泄漏；
泵、阀、电源或共同环境噪声也会产生高相干。应固定同一口径、压力和分段参数，
分别运行底噪与泄漏文件，再比较频带平均相干和新增高相干频段。相位差只有在
γ² 较高时才可解释。

## AI 结果解读

页面底部“⑥ AI 结果解读”可分析当前算法、PSD 或批量对比结果。模型密钥只从后端环境变量或项目根目录的 `.env` 读取，不会写入前端。

默认使用“简洁解读”，输出优先给结论和少量关键证据，避免逐项复述表格；也可切换为“技术评审”或“异常排查”风格。

```powershell
Copy-Item .env.example .env
# 然后编辑 .env，填入实际密钥
python webapp/server.py
```

`.env.example` 默认给出 DeepSeek 兼容配置：

```text
VIBRO_AI_API_KEY=你的密钥
VIBRO_AI_BASE_URL=https://api.deepseek.com/v1
VIBRO_AI_MODEL=deepseek-chat
```

也可以不创建 `.env`，改为在启动前设置同名环境变量；环境变量优先于 `.env`。

`.env` 已加入 `.gitignore`。请求按 OpenAI 兼容的 `/chat/completions` 格式发送。只发送结果摘要、参数、指标和降采样曲线，不发送完整原始波形；最多保留约 8 万字符上下文。

前端调用格式示例：

```json
{
  "context": {
    "type": "batch_comparison",
    "channel": "AIN1",
    "labels": ["底噪", "敲击"]
  },
  "question": "两类信号最主要的区别是什么？",
  "style": "concise"
}
```

`style` 可选 `concise`、`review`、`troubleshoot`。服务未配置密钥时，`/api/ai/status` 返回 `configured=false`，分析接口会给出明确提示。

## 算法输入预处理

左侧“算法输入预处理”控制普通算法和信号预览：

- `自动`：真实 CSV/上传数据去除均值和线性趋势，合成信号不处理；
- `不处理`：保留原始直流偏置和漂移；
- `仅去除均值`：保留缓慢变化和低频趋势；
- `去除均值 + 线性趋势`：适合真实振动冲击与频谱分析。

结果摘要会明确显示实际采用的预处理。算法目录中的“去直流 + 去线性趋势”在自动模式下不会重复预处理。批量详细特征也基于去趋势信号计算，并额外保留“原始均值”作为传感器偏置/数据质量指标；默认分类器不把 `mean` 作为分类特征。

## 依赖说明

- 核心算法需要 numpy / scipy。
- 一次性安装全部可选依赖：`python -m pip install -e ".[full]"`。
- 小波类（`wavelet_denoise` / `cwt_scalogram` / `sst`）需要 PyWavelets，未安装时接口会给出明确提示。
- EMD / VMD 分别需要 `EMD-signal`、`vmdpy`。
- CSV 流水线、上传和批量分析需要 pandas，静态流水线图需要 matplotlib。

## 注意事项

- 自研 FFT（`dft` / `fft_*` / `rfft` / `power_spectrum`）是为教学实现，长信号较慢，后端已自动把输入截断到安全长度。
- `ssa`、`ewt` 在“成分数留空”时后端会取一个较小的默认值，避免大矩阵。
- 真实采集 CSV 需满足 `pipeline.read_meta` 的格式：前 3 行元信息，数据列为单通道 `Time,AIN1` 或双通道 `Time,AIN1,AIN2`。
- 单通道文件选择 AIN2 会返回“没有 AIN2”的明确错误。
- 超大 CSV 建议设置“最大行数”和“目标采样率”，避免一次读取全部数据造成内存和计算压力。

## 常见问题

- **端口被占用**：改用 `python webapp/server.py 9000` 等其它端口。
- **修改后端代码后行为没变化**：停止并重新运行 `python webapp/server.py`。
- **修改前端后样式没变化**：按 `Ctrl+F5` 强制刷新；静态资源带有版本号缓存参数。
- **AI 显示未配置**：确认项目根目录 `.env` 或同名环境变量中存在 `VIBRO_AI_API_KEY`，然后重启后端。
- **PSD 或批量对比没有结果**：确认已选中本地 CSV、勾选参与分析的文件，并检查最大行数是否覆盖目标时长。
- **公开链接提示登录**：说明当前启用了访问认证；在登录页输入 `.env` 中的用户名和密码。若仍看到旧的原生弹窗，刷新页面并清除该域名旧缓存；演示结束后清空这两项并重启服务。

## 开发检查

```powershell
python -m compileall -q vibroacoustic webapp
python -c "import vibroacoustic"
node --check webapp/static/app.js
python -m scripts.verification.verify_coherence
python -m scripts.verification.verify_leak_features
python -m scripts.verification.verify_batch_queue
python -m scripts.verification.verify_deployment_runtime
```

启动后端后可快速检查算法目录：

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/api/catalog).algorithms.Count
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 6
```

当前应返回 `49`。浏览器冒烟测试还应检查：算法运行、PSD 出图、双通道相干三张图、WPT/LMD/HHT 新入口、批量对比、AI 状态接口和 `.env` 未进入 Git。
