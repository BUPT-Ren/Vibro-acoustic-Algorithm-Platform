# 辅助脚本

根目录只保留 Python 包构建文件 `setup.py`。数据分析、验证、导出和可视化
命令统一放在 `scripts/` 下，并从仓库根目录以模块方式运行，确保能正确导入
`vibroacoustic` 且输出仍写入仓库的 `results/`。

## 目录

| 目录 | 用途 |
| --- | --- |
| `analysis/` | 特征提取、正常/泄漏对比、CWRU 基线、真实数据流水线 |
| `verification/` | 放散7/CWRU 算法接口验证，以及 Web 数据库、批处理队列和部署运行层验证 |
| `visualization/` | 对比图、全算法图、流程图、PDF 图册 |
| `export/` | 向 Origin 可导入的 CSV 导出分析数据 |
| `experiments/` | Origin 对照、原始数据切片等一次性实验工具 |
| `deploy/` | Web 服务启停、状态检查、备份与恢复 |

## 常用命令

在仓库根目录执行：

```powershell
# 放散7 特征对比
python -m scripts.analysis.compare_features

# 提取 26 维特征并运行单阈值分类演示
python -m scripts.analysis.extract_dataset_features --max-rows 200000

# 真实数据完整流水线
python -m scripts.analysis.run_real_pipeline "数据/old_files/放散7/稳压-3KPA.csv"

# 聊城外接盘全量逐文件批量分析（数据留在原盘）
python -m scripts.analysis.analyze_liaocheng_external

# 基于上一步结果生成 65 口径专用 PSD 对比
python -m scripts.analysis.analyze_liaocheng_65_psd

# 比较 100 口径好阀门中拧螺丝声与普通底噪
python -m scripts.analysis.compare_100_good_screwdriver

# 离线筛选取证底噪/泄漏候选算法（不经过 Web 前端）
python -m scripts.analysis.screen_leak_methods --duration 1.0 --max-per-class 3

# 重点复核高可行性算法的双时间窗稳定性
python -m scripts.analysis.validate_feasible_leak_methods --max-per-class 4 --window-s 0.5 --n-windows 2

# 按完整采集时长逐 0.5 s 窗口复核 LMD/WPT 特征（不截断开头）
python -m scripts.analysis.evaluate_lmd_full_duration --max-per-class 4 --window-s 0.5

# 通过 Web 前端运行指定口径的实倒谱/包络倒谱对比
node scripts/visualization/run_frontend_cepstrum.js "65口径阀门" "65口径" 22 30

# 通过 Web 前端运行蚌埠直管三组 PSD 对比
node scripts/visualization/run_frontend_bengbu_psd.js

# 通过 Web 前端运行蚌埠弯管四组 PSD 对比
node scripts/visualization/run_frontend_bengbu_psd.js bent

# 统计 Hilbert 包络谱特征的区分能力
python -m scripts.analysis.analyze_envelope_spectrum

# 放散7 / CWRU 全接口验证
python -m scripts.verification.verify_fangsan7
python -m scripts.verification.verify_cwru_42

# Web 工作台 SQLite 状态库验证
python -m scripts.verification.verify_web_database
node scripts/verification/verify_web_ui_database.js

# 双通道相干分析：算法库、真实 CSV 与单通道报错验证
python -m scripts.verification.verify_coherence

# WPT/LMD/HHT/包络谱熵和批量 PSD 基线评分验证
python -m scripts.verification.verify_leak_features

# Web 后台批处理、多进程与结果缓存验证
python -m scripts.verification.verify_batch_queue

# 部署运行层、健康检查、备份与恢复验证
python -m scripts.verification.verify_deployment_runtime

# 本机后台启动、检查并停止 Web 服务
python -m scripts.deploy.runtime_ctl start
python -m scripts.deploy.runtime_ctl status
python -m scripts.deploy.runtime_ctl stop

# 备份 SQLite、上传与输出；恢复前先停止服务
python -m scripts.deploy.runtime_ctl backup
python -m scripts.deploy.runtime_ctl restore --backup backups/vibroacoustic_runtime_YYYYMMDD_HHMMSS.zip --force

# CWRU 小样本基线
python -m scripts.analysis.run_cwru_baseline

# 可视化与文档
python -m scripts.visualization.plot_lab_quiet_vs_knock
python -m scripts.visualization.plot_all_algos
python -m scripts.visualization.plot_compare
python -m scripts.visualization.generate_algorithm_flowcharts
python -m scripts.visualization.generate_algorithm_manual
```

分析类命令需要项目提供的 `数据/`；数据库、批处理队列和部署验证默认使用临时
目录，不会修改正式运行数据。分析生成结果写入 `results/`，`数据/` 和 `results/`
均不进入 Git。

## 依赖说明

- 分析、验证和普通绘图脚本使用项目已有的 numpy、scipy、pandas 和 matplotlib。
- `generate_algorithm_manual.py` 与 `make_cwru_pdf.py` 额外需要 reportlab；
  还应安装 Pillow。缺少这些可选依赖时，只影响 PDF/说明书生成，不影响核心算法和
  Web 应用。
