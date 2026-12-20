"""演示系统的启动脚本。在项目根目录执行：

    .venv\\Scripts\\python.exe -I scripts\\demo.py [--port 8000]

然后在本机浏览器打开 http://127.0.0.1:8000 。只监听 127.0.0.1，局域网访问不到。
默认只用内容缓存（results/llm_cache.sqlite），不向大模型发请求；页面上的"现场调用大模型"开关打开后才会真实调用，
每次运行有单独的费用上限（见 app/main.py 的 DEMO_RUN_CAP_CNY）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import argparse

import uvicorn


def main() -> None:
    ap = argparse.ArgumentParser(description="知识图谱混合推理演示系统")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    print(f"演示系统已启动：在浏览器打开 http://127.0.0.1:{args.port} （按 Ctrl+C 停止）", flush=True)
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
