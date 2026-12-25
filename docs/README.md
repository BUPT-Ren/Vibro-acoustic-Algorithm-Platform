# 项目文档

本目录集中存放调研、设计、应用场景和阶段成果。根目录只保留项目 README 与
开发规范，算法包、Web 应用和辅助脚本的说明仍放在各自目录。

## 调研与文献

| 文档 | 内容 |
| --- | --- |
| [全频振动传感器故障信号增强与智能识别算法调研](research/full-band-vibration-sensors.md) | 从谱增强、特征提取到机器学习识别的完整技术路线 |
| [声振传感器产品线算法前期调研与文献综述](research/sensor-algorithms-literature-review.md) | 9 类产品线的信号特点、适用算法和公开文献 |
| [信号处理算法开源实现整理](research/open-source-algorithm-survey.md) | 去噪、谱增强、时频分解和特征算法的开源实现索引 |
| [管道泄漏声振检测文献方法提取与接口覆盖分析](research/leak-detection-method-gap-analysis.md) | 文献方法逐篇提取，对照接口识别算法缺口与优先级（后续已落地 5 个高可行接口） |
| [泄漏候选算法离线筛选实验](research/leak-detection-offline-screening.md) | 在蚌埠/山东真实数据上对比 WPT、LMD、HHT、相干/GCC 和 PSD 基线评分 |
| [高可行性泄漏算法重点复核](research/leak-detection-feasible-algorithm-validation.md) | 63 个文件、双时间窗复核 WPT、LMD、HHT、PSD 与相干 GCC 稳定性 |

## 设计与应用

| 文档 | 内容 |
| --- | --- |
| [接口说明与分析报告](design/interface-and-analysis-report.md) | Python API、参数、输出和真实数据验证结果 |
| [算法流程图](design/algorithm-flowcharts.md) | 每个公开接口的 Mermaid 流程图 |
| [算法应用场景速查](design/application-scenarios.md) | 管道与旋转设备场景下的算法选择 |
| [全栈项目完善过程与阶段总结](design/fullstack-project-evolution.md) | 从算法库到 Web 工作台、批处理、数据库和容器部署的完整演进记录 |

## 阶段成果

| 文档 | 内容 |
| --- | --- |
| [项目成果与结论汇总](results/project-outcomes.md) | 调研、实现、验证和阶段性结论 |

## 其他说明

- [项目主页](../README.md)
- [算法包说明](../vibroacoustic/README.md)
- [Web 工作台说明](../webapp/README.md)
- [辅助脚本说明](../scripts/README.md)
- [算法数学推导](../notes/算法数学推导/README.md)
