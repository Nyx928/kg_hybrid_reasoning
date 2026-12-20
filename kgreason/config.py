"""项目级的路径、时区和配置读取。"""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 密钥文件放在仓库目录之外，由本人填写；读取时显式指定这个路径。
ENV_PATH = Path(r"D:\人工智能论文\.env")

DATA_DIR = PROJECT_ROOT / "data"                 # 原始数据集（下载来的，按不可信数据处理）
RESULTS_DIR = PROJECT_ROOT / "results"           # 实验结果和 API 存档
FIGURES_DIR = PROJECT_ROOT / "figures"           # 论文图表
ARCHIVE_DIR = RESULTS_DIR / "api_archive"        # 每次请求和响应的原样存档
CACHE_PATH = RESULTS_DIR / "llm_cache.sqlite"    # 按内容缓存大模型的判断结果

# 本人同意的 API 总预算（人民币元）。按时段价累计（法定节假日按高峰价算），到这个数就不再发送请求。
BUDGET_CAP_CNY = 20.0

ENV_KEYS = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")

BJT = timezone(timedelta(hours=8))


def now_bj() -> datetime:
    return datetime.now(BJT)


def load_env(path: str | Path | None = None) -> dict[str, str]:
    """读取 .env（utf-8-sig，兼容带 BOM 的文件）。缺任何一项都直接报错，报错信息不含取值。"""
    path = Path(path) if path is not None else ENV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"找不到配置文件：{path}")
    cfg: dict[str, str] = {}
    with io.open(path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in ENV_KEYS if not cfg.get(k)]
    if missing:
        raise ValueError(f"{path} 里这些配置项是空的：{', '.join(missing)}")
    return cfg
