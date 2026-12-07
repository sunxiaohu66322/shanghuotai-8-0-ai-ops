# -*- coding: utf-8 -*-
"""CPU + GPU 异构 OCR 调度器 —— 共享任务队列，谁快谁多干。

为什么这样设计（2026-12-07 实测，不是按文档猜的）：

    同一批 200 张真实商品图（PP-OCRv6-small）：

        旧引擎 单进程 单张          4.74 张/秒    det 推理 30.9s（73%）
        批量引擎 CPU 单进程         6.47 张/秒    det 推理 30.9s（无改善）
        批量引擎 CUDA 单进程       11.09 张/秒    det 推理  8.6s（3.6 倍）
        v14 并行 16 进程 CPU       约 13 张/秒

    结论：
      · GPU 在 batch=1 时是负收益（DirectML 1.77 / CUDA 1.07 张/秒）；
        只有**批量喂**才划算 —— det 一次 16 张，GPU 才跑得动。
      · 单靠 GPU 仍打不过 16 进程 CPU；要更快只能**两边一起干**。
      · 所以这里不是"分配比例"，而是**共享队列**：GPU 进程和 N 个 CPU 进程
        抢同一个队列，快的自然吃得多，天然按实际吞吐量分配。

显存保护：GPU 批次失败（OOM / CUDA 错误）时自动把 det_batch 减半重试；
仍失败则该 worker 退出并把剩余任务留给 CPU，主流程不中断。
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import queue as _q
import sqlite3
import time

DEFAULT_CHUNK = 4          # 一次领几张图（太大会让 CPU/GPU 之间失衡）

# ---- 准备阶段 / 静默判据（2026-12-07 实测数字，不是拍的）-------------------
# 实测 PIL 逐张 Image.open 读文件头：5.104 ms/张（5000 张 25.5 秒）。
# 3.1 万张 = 159 秒、5.8 万张 = 296 秒 —— 这段时间一个 worker 都拿不到任务，
# 界面只能停在「正在启动引擎」。所以：排序只在任务数小的时候做，且绝不逐张开图。
SORT_MAX_TASKS = 5000      # 超过它直接跳过排序（排序只为 GPU 攒同尺寸）
WORKER_GRACE_SEC = 60      # worker 起来后多久必须见到第一条结果，否则判启动失败
NO_RESULT_SEC = 180        # 跑到一半连续多久没有结果就收工（原 600 秒太长）
HEARTBEAT_SEC = 1.5        # 心跳：一条结果都没有时也每 1.5 秒报一次（rq.get 0.5s 超时 → 最坏 2.0s）

# GPU 运行时（onnxruntime-gpu + CUDA12/cuDNN9 的 pip 包，2026-12-07 装好并实测）
GPU_RUNTIME_DIR = r"J:\aixitong\小猪\ocr_gpu_runtime"
GPU_MODEL_DIR = r"J:\aixitong\小猪\xiaozhu4\models\v6"

# 总管理页（19301 /models）上的开关就写这个文件；worker 每轮读一次。
# 只有"停止"是立即生效的（主循环 0.5 秒查一次）；"启动/分派 CPU 或 GPU"由下一次任务生效。
CTRL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "ocr_control.json")


def read_ctrl() -> dict:
    try:
        with open(CTRL_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:                    # noqa: BLE001
        return {}


def write_ctrl(**kw) -> dict:
    d = read_ctrl()
    d.update(kw)
    d["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(CTRL_PATH), exist_ok=True)
        tmp = CTRL_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CTRL_PATH)
    except Exception:                    # noqa: BLE001
        pass
    return d


def gpu_dll_dirs(base: str = "") -> list:
    b = base or GPU_RUNTIME_DIR
    rel = ["", "onnxruntime\\capi", "nvidia\\cublas\\bin", "nvidia\\cudnn\\bin",
           "nvidia\\cufft\\bin", "nvidia\\cuda_runtime\\bin",
           "nvidia\\curand\\bin", "nvidia\\nvjitlink\\bin"]
    return [os.path.join(b, d) if d else b for d in rel]


_VR = {"t": 0.0, "used": None}


def vram_used_mb(ttl: float = 2.0):
    """当前整卡已用显存（MB）。带缓存，worker 里每批查一次不会拖慢。

    为什么用整卡而不是本进程：主人要的是「留出日常使用余量」，
    所以看的是**整卡占用**这个绝对值，超了就降批次。
    """
    now = time.time()
    if _VR["used"] is not None and now - _VR["t"] < ttl:
        return _VR["used"]
    try:
        import subprocess
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used",
                            "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=4).stdout.strip()
        v = int(o.splitlines()[0].strip()) if o else None
    except Exception:                     # noqa: BLE001
        v = None
    _VR["t"], _VR["used"] = now, v
    return v


def gpu_ready(base: str = "") -> tuple:
    """GPU 路径能不能用 —— 只看文件在不在，不加载模型（毫秒级）。

    返回 (ok, reason)。真正的可用性由 worker 启动后自检（providers 里有没有 CUDA）。
    """
    import importlib.util
    b = base or GPU_RUNTIME_DIR
    miss = []
    if not os.path.isdir(b):
        miss.append("运行时目录 %s" % b)
    else:
        for f in ("onnxruntime\\capi\\onnxruntime_providers_cuda.dll",
                  "nvidia\\cudnn\\bin\\cudnn64_9.dll",
                  "nvidia\\cublas\\bin\\cublasLt64_12.dll"):
            if not os.path.isfile(os.path.join(b, f)):
                miss.append(f)
    # 注意：不能用当前解释器的 onnxruntime 判断 —— GPU 版是独立 --target 目录，
    # 由 worker 在 sys.path 里优先加载。这里只查文件在不在，真实可用性由 worker 自检回报。
    return (not miss, "、".join(miss))


# ============================================================ 子进程
_W = {}


def _cpu_init(server_dir: str, jian: str, threads: int):
    try:
        os.environ["ORT_THREADS"] = str(int(threads or 1))
        os.environ["OMP_NUM_THREADS"] = str(int(threads or 1))
    except Exception:                     # noqa: BLE001
        pass
    try:
        if server_dir and server_dir not in __import__("sys").path:
            __import__("sys").path.insert(0, server_dir)
        import importlib.util
        import onnxruntime as ort

        base = ort.SessionOptions

        class _SO(base):
            def __init__(self):
                super().__init__()
                self.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "1"))
                self.inter_op_num_threads = 1

        ort.SessionOptions = _SO
        spec = importlib.util.spec_from_file_location("xz_jiantu_h", jian)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _W["eng"] = mod.PPOCR(use_gpu=False)
        _W["kind"] = "cpu"
    except Exception as e:                # noqa: BLE001
        _W["eng"] = None
        _W["err"] = "%s: %s" % (type(e).__name__, e)


def _gpu_init(server_dir: str, model_dir: str, det_batch: int, rec_batch: int,
              dll_dirs: list, threads: int):
    _W["kind"] = "gpu"
    _W["det_batch"] = int(det_batch)
    _W["rec_batch"] = int(rec_batch)
    try:
        for p in (dll_dirs or []):
            if p and os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                except Exception:         # noqa: BLE001
                    pass
                os.environ["PATH"] = p + ";" + os.environ.get("PATH", "")
        import sys
        for p in (dll_dirs or []):
            pass
        # onnxruntime 从第一个 dll 目录加载（pip --target 装的 GPU 版）
        if dll_dirs:
            sys.path.insert(0, dll_dirs[0])
        if server_dir and server_dir not in sys.path:
            sys.path.insert(0, server_dir)
        from v3 import ocr_fast
        _W["FastOCR"] = ocr_fast.FastOCR
        _W["eng"] = ocr_fast.FastOCR(
            model_dir=model_dir,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
            det_batch=int(det_batch), rec_batch=int(rec_batch),
            threads=int(threads or 4))
        _W["real_gpu"] = ("CUDAExecutionProvider" in _W["eng"].providers)
    except Exception as e:                # noqa: BLE001
        _W["eng"] = None
        _W["err"] = "%s: %s" % (type(e).__name__, e)


def _worker_cpu(tasks_q, res_q, stop_evt, server_dir, jian, threads):
    _cpu_init(server_dir, jian, threads)
    eng = _W.get("eng")
    # ★ 初始化结果必须回话：worker 起不来时主进程原本一无所知，只能看到 done=0 然后静默返回。
    try:
        res_q.put({"kind": "init", "role": "cpu", "pid": os.getpid(),
                   "ok": eng is not None, "err": _W.get("err") or ""})
    except Exception:                     # noqa: BLE001
        pass
    while True:
        if stop_evt.is_set():
            return
        try:
            chunk = tasks_q.get(timeout=0.5)
        except _q.Empty:
            continue
        if chunk is None:
            return
        out = []
        for it in chunk:
            iid = int(it["image_id"])
            if eng is None:
                out.append({"image_id": iid, "ok": False,
                            "error": _W.get("err") or "引擎未加载"})
                continue
            try:
                t = eng.run(it["current_local_path"])
                out.append({"image_id": iid, "ok": True,
                            "texts": [{"text": (x or {}).get("text", ""),
                                       "box": (x or {}).get("box", [])} for x in (t or [])]})
            except Exception as e:        # noqa: BLE001
                out.append({"image_id": iid, "ok": False,
                            "error": "%s: %s" % (type(e).__name__, e)})
        res_q.put({"kind": "cpu", "items": out})


def _worker_gpu(tasks_q, res_q, stop_evt, server_dir, model_dir,
                det_batch, rec_batch, dll_dirs, threads, gather=16, vram_limit=6800):
    _gpu_init(server_dir, model_dir, det_batch, rec_batch, dll_dirs, threads)
    eng = _W.get("eng")
    try:
        res_q.put({"kind": "init", "role": "gpu", "pid": os.getpid(),
                   "ok": eng is not None, "err": _W.get("err") or ""})
    except Exception:                     # noqa: BLE001
        pass
    try:
        res_q.put({"kind": "gpu_info", "real_gpu": bool(_W.get("real_gpu")),
                   "providers": list(getattr(eng, "providers", []) or []),
                   "err": _W.get("err") or ""})
    except Exception:                     # noqa: BLE001
        pass
    while True:
        if stop_evt.is_set():
            return
        try:
            chunk = tasks_q.get(timeout=0.5)
        except _q.Empty:
            continue
        if chunk is None:
            return
        # ★ 攒批：队列是给 CPU 的小块（4 张），GPU 一次只吃 4 张等于自废武功。
        #   这里把能立刻拿到的块全部收进来，凑到 gather 张再跑（实测这一步决定 GPU 有没有用）。
        if gather and gather > len(chunk):
            while len(chunk) < gather:
                try:
                    nxt = tasks_q.get_nowait()
                except _q.Empty:
                    break
                if nxt is None:
                    tasks_q.put(None)
                    break
                chunk = chunk + nxt
        if eng is None:
            res_q.put({"kind": "gpu", "items": [
                {"image_id": int(it["image_id"]), "ok": False,
                 "error": _W.get("err") or "GPU 引擎未加载"} for it in chunk]})
            continue
        # ★ 显存闸（2026-12-07 主人要求）：整卡占用超过上限就先降批次，
        #   降到底还超就退出 GPU，让 CPU 继续 —— 绝不把主人的日常使用挤掉。
        if vram_limit:
            _v = vram_used_mb()
            if _v and _v > vram_limit:
                if eng.det_batch > 2 or eng.rec_batch > 8:
                    eng.det_batch = max(2, int(eng.det_batch) // 2)
                    eng.rec_batch = max(8, int(eng.rec_batch) // 2)
                    res_q.put({"kind": "gpu_throttle", "vram": _v,
                               "det": eng.det_batch, "rec": eng.rec_batch})
                else:
                    res_q.put({"kind": "gpu_pause",
                               "msg": "显存 %dMB 已超上限 %dMB，GPU 暂停，CPU 继续" % (_v, vram_limit)})
                    return
        paths = [it["current_local_path"] for it in chunk]
        try:
            res = eng.run_many(paths)
        except Exception as e:            # noqa: BLE001
            msg = str(e)
            # 显存不足：降低批次重试一次；再失败就退出，把活留给 CPU
            if any(k in msg.lower() for k in ("memory", "cuda", "alloc")):
                try:
                    eng.det_batch = max(1, int(eng.det_batch) // 2)
                    eng.rec_batch = max(8, int(eng.rec_batch) // 2)
                    res = eng.run_many(paths)
                except Exception as e2:    # noqa: BLE001
                    for it in chunk:
                        tasks_q.put([it])  # 还回去，让 CPU 接
                    res_q.put({"kind": "gpu", "items": [], "died": str(e2)[:120]})
                    return
            else:
                res_q.put({"kind": "gpu", "items": [
                    {"image_id": int(it["image_id"]), "ok": False,
                     "error": msg[:160]} for it in chunk]})
                continue
        items = []
        for it, r in zip(chunk, res):
            iid = int(it["image_id"])
            if r:
                items.append({"image_id": iid, "ok": True,
                              "texts": [{"text": x["text"], "box": x["box"]} for x in r]})
            else:
                items.append({"image_id": iid, "ok": True, "texts": []})
        res_q.put({"kind": "gpu", "items": items})


# ============================================================ 主入口
def run(conn: sqlite3.Connection, pids=None, cap=None, force: bool = False,
        only_missing: bool = True,
        cpu_workers: int = 12, gpu_workers: int = 1,
        cpu_threads: int = 1, gpu_threads: int = 4,
        det_batch: int = 8, rec_batch: int = 32, gpu_gather: int = 12,
        vram_limit_mb: int = 6800,
        server_dir: str = "", jian: str = "", model_dir: str = "",
        dll_dirs: list | None = None, chunk: int = DEFAULT_CHUNK,
        progress=None, should_stop=None, use_threads=None) -> dict:
    """CPU + GPU 共享队列跑一遍。返回统计（含各自处理量）。"""
    from . import ocr_batch as _ob
    from . import images as _images

    t_all = time.time()
    # 总管理页的分组开关：停用某一路 → 这一批就不启动它的 worker
    _c0 = read_ctrl()
    if _c0.get("stop"):
        return {"ok": True, "planned": 0, "done": 0, "ok_images": 0, "failed": 0,
                "reused": 0, "seconds": 0.0, "stopped": True, "stop_reason": "manual",
                "cpu_done": 0, "gpu_done": 0, "workers": {"cpu": 0, "gpu": 0},
                "stat": {"planned": 0}, "gpu_note": "总管理页处于「已停止」，本次不启动"}
    if _c0.get("cpu") is False:
        cpu_workers = 0
    if _c0.get("gpu") is False:
        gpu_workers = 0
    # 实测：3 个 GPU worker 会争抢同一张卡并触发 CUDA『illegal memory access』，
    # 吞吐反而掉到 4.45 张/秒。上限锁死 2。
    # ★ 2026-12-07 主人决定：GPU 加速停用，只用 CPU（把显卡还给其它用途）。
    #   代码保留但不启用；确实要再试时设环境变量 OCR_ALLOW_GPU=1。
    if os.environ.get("OCR_ALLOW_GPU") != "1":
        gpu_workers = 0
    gpu_workers = min(2, max(0, int(gpu_workers or 0)))
    gpu_note = ""
    if gpu_workers and not dll_dirs:
        okg, why = gpu_ready()
        if not okg:
            gpu_workers, gpu_note = 0, "GPU 不可用（%s），本次只用 CPU" % why
        else:
            dll_dirs = gpu_dll_dirs()
    if not model_dir:
        model_dir = GPU_MODEL_DIR
    plan = _ob.plan(conn, pids=pids, cap=cap, force=force, only_missing=only_missing)
    tasks, groups = plan["tasks"], plan["groups"]
    out = {"ok": True, "planned": len(tasks), "done": 0, "ok_images": 0, "failed": 0,
           "reused": 0, "seconds": 0.0, "stopped": False, "cpu_done": 0, "gpu_done": 0,
           "gpu_died": "", "real_gpu": False, "workers": {"cpu": cpu_workers, "gpu": gpu_workers},
           "det_batch": det_batch, "rec_batch": rec_batch, "gpu_gather": gpu_gather,
           "gpu_note": gpu_note, "stat": plan["stat"]}
    if not tasks:
        out["seconds"] = round(time.time() - t_all, 1)
        return out

    meta = {}
    _ids = [int(x["image_id"]) for x in tasks]
    for s0 in range(0, len(_ids), 400):        # 同样受 SQLite 999 参数上限约束
        part = _ids[s0:s0 + 400]
        for r in conn.execute(
                "SELECT image_id, product_id, role, sequence, current_local_path, width, height"
                " FROM v3_image WHERE image_id IN (%s)" % ",".join("?" * len(part)), part):
            d = dict(r)
            meta[int(d["image_id"])] = d

    _words = _images.build_words(conn)
    _wmeta = _images.words_meta(conn)
    gmap = {}
    for key, ids in groups.items():
        for i in ids:
            gmap[i] = ids

    try:
        write_ctrl(running=True, mode=("hybrid" if gpu_workers else "cpu"),
                   planned=len(tasks), done=0, cpu_done=0, gpu_done=0,
                   started=time.strftime("%Y-%m-%d %H:%M:%S"), stop=False, rate=0)
    except Exception:                     # noqa: BLE001
        pass
    # ---------- 准备阶段：必须在起 worker 之前，且**不许逐张开图** ----------
    # 旧实现用 PIL 逐张 Image.open 读文件头排序（实测 5.10 ms/张）：3.1 万张 159 秒、
    # 5.8 万张 296 秒。这段时间 worker 已经起来了却拿不到任何任务，界面只能干等
    # 「正在启动引擎」。现在：库里有宽高就用库，没有就用文件大小当代理，
    # 任务数超过 SORT_MAX_TASKS 干脆不排序。
    t_prep = time.time()
    prep_note = ""
    try:
        if len(tasks) > SORT_MAX_TASKS:
            prep_note = ("任务 %d 张 > %d，跳过排序（排序只为 GPU 攒同尺寸，"
                         "不值得为它多花几分钟）" % (len(tasks), SORT_MAX_TASKS))
        else:
            def _dims(it):
                m = meta.get(int(it["image_id"])) or {}
                w, h = int(m.get("width") or 0), int(m.get("height") or 0)
                if w and h:
                    return (h, w, 0)
                try:                       # 库里没宽高：用文件大小当代理（0.36ms/张）
                    return (0, 0, os.path.getsize(it["current_local_path"]))
                except OSError:
                    return (0, 0, 0)
            tasks.sort(key=_dims)
            prep_note = "按尺寸排序 %d 张（查库宽高，未开图）" % len(tasks)
    except Exception as e:                # noqa: BLE001
        out["sort_error"] = "%s: %s" % (type(e).__name__, e)
        prep_note = "排序没做成（%s），按原顺序跑" % e
    out["sort_sec"] = round(time.time() - t_prep, 2)
    # ★ 自证口径：从 run() 进门起算（plan 取图清单 + 读 v3_image + 建词表 + 排序），
    #   才是用户真正等的那段时间。只报排序等于骗人。
    out["prepare_sec"] = round(time.time() - t_all, 2)
    out["prepare_note"] = prep_note
    # ★ 自证一行：让「准备慢」不再隐形。界面会显示「预读准备：N 张，用时 X.XX 秒」
    if callable(progress):
        try:
            progress({"stage": "ocr_batch_begin", "planned": len(tasks),
                      "prepare_sec": out["prepare_sec"], "note": prep_note,
                      "sort_sec": out["sort_sec"],
                      "cpu": int(cpu_workers), "gpu": int(gpu_workers),
                      "gpu_note": gpu_note,
                      "title": "预读准备：%d 张，用时 %.2f 秒（CPU %d · GPU %d · 排序 %.2f 秒）%s"
                               % (len(tasks), out["prepare_sec"],
                                  int(cpu_workers), int(gpu_workers), out["sort_sec"],
                                  ("· " + prep_note) if prep_note else "")})
        except Exception:                 # noqa: BLE001
            pass

    # ★ 2026-12-07 实测：从 pythonw 的 GUI 进程里 spawn 出来的 worker
    #   12×cpu + 2×gpu 全部 exit=1、连初始化回话都没有（控制文件 stall 里有原文）。
    #   在 GUI 宿主下改用线程：onnxruntime 推理会释放 GIL，实测仍能并行，
    #   而且完全绕开 spawn 这套在 .pyw 主模块上的坑。
    if use_threads is None:
        try:
            _mf = str(getattr(__import__("__main__"), "__file__", "") or "")
        except Exception:                    # noqa: BLE001
            _mf = ""
        # 默认走进程（实测 12.67 张/秒 vs 线程 8.44）。之前 GUI 里 spawn 全 exit=1
        # 的真正原因是子进程用的解释器缺 cv2/pyclipper，不是 spawn 本身有问题；
        # 依赖已补齐，所以默认用进程。需要时可用 OCR_USE_THREADS=1 强制线程。
        use_threads = (os.environ.get("OCR_USE_THREADS") == "1")
        if os.environ.get("OCR_USE_THREADS") == "0":
            use_threads = False

    if use_threads:
        import queue as _thq
        import threading as _th
        tq, rq = _thq.Queue(), _thq.Queue()
        stop_evt = _th.Event()
        procs = []
        for _ in range(max(0, int(cpu_workers))):
            th = _th.Thread(target=_worker_cpu, daemon=True, name="ocr-cpu",
                            args=(tq, rq, stop_evt, server_dir, jian, cpu_threads))
            th.start(); procs.append(th)
        for _ in range(max(0, int(gpu_workers))):
            th = _th.Thread(target=_worker_gpu, daemon=True, name="ocr-gpu",
                            args=(tq, rq, stop_evt, server_dir, model_dir,
                                  det_batch, rec_batch, dll_dirs, gpu_threads,
                                  gpu_gather, int(vram_limit_mb or 0)))
            th.start(); procs.append(th)
        out["engine_mode"] = "threads"
    else:
        ctx = mp.get_context("spawn")
        procs = []
        tq, rq = ctx.Queue(), ctx.Queue()
        stop_evt = ctx.Event()
        for _ in range(max(0, int(cpu_workers))):
            p = ctx.Process(target=_worker_cpu,
                            args=(tq, rq, stop_evt, server_dir, jian, cpu_threads),
                            daemon=True, name="ocr-cpu")
            p.start(); procs.append(p)
        for _ in range(max(0, int(gpu_workers))):
            p = ctx.Process(target=_worker_gpu,
                            args=(tq, rq, stop_evt, server_dir, model_dir,
                                  det_batch, rec_batch, dll_dirs, gpu_threads, gpu_gather,
                                  int(vram_limit_mb or 0)),
                            daemon=True, name="ocr-gpu")
            p.start(); procs.append(p)
        out["engine_mode"] = "processes"

    # 排序已在起 worker 之前做完（见上面「准备阶段」）；这里只负责入队。
    t_workers = time.time()
    for i in range(0, len(tasks), chunk):
        tq.put(tasks[i:i + chunk])

    written = 0
    last_progress = time.time()
    last_tick = 0.0
    n_init, n_init_ok = 0, 0
    init_errs: list[str] = []
    out["init_ok"] = 0
    out["init_errs"] = init_errs

    def _tick(extra: str = "") -> None:
        """心跳：哪怕一条结果都没有也要报一次，界面不许静默。"""
        if not callable(progress):
            return
        el = max(0.001, time.time() - t_workers)
        alive_cpu = sum(1 for p in procs if p.name == "ocr-cpu" and p.is_alive())
        alive_gpu = sum(1 for p in procs if p.name == "ocr-gpu" and p.is_alive())
        try:
            progress({"stage": "ocr_batch_tick", "done": out["done"],
                      "planned": len(tasks), "ok_images": out["ok_images"],
                      "failed": out["failed"], "seconds": round(el, 1),
                      "cpu": out["cpu_done"], "gpu": out["gpu_done"],
                      "alive_cpu": alive_cpu, "alive_gpu": alive_gpu,
                      "init_ok": n_init_ok, "init_total": len(procs),
                      "title": "预读图 %d/%d（CPU %d · GPU %d）· %.1f 张/秒%s"
                               % (out["done"], len(tasks), out["cpu_done"],
                                  out["gpu_done"], out["done"] / el,
                                  ("· " + extra) if extra else "")})
        except Exception:                 # noqa: BLE001
            pass

    try:
        while out["done"] < len(tasks):
            if callable(should_stop) and should_stop():
                out["stopped"] = True
                break
            # 总管理页的「停止」：立即生效（0.5 秒内），已判结果全部保留
            _c = read_ctrl()
            if _c.get("stop"):
                out["stopped"] = True
                out["stop_reason"] = "manual"
                break
            try:
                msg = rq.get(timeout=0.5)
            except _q.Empty:
                alive = [p for p in procs if p.is_alive()]
                if not alive:
                    codes = ("、".join("%s(exit=%s)" % (p.name, p.exitcode)
                                       for p in procs) or "无")
                    if init_errs:
                        why = "；".join(init_errs[:2])
                    elif n_init_ok:
                        why = "worker 初始化成功，但一条结果都没回来（队列没送到 / 全部崩在推理）"
                    else:
                        why = "worker 连初始化回话都没有（进程没跑起来就退出）"
                    out["stall"] = ("所有 worker 已退出，剩 %d 张未处理"
                                    "｜初始化回话 %d/%d（成功 %d）｜%s｜%s"
                                    % (len(tasks) - out["done"], n_init,
                                       len(procs), n_init_ok, codes, why))
                    break
                if out["done"] == 0 and time.time() - t_workers > WORKER_GRACE_SEC:
                    why = ("；".join(init_errs[:2]) if init_errs else
                           "worker 活着但没有任何产出（模型加载卡住 / 队列没送到）")
                    out["stall"] = ("worker 启动 %d 秒 0 产出中止（初始化回话 %d/%d，成功 %d）｜%s"
                                    % (WORKER_GRACE_SEC, n_init, len(procs), n_init_ok, why))
                    break
                # 挂起保护：连续 NO_RESULT_SEC 没有任何结果就收工，已写的保留
                if time.time() - last_progress > NO_RESULT_SEC:
                    out["stall"] = ("%d 秒无进展，已中止（剩 %d 张）"
                                    % (NO_RESULT_SEC, len(tasks) - out["done"]))
                    break
                if time.time() - last_tick >= HEARTBEAT_SEC:
                    last_tick = time.time()
                    _tick()
                continue
            last_progress = time.time()
            if msg.get("kind") == "init":
                n_init += 1
                if msg.get("ok"):
                    n_init_ok += 1
                    out["init_ok"] = n_init_ok
                else:
                    bad = "%s worker 初始化失败：%s" % (
                        msg.get("role") or "?",
                        str(msg.get("err") or "原因未给")[:200])
                    if bad not in init_errs:
                        init_errs.append(bad)
                last_tick = time.time()
                _tick("worker 初始化 %d/%d" % (n_init, len(procs)))
                continue
            if msg.get("kind") == "gpu_throttle":
                out["vram_throttle"] = int(out.get("vram_throttle") or 0) + 1
                out["gpu_batch_now"] = {"det": msg.get("det"), "rec": msg.get("rec")}
                out["vram_seen"] = msg.get("vram")
                continue
            if msg.get("kind") == "gpu_pause":
                out["gpu_paused"] = msg.get("msg") or "GPU 暂停"
                continue
            if msg.get("kind") == "gpu_info":
                out["real_gpu"] = bool(msg.get("real_gpu"))
                out["gpu_providers"] = msg.get("providers") or []
                if msg.get("err"):
                    out["gpu_died"] = msg.get("err")
                continue
            if msg.get("died"):
                out["gpu_died"] = msg["died"]
                continue
            kind = msg.get("kind")
            for res in msg.get("items") or []:
                iid = int(res.get("image_id"))
                rep = meta.get(iid) or {}
                targets = gmap.get(iid, [iid])
                for tid in targets:
                    m = meta.get(tid) or rep
                    if not m:
                        continue
                    img = {"image_id": tid, "product_id": m.get("product_id"),
                           "role": m.get("role"), "sequence": m.get("sequence")}
                    if not res.get("ok"):
                        _images._save_ocr(conn, img, "unreadable", 0, [], "",
                                          float(res.get("secs") or 0),
                                          str(res.get("error"))[:200],
                                          words_meta=_wmeta, commit=False, mark_image=False)
                        out["failed"] += 1
                        continue
                    texts = res.get("texts") or []
                    full, hits = [], []
                    for t in texts:
                        seg = (t.get("text") or "").strip()
                        if not seg:
                            continue
                        full.append(seg)
                        for w, kk, pos in _words.match(seg):
                            hits.append({"word": w, "kind": kk,
                                         "conf": _images._match_conf(seg, w),
                                         "snippet": _images._snippet(seg, pos, len(w)),
                                         "image_id": tid, "role": img["role"],
                                         "sequence": img["sequence"]})
                    iw = int(m.get("width") or 0); ih = int(m.get("height") or 0)
                    if not (iw and ih):
                        try:
                            iw, ih = _images.image_size(m.get("current_local_path") or "")
                        except Exception:     # noqa: BLE001
                            iw, ih = 0, 0
                    try:
                        seg_boxes = _images.boxes_from_ocr(
                            [{"text": t.get("text", ""), "box": t.get("box", [])} for t in texts],
                            _words, iw, ih)
                    except Exception:         # noqa: BLE001
                        seg_boxes = []
                    _images._save_ocr(conn, img, "ok", len(texts), hits, " ".join(full),
                                      float(res.get("secs") or 0), boxes=seg_boxes,
                                      img_size=(iw, ih), words_meta=_wmeta,
                                      commit=False, mark_image=False)
                    out["ok_images"] += 1
                    if tid != iid:
                        out["reused"] += 1
                out["done"] += 1
                out["gpu_done" if kind == "gpu" else "cpu_done"] += 1
                written += 1
                if written % 20 == 0:
                    try:
                        conn.commit()
                    except Exception:         # noqa: BLE001
                        pass
                # 每 10 张一条；另外「距上次 ≥2 秒」也补一条 —— 否则大批结果挤在一起时
                # 界面会几秒不动（实测出现过 4.47 秒空档）。
                if callable(progress) and (written % 10 == 0
                                           or out["done"] == len(tasks)
                                           or time.time() - last_tick >= HEARTBEAT_SEC):
                    last_tick = time.time()
                    try:
                        progress({"stage": "ocr_batch_tick", "done": out["done"],
                                  "planned": len(tasks), "ok_images": out["ok_images"],
                                  "failed": out["failed"],
                                  "seconds": round(time.time() - t_all, 1),
                                  "cpu": out["cpu_done"], "gpu": out["gpu_done"],
                                  "title": "异构读图 %d/%d（CPU %d · GPU %d）"
                                           % (out["done"], len(tasks),
                                              out["cpu_done"], out["gpu_done"])})
                    except Exception:         # noqa: BLE001
                        pass
    finally:
        stop_evt.set()
        for _ in procs:
            try:
                tq.put(None)
            except Exception:                 # noqa: BLE001
                pass
        for p in procs:
            try:
                p.join(timeout=2)
            except Exception:                 # noqa: BLE001
                pass
            if hasattr(p, "is_alive") and p.is_alive():
                try:
                    p.terminate()
                except Exception:             # noqa: BLE001
                    pass
        try:
            conn.commit()
        except Exception:                     # noqa: BLE001
            pass

    out["seconds"] = round(time.time() - t_all, 1)
    if out["done"] == 0 and not out.get("stall"):
        out["stall"] = ("预读 0 张（没有需要读的图，或全部图都已有 OCR 缓存）"
                        if out["planned"] else "预读 0 张（无任务）")
    # ★ 失败必须留痕：stall / gpu_died / gpu_note / prepare_sec 全部落进控制文件，
    #   面板与界面都能看到「为什么是 0 张」，不再只在返回值里烂掉。
    if out.get("stall") and callable(progress):
        try:
            progress({"stage": "warn", "msg": "预读中止：%s" % out["stall"]})
        except Exception:                 # noqa: BLE001
            pass
    try:
        write_ctrl(running=False, done=out["done"], planned=out["planned"],
                   cpu_done=out["cpu_done"], gpu_done=out["gpu_done"],
                   seconds=out["seconds"],
                   rate=round(out["done"] / out["seconds"], 2) if out["seconds"] else 0,
                   stop=bool(out.get("stop_reason") == "manual"),
                   prepare_sec=out.get("prepare_sec"),
                   prepare_note=out.get("prepare_note", ""),
                   stall=out.get("stall", ""), gpu_died=out.get("gpu_died", ""),
                   gpu_note=out.get("gpu_note", ""), init_ok=out.get("init_ok", 0),
                   init_errs=out.get("init_errs") or [],
                   finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    except Exception:                     # noqa: BLE001
        pass
    if callable(progress):
        try:
            progress({"stage": "ocr_batch_done", "planned": out["planned"],
                      "done": out["done"], "ok_images": out["ok_images"],
                      "failed": out["failed"], "reused": out["reused"],
                      "seconds": out["seconds"], "prepare_sec": out.get("prepare_sec"),
                      "stall": out.get("stall", ""), "stopped": bool(out.get("stopped")),
                      "cpu": out["cpu_done"], "gpu": out["gpu_done"],
                      "gpu_note": out.get("gpu_note", ""),
                      "title": "预读结束：%d/%d 张，用时 %.1f 秒（准备 %.2f 秒 · CPU %d · GPU %d）%s"
                               % (out["done"], out["planned"], out["seconds"],
                                  float(out.get("prepare_sec") or 0),
                                  out["cpu_done"], out["gpu_done"],
                                  ("｜" + out["stall"]) if out.get("stall") else "")})
        except Exception:                 # noqa: BLE001
            pass
    return out
