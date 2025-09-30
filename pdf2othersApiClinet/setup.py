#!/usr/bin/env python3
"""
PDF2others API 客户端安装脚本
"""

from setuptools import setup, find_packages
from pathlib import Path

# 读取README文件
readme_file = Path(__file__).parent / "README.md"
if readme_file.exists():
    with open(readme_file, "r", encoding="utf-8") as fh:
        long_description = fh.read()
else:
    long_description = "PDF2others API 命令行客户端，用于批量转换PDF文件"

# 读取requirements文件
requirements_file = Path(__file__).parent / "requirements.txt"
if requirements_file.exists():
    with open(requirements_file, "r", encoding="utf-8") as fh:
        requirements = [
            line.strip() 
            for line in fh 
            if line.strip() and not line.startswith("#")
        ]
else:
    requirements = [
        "requests>=2.31.0",
        "click>=8.1.7",
        "tqdm>=4.66.1",
        "structlog>=23.2.0",
        "colorama>=0.4.6"
    ]

setup(
    name="pdf2others-client",
    version="1.0.0",
    author="PDF2others Team",
    author_email="team@pdf2others.com",
    description="命令行客户端，用于批量转换PDF文件",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/pdf2others/pdf2others-client",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Documentation",
        "Topic :: Text Processing",
        "Topic :: Utilities",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.4.4",
            "pytest-asyncio>=0.21.1",
            "pytest-mock>=3.12.0",
            "black>=23.12.1",
            "flake8>=6.1.0",
            "mypy>=1.8.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "pdf2others-client=src.main:main",
        ],
    },
    include_package_data=True,
    package_data={
        "": ["*.md", "*.txt", "*.yml", "*.yaml"],
    },
    keywords="pdf converter markdown text cli batch processing",
    project_urls={
        "Bug Reports": "https://github.com/pdf2others/pdf2others-client/issues",
        "Source": "https://github.com/pdf2others/pdf2others-client",
    },
)