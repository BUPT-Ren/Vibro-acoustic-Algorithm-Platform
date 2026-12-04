# -*- coding: utf-8 -*-
"""vibroacoustic 包的构建配置。"""
import os

from setuptools import find_packages, setup

HERE = os.path.abspath(os.path.dirname(__file__))


def _read(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as f:
        return f.read()


setup(
    name="vibroacoustic",
    version="0.1.0",
    description="声振一体化传感器信号处理算法库（去噪、谱增强与解调、时频分解、阶比分析）",
    long_description=_read("README.md"),
    long_description_content_type="text/markdown",
    packages=find_packages(include=("vibroacoustic", "vibroacoustic.*")),
    include_package_data=True,
    python_requires=">=3.7",
    install_requires=["numpy>=1.19", "scipy>=1.5"],
    extras_require={
        "wavelet": ["PyWavelets>=1.1"],
        "emd": ["EMD-signal>=0.6"],
        "vmd": ["vmdpy"],
        "pipeline": ["pandas>=0.25", "matplotlib>=3.1"],
        "full": [
            "PyWavelets>=1.1",
            "EMD-signal>=0.6",
            "vmdpy",
            "pandas>=0.25",
            "matplotlib>=3.1",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.7",
        "Operating System :: OS Independent",
    ],
    zip_safe=False,
)
