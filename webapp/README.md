# vibroacoustic 算法 Web 前端

把 `vibroacoustic` 包里 42 个公开算法接口包装成浏览器里可以直接调用的 Web 页面：
选信号（合成 / 本地 CSV / 上传 CSV）→ 选算法 → 填参数 → 运行 → 看曲线 / 热力图 / 表格 / 完整流水线图。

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

## 原理

后端只用 Python 标准库 `http.server`，没有 Flask/FastAPI 依赖，避免额外安装；算法内核复用已装好的 `vibroacoustic`（numpy/scipy），CSV 读取复用 `vibroacoustic.pipeline`（需要 pandas）。

接口：

- `GET /api/catalog` 算法目录（分组、参数、结果类型）
- `GET /api/presets` 合成信号预设
- `GET /api/datasets` 本地 `数据/` 目录里的 CSV 列表
- `POST /api/upload` 上传 CSV（原始字节流）
- `POST /api/preview` 物化信号并返回降采样波形
- `POST /api/run` 执行算法，返回 JSON（摘要 + 可绘制数据）

## 依赖说明

- 核心算法只需 numpy / scipy（已具备）。
- 小波类（`wavelet_denoise` / `cwt_scalogram` / `sst`）需要 PyWavelets，未安装时会给出明确提示：`pip install PyWavelets`。
- EMD / VMD 需要 `EMD-signal`、`vmdpy`（当前环境已具备）。
- CSV 流水线需要 pandas / matplotlib（已具备）。

## 注意事项

- 自研 FFT（`dft` / `fft_*` / `rfft` / `power_spectrum`）是为教学实现，长信号较慢，后端已自动把输入截断到安全长度。
- `ssa`、`ewt` 在“成分数留空”时后端会取一个较小的默认值，避免大矩阵。
- 真实采集 CSV 需满足 `pipeline.read_meta` 的格式：前 3 行元信息 + 两列“时间,信号”。
