# -*- coding: utf-8 -*-
"""上货台启动器（双击这个文件即可）。

以前没有独立入口 —— 每次都是靠外部命令 `pythonw -m app...` 拉起来，
所以一换会话就找不到怎么启动。这里固定下来：
    F:\\pyenvs\\douyin\\Scripts\\pythonw.exe 上货台\\run.pyw
用 .pyw 结尾 = 不开控制台窗口，双击不闪黑框。

注意：直跑这个文件时，Windows 任务栏显示的是 pythonw.exe 的身份。
要「固定到任务栏」并显示自己的图标，请用打包出来的 上货台.exe（同目录 dist\\上货台\\）。
两条入口共用 app\\boot.py，行为完全一致。
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 2026-12-07 事故兜底：用错解释器（系统 Python313 没有 cv2/pyclipper）时，
#   引擎会整层 SKIP，表现成「CPU 占用低、GPU 不动、看不出哪里错」。
#   这里在 import 任何业务代码之前先自查依赖，缺了就**用正确的解释器把自己重启一次**。
_VENV = r"F:\pyenvs\douyin\Scripts\pythonw.exe"


def _deps_ok() -> bool:
    try:
        import importlib.util as _ilu
        return all(_ilu.find_spec(m) is not None
                   for m in ("cv2", "pyclipper", "numpy", "onnxruntime"))
    except Exception:                      # noqa: BLE001
        return False


if not os.environ.get("SHT_REEXEC") and not _deps_ok() and os.path.isfile(_VENV) \
        and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(os.path.abspath(_VENV)):
    os.environ["SHT_REEXEC"] = "1"
    kw = {"cwd": str(HERE), "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        subprocess.Popen([_VENV, str(Path(__file__).resolve())], **kw)
        sys.exit(0)
    except Exception:                      # noqa: BLE001
        pass
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from app import boot  # noqa: E402


if __name__ == "__main__":
    sys.exit(boot.main())
