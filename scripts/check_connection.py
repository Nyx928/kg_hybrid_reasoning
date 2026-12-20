"""连通性检查：调用 DeepSeek 的列模型接口，确认地址、key 和模型名可用。

这个接口只返回模型元数据，不生成 token，不产生费用。
结果写到 results/connection_check.json，里面不含 key。
用法：python -I scripts/check_connection.py [--env 路径]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import json

from kgreason.config import ENV_PATH, RESULTS_DIR, load_env, now_bj
from kgreason.llm import list_models, validate_base_url


def main() -> None:
    ap = argparse.ArgumentParser(description="连通性检查（列模型接口，不产生 token 费用）")
    ap.add_argument("--env", default=str(ENV_PATH), help=".env 的路径")
    args = ap.parse_args()

    cfg = load_env(args.env)
    result = list_models(cfg)
    payload = result["response"]
    model_ids = [m.get("id") for m in payload.get("data", [])] if isinstance(payload, dict) else []
    out = {
        "checked_at_bjt": now_bj().isoformat(timespec="seconds"),
        "base_url": validate_base_url(cfg["LLM_BASE_URL"]),
        "env_model": cfg["LLM_MODEL"],
        "http_status": result["http_status"],
        "latency_s": result["latency_s"],
        "model_ids": model_ids,
        "env_model_listed": cfg["LLM_MODEL"] in model_ids,
        "note": "GET /models 只列出模型元数据，不产生 token 费用",
        "response": payload,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "connection_check.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"检查时间（北京时间）：{out['checked_at_bjt']}")
    print(f"地址：{out['base_url']}  HTTP {out['http_status']}  耗时 {out['latency_s']} s")
    print(f"接口返回的模型：{model_ids}")
    print(f".env 里的模型 {out['env_model']} 在列表里：{out['env_model_listed']}")
    print(f"结果已写入 {out_path}")


if __name__ == "__main__":
    main()
