"""
FilePulse 安装配置 / FilePulse Setup Configuration
"""

from setuptools import setup, find_packages

# 读取长描述 / Read long description
with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="filepulse",
    version="1.0.0",
    author="FilePulse Team",
    author_email="filepulse@example.com",
    description="Lightweight local file intelligent change detection and auto sync engine",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/example/filepulse",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: System :: Filesystems",
        "Topic :: Utilities",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.8",
    entry_points={
        "console_scripts": [
            "filepulse=filepulse.cli:main",
        ],
    },
)
