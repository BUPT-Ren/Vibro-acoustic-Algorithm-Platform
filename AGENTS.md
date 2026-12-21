# AGENTS.md — 协作与开发工作流

本文件面向在此仓库工作的开发者与 AI 编码代理，约定统一的标准工作流。
仓库内容：声振一体化信号处理算法库 `vibroacoustic` 及其 Web 前端。

## 1. 项目概览

- 核心算法：`vibroacoustic/` Python 包，9 个子模块；Web 算法目录当前收录 43 个入口，核心依赖仅 numpy/scipy。
- Web 前端：`webapp/`，标准库 `http.server` 后端 + SQLite 状态库 + 深色仪表盘前端，零第三方 Web 框架。
- 部署运行：`Dockerfile`、`docker-compose.yml`、`deploy/` 与 `scripts/deploy/`，提供健康检查、结构化日志和备份恢复。
- 文档：仓库根目录的 Markdown 文档与 `notes/` 下的数学推导。
- 辅助脚本：`scripts/` 按分析、验证、可视化、导出和实验分类；根目录只保留
  `setup.py` 作为包构建入口。
- 原始数据：`数据/`（约 11 GB，不入版本库）。
- 生成产物：`results/`（约 280 MB，不入版本库，可由脚本重新生成）。

## 2. 环境

- Python 3.7.6（本机 `D:\software\Python37\python.exe`）。
- 容器运行使用 `python:3.11-slim`，需要本机安装 Docker 与 Docker Compose。
- 必需：numpy、scipy。
- 可选：pandas、matplotlib、PyWavelets(pywt)、EMD-signal(PyEMD)、vmdpy。
- 前端：无需安装依赖；`app.js` 用本机 Node 做语法检查。

## 3. Git 工作流

- 仓库根目录：`算法打包/`，主线分支 `main` 始终保持可运行。
- 新功能 / 修复开分支：`feat/<主题>`、`fix/<主题>`，完成后合并回 `main`。
- 提交信息用约定式前缀：`feat:` `fix:` `docs:` `refactor:` `test:` `chore:`。
- 每次提交只做一件事，提交前运行第 4 节测试。
- `.gitignore` 已排除、严禁提交：`数据/`、`results/`、`dist/`、`__pycache__/`、
  `webapp/uploads/`、`webapp/outputs/`、`webapp/data/`、`tmp/`。
- 常用命令（在仓库根目录执行）：
  - 查看状态：`git status`、`git diff`
  - 提交：`git add -A` 后 `git commit -m "feat: ..."`
  - 历史：`git log --oneline`
  - 回退：`git checkout -- <文件>`；整体回退 `git reset --hard <提交号>`（谨慎，会丢未提交改动）

## 4. 测试规范（提交前必须通过）

### 4.1 语法与导入

```powershell
python -m py_compile vibroacoustic/*.py webapp/*.py
python -c "import vibroacoustic"
```

### 4.2 算法模块自测

每个算法模块末尾都有 `if __name__ == "__main__"` 自测，逐条运行确认通过：

```powershell
python vibroacoustic/fft.py
python vibroacoustic/basic_dsp.py
python vibroacoustic/denoise.py
python vibroacoustic/spectral_enhance.py
python vibroacoustic/decompose.py
python vibroacoustic/order_analysis.py
python vibroacoustic/interp.py
python vibroacoustic/peak_detect.py
python vibroacoustic/features.py
```

### 4.3 真实数据验证（需要 `数据/` 存在）

```powershell
python -m scripts.verification.verify_fangsan7
python -m scripts.verification.verify_cwru_42
python -m scripts.analysis.run_cwru_baseline
python -W ignore -m scripts.analysis.extract_dataset_features --max-rows 200000
```

### 4.4 Web 前端

```powershell
node --check webapp/static/app.js
python webapp/server.py
```

浏览器打开 http://127.0.0.1:8000，冒烟检查：
`GET /api/catalog` 应返回 43 个算法入口；`POST /api/run` 应能跑通一个合成信号算法。

部署运行层：

```powershell
python -m scripts.verification.verify_deployment_runtime
python -m scripts.deploy.runtime_ctl start
python -m scripts.deploy.runtime_ctl status
python -m scripts.deploy.runtime_ctl stop
```

`GET /api/health` 应返回 HTTP 200 且 `ok=true`。

## 5. 代码约定

- 核心算法文件只依赖 numpy/scipy；PyWavelets/PyEMD/vmdpy 等可选依赖在函数内延迟导入。
- 独立命令统一放在 `scripts/<类别>/`，通过 `python -m scripts.<类别>.<模块>` 运行；
  不在仓库根目录新增一次性 Python 脚本。
- 部署相关文档放在 `deploy/`，运行控制命令统一放入 `scripts/deploy/`。
- 注释与 docstring 使用中文，说明“输入 / 输出 / 原理”。
- 新增或修改算法接口时，需同步更新：
  1. `vibroacoustic/__init__.py` 的平铺导出；
  2. `webapp/catalog.py` 的 `ALGORITHMS` 目录与 `BRIEFS` 简要陈述；
  3. `docs/design/interface-and-analysis-report.md`。
- 前端保持 `index.html` / `style.css` / `app.js` 三件套的相对路径与深色主题风格。

## 6. Web 前端绘图约定

- 谱图（功率谱/包络谱/阶次谱）纵轴默认对数；纯 FFT 幅度谱（DFT/FFT/rFFT）默认线性。
- 波形类结果只显示开头可读窗口（合成信号 500 点、真实数据 5000 点），并在摘要标注。
- 输入信号过长时自动安全截断，并在摘要标注“已截断”。
- 时频热力图频率轴高频在上，幅度取对数色阶。
- 新增算法时在 `catalog.py` 中同时补 `ALGORITHMS` 条目与 `BRIEFS` 简要陈述。

## 7. 提交前检查清单

- [ ] `python -m py_compile vibroacoustic/*.py webapp/*.py` 通过
- [ ] 相关算法模块自测通过
- [ ] `node --check webapp/static/app.js` 通过
- [ ] 若改接口：`docs/design/interface-and-analysis-report.md` 与 `webapp/catalog.py` 已同步
- [ ] `git status` 确认没有把 `数据/`、`results/` 等大文件加入
- [ ] 提交信息使用约定式前缀
