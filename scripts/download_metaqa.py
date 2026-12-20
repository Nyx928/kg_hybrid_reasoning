"""下载 MetaQA 的文本数据（vanilla 版）到一个独立目录，并逐个文件核对大小和 SHA-256。

数据来源是第三方转存的副本。官方只通过 Google Drive 发布，本机访问不了 Drive。
    主来源  GitHub  fil2405/multi-hop-kgqa-pra 的 src/dataset_raw_KG/
            （三个跳数的 qa 和 qtype 文件、kb.txt，以及随包的官方 LICENSE.txt 和 README.txt）
    备用    hf-mirror  camazlucas/MetaQA（kb 和 qa 文件）
核对依据：这些文件在多个仓库里同名同内容（git blob 哈希一致，核对记录见 data/metaqa_provenance.json）；
下表的大小取自 GitHub API 的结果，SHA-256 是首次下载核对后固定下来的。
官方 README / LICENSE 另外从 yuyuz/MetaQA 原仓库取一份放在一起对照。

下载来的文件按不可信数据处理：只放在 data/metaqa_raw/ 里，不在这个目录里运行解释器，
后续解析由 prepare 脚本在别的目录完成。出处和核对结果写到 data/metaqa_provenance.json（进仓库）。
用法：python -I scripts/download_metaqa.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import hashlib
import ipaddress
import json
import socket
import time
from urllib.parse import urljoin, urlsplit

import httpx

from kgreason.config import DATA_DIR, PROJECT_ROOT, now_bj
from kgreason.datasets import ensure_dir

ALLOWED_HOSTS = {"raw.githubusercontent.com", "hf-mirror.com", "cas-bridge.xethub.hf.co"}
GH_BASE = "https://raw.githubusercontent.com/fil2405/multi-hop-kgqa-pra/main/src/dataset_raw_KG/"
HF_BASE = "https://hf-mirror.com/datasets/camazlucas/MetaQA/resolve/main/"
OFFICIAL_BASE = "https://raw.githubusercontent.com/yuyuz/MetaQA/master/"
RAW_DIR = DATA_DIR / "metaqa_raw"

# (相对路径, 字节数, SHA-256, hf-mirror 上的路径或 None)。SHA-256 是 2026-12-20 首次下载、
# 与其它仓库里的同名文件核对一致后固定下来的。
FILES = [
    ("kb.txt", 5220771, "9b4d3b3066266075ad1577b4beed68e6e112e76e1a29ed2cb00a2896d2b792af", "kb/kb.txt"),
    ("1-hop/vanilla/qa_train.txt", 6496601, "bd2ab48b2672232785f7ed2983c892f41f2afe4f5ff4cb0e5f80e29e99b46d44", "1-hop/vanilla/qa_train.txt"),
    ("1-hop/vanilla/qa_dev.txt", 673670, "3c68fa73a14d9b9616e49f08e2d8b65e024af417708306874fe4d398634620d3", "1-hop/vanilla/qa_dev.txt"),
    ("1-hop/vanilla/qa_test.txt", 675227, "c57e9c2c4c05e5eec4503460042c09bfa3e80ea1a5ecaf361c92dd81d6c7bece", "1-hop/vanilla/qa_test.txt"),
    ("1-hop/qa_train_qtype.txt", 1494465, "fd5a0b24c6d249b51990f56b170fe38b9052f90370fd3dde6f70b599999086ec", None),
    ("1-hop/qa_dev_qtype.txt", 155425, "43c660806c1ba17ead85a34a60b39c8cd965db943a801355963974f9e122d3b8", None),
    ("1-hop/qa_test_qtype.txt", 154556, "6390ded9d7b7e56f95af96429b38e98ee14c5a617963dc69f396c8cc4f6ff64d", None),
    ("2-hop/vanilla/qa_train.txt", 17250659, "f141e24f4d04aac7b32a9c6820ca9806bb49cabb2ca213066b992ed4f1fafeae", "2-hop/vanilla/qa_train.txt"),
    ("2-hop/vanilla/qa_dev.txt", 2183998, "a713ae6b4a7cdccfdda57ac99092f4114a1f8b0c4ba51b4466a15496a4ff6fbd", "2-hop/vanilla/qa_dev.txt"),
    ("2-hop/vanilla/qa_test.txt", 2150912, "b1c4f1ad77f34a27e0e5a13c08b436c6f4c9a49dccd8d43639a569ee5cd906a1", "2-hop/vanilla/qa_test.txt"),
    ("2-hop/qa_train_qtype.txt", 3037836, "f22308d7daa6c152530156aec8966a25e163263938a838e09d17861f643e2816", None),
    ("2-hop/qa_dev_qtype.txt", 379966, "e3936971b096954cfa965f5b8747fe4fa5b3b762f9fe63796d33df0f291ddfdd", None),
    ("2-hop/qa_test_qtype.txt", 379927, "660b87183f3d21f3f64eaa5bcd12036124662e518a3958b5c47389a11e980210", None),
    ("3-hop/vanilla/qa_train.txt", 26427148, "5760a90c36e242b5be1304dd80a46c4c3a84f3d35ffb083276096248af144f62", "3-hop/vanilla/qa_train.txt"),
    ("3-hop/vanilla/qa_dev.txt", 3274801, "c638b99f97db93112f7a9ceec47675066cc9efc93b7ecd43e22c54ab531741d9", "3-hop/vanilla/qa_dev.txt"),
    ("3-hop/vanilla/qa_test.txt", 3328337, "f4c2a801f864e80e809655a20b4b8c9904f4a2885a7f23850b2fabd8d38a6540", "3-hop/vanilla/qa_test.txt"),
    ("3-hop/qa_train_qtype.txt", 4004245, "47c2a264e8f5380923a5ddec8539a44f01781636e2e2e8e039207197f62478fe", None),
    ("3-hop/qa_dev_qtype.txt", 500330, "8734c5f528c81b39e459ded4ef4e99cf5e41e0d95c81ab90d3197ebcdd0bb687", None),
    ("3-hop/qa_test_qtype.txt", 500798, "08dce72050b7d1e6271772b5d0066e2b14a00d6c64062a7d24d1f580e94f0e93", None),
]
# 这些文件在其它仓库里的 git blob 哈希（GitHub API 给出的值）。2026-12-20 下载后用 git hash-object
# 逐个核对过，19 个全部一致。脚本本身不计算 git blob 哈希，这里只作对照记录。
GIT_BLOB_SHA1_REFERENCE = {
    "kb.txt": "a43fa7ca5e6894236556f2984764070c4ca5562b",
    "1-hop/vanilla/qa_train.txt": "f757725519fc2008249fdb528a9f819bda708276",
    "1-hop/vanilla/qa_dev.txt": "fdf957c9704ba0c1c20ca681a5551f4ed3157137",
    "1-hop/vanilla/qa_test.txt": "11e49a35345a80b1d4ef0b5b90dc0abaa4034e52",
    "1-hop/qa_train_qtype.txt": "593d30a6f7e6440d63823b72e0580f190bcfc62c",
    "1-hop/qa_dev_qtype.txt": "fde88f68d93f6e1a8be860b857aac8c1ca1601ac",
    "1-hop/qa_test_qtype.txt": "eddf9f341ade9b107d0c66ed759c7ec3b56e5d94",
    "2-hop/vanilla/qa_train.txt": "c9a06f74101f3b520cc56a8286fcadb316055a0f",
    "2-hop/vanilla/qa_dev.txt": "00cb1a9de04af5c1395504e5d7c8ac70b6e058b9",
    "2-hop/vanilla/qa_test.txt": "fed0fbbc3aa1dcd01ffa0920a701710bfdef26f6",
    "2-hop/qa_train_qtype.txt": "236b2bedde52b45b315bf547bc91009eb0328ca1",
    "2-hop/qa_dev_qtype.txt": "144a5c885e63cb113aa660737eb1b1b2b38eac73",
    "2-hop/qa_test_qtype.txt": "76285221f9dead67d7fe33b05fba00329b1f367b",
    "3-hop/vanilla/qa_train.txt": "09ab5c5754a4f67dd6a8b4ae55259b2f209dd09f",
    "3-hop/vanilla/qa_dev.txt": "25a726639c5056995c2499645467701e509eb3c9",
    "3-hop/vanilla/qa_test.txt": "5784d0c3477b579fe6bf64b0845c962f4329e8c4",
    "3-hop/qa_train_qtype.txt": "5833a8a34638981fefcb9532beebb1ed872be37f",
    "3-hop/qa_dev_qtype.txt": "c5c66b4dd42d2e46bfcca464976572f366828bdb",
    "3-hop/qa_test_qtype.txt": "be882ecee8fc74b1958223a78c0a0ef544a56639",
}
# 没有已知哈希、只作对照的文本文件：(保存名, URL)
EXTRA = [
    ("LICENSE.txt", GH_BASE + "LICENSE.txt"),
    ("README.txt", GH_BASE + "README.txt"),
    ("official_LICENSE.txt", OFFICIAL_BASE + "LICENSE.txt"),
    ("official_README.md", OFFICIAL_BASE + "README.md"),
]


def check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError(f"只允许 https：{url}")
    if parts.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"主机不在允许列表里：{parts.hostname}")
    for info in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError(f"{parts.hostname} 解析到了非公网地址：{ip}")


class NotFound(RuntimeError):
    """地址不存在，换下一个来源，不重试。"""


def fetch(url: str, attempts: int = 6) -> bytes:
    """取回 url 的内容。重定向只允许跳到白名单里的主机。失败按次数退避重试。"""
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            with httpx.Client(timeout=httpx.Timeout(connect=15.0, read=180.0, write=30.0, pool=30.0),
                              follow_redirects=False) as client:
                cur = url
                for _hop in range(6):
                    check_url(cur)
                    with client.stream("GET", cur) as r:
                        if r.status_code in (301, 302, 303, 307, 308):
                            cur = urljoin(cur, r.headers.get("location", ""))
                            continue
                        if r.status_code == 404:
                            raise NotFound(f"地址不存在（404）：{cur}")   # 不重试
                        r.raise_for_status()
                        return b"".join(r.iter_bytes(1 << 16))
                raise RuntimeError("重定向次数过多")
        except NotFound as exc:
            raise
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            last = exc
            time.sleep(3.0 * (attempt + 1))
    raise RuntimeError(f"下载失败：{url}（{last}）")


def main() -> None:
    ensure_dir(RAW_DIR)
    records = []
    for (rel, size, sha, hf_path) in FILES:
        dest = RAW_DIR / rel
        fresh = dest.is_file() and dest.stat().st_size == size and (sha is None or hashlib.sha256(dest.read_bytes()).hexdigest() == sha)
        if not fresh:
            urls = ([HF_BASE + hf_path] if hf_path else []) + [GH_BASE + rel]
            data, source = None, None
            for url in urls:
                try:
                    data, source = fetch(url), url
                    break
                except RuntimeError as exc:
                    print("  失败：", exc)
            if data is None:
                raise SystemExit(f"拿不到 {rel}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        else:
            source = "已有文件"
        data = dest.read_bytes()
        got_sha = hashlib.sha256(data).hexdigest()
        ok = len(data) == size and (sha is None or got_sha == sha)
        records.append({"path": rel, "bytes": len(data), "expected_bytes": size, "sha256": got_sha,
                        "expected_sha256": sha, "match": ok, "source": source,
                        "git_blob_sha1_in_other_repos": GIT_BLOB_SHA1_REFERENCE[rel],
                        "git_blob_verified_with": "git hash-object，2026-12-20"})
        print(f"{'一致' if ok else '不一致'}  {rel}  {len(data)} 字节  sha256 {got_sha[:16]}")

    for (name, url) in EXTRA:
        dest = RAW_DIR / name
        if not dest.is_file():
            dest.write_bytes(fetch(url))
        data = dest.read_bytes()
        records.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                        "source": url, "note": "对照用的文本"})
        print(f"取到    {name}  {len(data)} 字节")

    same_license = (RAW_DIR / "LICENSE.txt").read_bytes() == (RAW_DIR / "official_LICENSE.txt").read_bytes()
    print("转存包里的 LICENSE.txt 与原仓库的一致：", same_license)

    out = PROJECT_ROOT / "data" / "metaqa_provenance.json"
    out.write_text(json.dumps({
        "dataset": "MetaQA (1-hop / 2-hop / 3-hop, vanilla text version)",
        "original_release": {
            "repo": "https://github.com/yuyuz/MetaQA",
            "data_location": "Google Drive folder 0B-36Uca2AvwhTWVFSUZqRXVtbUE (本机访问不了)",
            "license": "CC BY 3.0 Unported (LICENSE.txt)",
            "paper": "Zhang, Dai, Kozareva, Smola, Song. Variational Reasoning for Question Answering with Knowledge Graph. AAAI 2018.",
        },
        "mirror_used": {
            "primary": GH_BASE,
            "fallback": HF_BASE,
            "note": "第三方转存副本；逐文件核对，与 microsoft/Readi、zjunlp/AutoKG、navidmdn/logic_based_qa 等仓库里的同名文件一致",
        },
        "downloaded_at_bjt": now_bj().isoformat(timespec="seconds"),
        "raw_dir": "data/metaqa_raw",
        "license_text_in_mirror_matches_official": same_license,
        "files": records,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    bad = [r["path"] for r in records if r.get("match") is False]
    print("不一致的文件：", bad or "无")
    print("出处记录已写入", out)
    if bad:
        raise SystemExit("有文件和核对值不一致，不能使用")


if __name__ == "__main__":
    main()
