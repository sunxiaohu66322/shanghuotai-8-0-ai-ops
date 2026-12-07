# -*- coding: utf-8 -*-
"""上货台启动引导 —— run.pyw（开发/直跑）和打包后的 上货台.exe 共用这一段。

为什么要这个文件（任务栏那条需求）：
    Windows 任务栏按钮的身份是 **进程的 AppUserModelID**，不是窗口标题。
    用 pythonw.exe 跑脚本时，Windows 眼里这个进程就是 pythonw.exe，
    于是 ① 图标显示成 Python ② 右键「固定到任务栏」钉住的是 pythonw.exe，
    再点它启动的是「空参数的 pythonw」，什么都不会开。
    这里做两件事把它掰正：
        1) SetCurrentProcessExplicitAppUserModelID —— 给进程一个自己的身份
        2) QApplication.setWindowIcon —— 给窗口/任务栏一个自己的图标
    打包成真 exe（PyInstaller）之后，Windows 默认就用 exe 路径当身份，
    固定到任务栏跟微信、记事本这类普通程序完全一样。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

APP_ID = "YG.ShangHuoTai.0.5.2"
ICON_NAME = "上货台.ico"


def set_app_id(app_id: str = APP_ID) -> bool:
    """给当前进程一个独立的 AppUserModelID（失败不致命）。"""
    try:
        import ctypes
        from ctypes import wintypes

        fn = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        fn.argtypes = [wintypes.LPCWSTR]
        fn.restype = ctypes.c_long
        return fn(app_id) == 0
    except Exception:
        return False


def get_app_id() -> str | None:
    """读回当前进程的 AppUserModelID（自检用）。"""
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(512)
        n = wintypes.DWORD(0)
        rc = ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(
            ctypes.byref(buf), ctypes.byref(n)
        )
        if rc != 0:
            return None
        return buf.value or None
    except Exception:
        return None


def icon_path() -> Path | None:
    """找图标：打包后在 _MEIPASS/app/assets，直跑在 上货台/app/assets。"""
    try:
        from . import paths
        for c in (paths.ASSETS / ICON_NAME, paths.ROOT / "app" / "assets" / ICON_NAME):
            if c.exists():
                return c
    except Exception:
        pass
    return None


def ensure_on_primary(win) -> None:
    """把窗口拉回主屏可见区域（2026-12-06 主人报「双击了启动不了」的根因修复）。

    多显示器下 Windows 会把新窗口放到「前台程序所在的那块屏」。当时 Chrome 在副屏，
    上货台就被最大化开到 DISPLAY2（物理 1912,217 / 1936x1015），主屏一个窗口都没有，
    表现出来就是「点了没反应、根本启动不了」。这里在 show() 之后校正一次：
    只要窗口没有完整落在主屏工作区内，就居中到主屏。
    """
    try:
        from PyQt6.QtWidgets import QApplication

        scr = QApplication.primaryScreen()
        if scr is None:
            return
        avail = scr.availableGeometry()
        fg = win.frameGeometry()
        if avail.contains(fg):
            return
        fg.moveCenter(avail.center())
        win.move(fg.topLeft())
    except Exception:                              # noqa: BLE001
        pass


def loading_tip():
    """启动提示窗：MainWindow 构造期间屏幕上先有个东西。

    2026-12-06 主人反馈「双击了根本启动不了」——实测窗口构造要读商品库
    （1400+ 商品 / 8 万张图），没提示时屏幕上黑着，看起来就是启动失败。
    """
    try:
        from PyQt6.QtCore import Qt as _Q
        from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

        app = QApplication.instance()
        w = QWidget(None, _Q.WindowType.SplashScreen | _Q.WindowType.FramelessWindowHint)
        w.setStyleSheet("background:#12161f;border:1px solid #33405c;border-radius:8px;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(30, 22, 30, 22)
        t1 = QLabel("上货台 正在载入…")
        t1.setStyleSheet("color:#eaf0ff;font-size:15px;font-weight:600;")
        t2 = QLabel("正在读商品库（1400+ 商品 / 8 万张图），请稍等十几秒")
        t2.setStyleSheet("color:#93a2c4;font-size:11.5px;")
        lay.addWidget(t1)
        lay.addWidget(t2)
        w.adjustSize()
        if app is not None:
            scr = app.primaryScreen()
            if scr is not None:
                g = scr.availableGeometry()
                w.move(g.center().x() - w.width() // 2,
                       g.center().y() - w.height() // 2)
        w.show()
        app.processEvents() if app is not None else None
        return w
    except Exception:                              # noqa: BLE001
        return None


def _env_probe() -> None:
    """启动即写 data/ocr_env.json：用的是哪个 Python、OCR 依赖齐不齐。

    2026-12-07 实测事故：用系统 Python313 启动（缺 cv2/pyclipper），
    图片层整层 SKIP，CPU 占用低、GPU 不动，而且界面上看不出来。
    这里在**启动那一刻**就把事实落盘，总管理页（19301）能立刻显示。
    """
    try:
        import importlib.util as ilu
        import json
        import sys
        from pathlib import Path
        d = {"python": sys.executable, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        for m in ("cv2", "pyclipper", "numpy", "onnxruntime"):
            try:
                d[m] = bool(ilu.find_spec(m))
            except Exception:              # noqa: BLE001
                d[m] = False
        d["ok"] = all(d.get(k) for k in ("cv2", "pyclipper", "numpy", "onnxruntime"))
        root = Path(__file__).resolve().parent.parent
        f = root / "data" / "ocr_env.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:                      # noqa: BLE001
        pass


def main() -> int:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    # ★ 6.0 内嵌浏览器（QtWebEngine）的硬要求：QtWebEngineWidgets 必须在
    #   QApplication **之前**被导入（或至少设好 AA_ShareOpenGLContexts），
    #   否则等到 6.0 页签懒加载时再 import 会抛
    #   「QtWebEngineWidgets must be imported ... before a QCoreApplication instance is created」。
    #   这里提前设一次；没装 WebEngine 时静默跳过，6.0 页签自己会显示提示。
    try:
        from PyQt6.QtCore import Qt as _Qt
        QApplication.setAttribute(_Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    except Exception:                              # noqa: BLE001
        pass
    try:
        from PyQt6 import QtWebEngineWidgets   # noqa: F401
    except Exception:                              # noqa: BLE001
        pass

    # ★ 崩溃守夜器：必须最早装（在 QApplication 之前），
    #   否则启动阶段的崩溃又会无声消失。见 app\crashguard.py 顶部说明。
    from . import crashguard
    _crash = crashguard.install()
    _env_probe()

    from . import theme
    from .ui.main_window import MainWindow

    # 只有在「非打包」直跑时才设显式 AppID。
    # 打包成真 exe 后不要设：Windows 会用 exe 路径当身份，
    # 这样「固定到任务栏」的快捷方式和运行中的窗口会自动合并成一个按钮；
    # 一旦设了显式 AppID 而快捷方式里没写同一个值，就会出现两个按钮。
    if not getattr(sys, "frozen", False):
        set_app_id()

    # ★ 解释器兜底（2026-12-07）：依赖不全就别装成正常运行 ——
    #   之前用系统 Python313 启动时，引擎整层 SKIP，界面看起来正常，
    #   实际 CPU 18%、GPU 不动、看不出哪里错。这里直接弹窗并退出。
    try:
        import importlib.util as _ilu
        _miss = [m for m in ("cv2", "pyclipper", "numpy", "onnxruntime")
                 if _ilu.find_spec(m) is None]
    except Exception:                          # noqa: BLE001
        _miss = []
    if _miss:
        from PyQt6.QtWidgets import QApplication as _QA, QMessageBox as _MB
        _a = _QA(sys.argv)
        _MB.critical(None, "上货台 · 解释器不对",
                     "当前解释器缺：%s\n\n这个窗口不能用来跑识别。\n"
                     "请关闭后用桌面「上货台（源码版）」快捷方式启动。\n\n"
                     "python = %s" % ("、".join(_miss), sys.executable))
        return 2

    app = QApplication(sys.argv)
    app.setApplicationName("上货台")
    # 不要设 setApplicationDisplayName —— 它会被 Qt 自动拼到窗口标题后面，
    # 变成「上货台 v0.5.2 - 上货台」，难看。
    app.setOrganizationName("YG")
    ic = icon_path()
    if ic:
        app.setWindowIcon(QIcon(str(ic)))
    app.setStyleSheet(theme.STYLE)

    tip = loading_tip()
    win = MainWindow()
    win.resize(theme.DEFAULT_W, theme.DEFAULT_H)
    win.show()
    ensure_on_primary(win)
    if tip is not None:
        try:
            tip.close()
            tip.deleteLater()
        except Exception:                          # noqa: BLE001
            pass
    try:
        crashguard.beat("主窗口已显示，等待用户操作")
    except Exception:                              # noqa: BLE001
        pass
    return app.exec()
