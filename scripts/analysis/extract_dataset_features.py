# -*- coding: utf-8 -*-
"""批量提取数据集特征 + 简单分类演示。

对放散7 中 8 个明确标注的文件（正常 / 泄漏）：
1. 逐文件提取 26 维特征；
2. 写入 results/放散7_26维特征.csv；
3. 用决策树桩（深度 1）做留一交叉验证（LOO），
   输出准确率、混淆矩阵、可解释的单阈值规则和最具有区分度的特征。

用法：
    python -m scripts.analysis.extract_dataset_features
    python -m scripts.analysis.extract_dataset_features --max-rows 100000
"""
import argparse
import csv
import os
import sys
import warnings

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
warnings.filterwarnings("ignore", category=DeprecationWarning)

from vibroacoustic.features import FEATURE_NAMES, extract_features
from vibroacoustic.pipeline import load_signal, read_meta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# 与 compare_features.py 保持一致，避免标签口径不一致
FILES = [
    ("正常", "数据/old_files/放散7/底噪/VK2026731155713.csv"),
    ("正常", "数据/old_files/放散7/底噪/VK2026731155731.csv"),
    ("正常", "数据/old_files/放散7/稳压-3KPA.csv"),
    ("泄漏", "数据/old_files/放散7/放-2.7KPA.csv"),
    ("泄漏", "数据/old_files/放散7/放2-2.7KPA.csv"),
    ("泄漏", "数据/old_files/放散7/放3-3KPA.csv"),
    ("泄漏", "数据/old_files/放散7/放2-3KPA.csv"),
    ("泄漏", "数据/old_files/放散7/放-3KPA.csv"),
]


def build_feature_table(files, max_rows):
    rows = []
    for label, rel in files:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            print("跳过（不存在）:", rel)
            continue
        fs = float(read_meta(path)["fs"])
        x = load_signal(path, max_rows=max_rows)
        feats = extract_features(x, fs)
        row = {"label": label, "file": os.path.basename(path)}
        row.update(feats)
        rows.append(row)
        print("完成:", label, "->", row["file"], "n=%d" % len(x))
    return rows


def save_csv(rows, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fields = ["label", "file"] + FEATURE_NAMES
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    print("特征表已写入:", out_path)


def train_and_evaluate(rows):
    """决策树桩（深度 1）+ 留一交叉验证，输出可解释的单阈值规则。"""
    warnings.simplefilter("ignore")
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.metrics import accuracy_score, confusion_matrix
    from sklearn.model_selection import LeaveOneOut, cross_val_predict
    from sklearn.preprocessing import StandardScaler

    X = np.array([[r[k] for k in FEATURE_NAMES] for r in rows], dtype=np.float64)
    y = np.array([1 if r["label"] == "泄漏" else 0 for r in rows], dtype=int)
    model = DecisionTreeClassifier(max_depth=1, random_state=0)
    pred = cross_val_predict(model, X, y, cv=LeaveOneOut())
    acc = accuracy_score(y, pred)
    cm = confusion_matrix(y, pred)
    print("\n===== 简单分类器（留一交叉验证）=====")
    print("样本数: %d（正常 %d / 泄漏 %d）" % (len(y), int(np.sum(y == 0)), int(np.sum(y == 1))))
    print("LOO 准确率: %.3f" % acc)
    print("混淆矩阵（行=真实[正常,泄漏]，列=预测[正常,泄漏]）:")
    print(cm)

    # 全量拟合一次，输出可解释的单阈值规则
    model.fit(X, y)
    fidx = int(model.tree_.feature[0])
    thr = float(model.tree_.threshold[0])
    left = int(np.argmax(model.tree_.value[1][0]))
    right = int(np.argmax(model.tree_.value[2][0]))
    names = {0: "正常", 1: "泄漏"}
    print("\n判别规则：")
    print("  %s <= %.6g  →  %s" % (FEATURE_NAMES[fidx], thr, names[left]))
    print("  %s >  %.6g  →  %s" % (FEATURE_NAMES[fidx], thr, names[right]))

    # 标准化后的类间均值差，作为特征区分度排序
    scaler = StandardScaler().fit(X)
    Xs = scaler.transform(X)
    diff = np.abs(Xs[y == 1].mean(axis=0) - Xs[y == 0].mean(axis=0))
    order = np.argsort(-diff)[:10]
    print("\n最具区分度的特征（标准化类间均值差）:")
    for i in order:
        print("  %-20s %.3f" % (FEATURE_NAMES[i], diff[i]))
    print("\n注意：只有 8 个文件，LOO 结果仅用于流程演示，正式结论需要更多数据。")


def main():
    parser = argparse.ArgumentParser(description="批量提取放散7特征并做简单分类")
    parser.add_argument("--max-rows", type=int, default=200000,
                        help="每个文件最多读取的数据行数（默认 200000）")
    parser.add_argument("--out", default=os.path.join(ROOT, "results", "放散7_26维特征.csv"),
                        help="特征表输出路径")
    args = parser.parse_args()

    rows = build_feature_table(FILES, args.max_rows)
    if not rows:
        print("没有可用的数据文件，请确认 数据/放散7 存在。")
        return
    save_csv(rows, args.out)
    train_and_evaluate(rows)


if __name__ == "__main__":
    main()
