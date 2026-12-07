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

import multiprocessing as mp
import os
import queue as _q
import sqlite3
import time

DEFAULT_CHUNK = 4          # 一次领几张图（太大会让 CPU/GPU 之间失衡）

# GPU 运行时（onnxruntime-gpu + CUDA12/cuDNN9 的 pip 包，2026-12-07 装好并实测）
GPU_RUNTIME_DIR = r"J:\aixitong\小猪\ocr_gpu_runtime"
GPU_MODEL_DIR = r"J:\aixitong\小猪\xiaozhu4\models\v6"


def gpu_dll_dirs(base: str = "") -> list:
    b = base or GPU_RUNTIME_DIR
    rel = ["", "onnxruntime\\capi", "nvidia\\cublas\\bin", "nvidia\\cudnn\\bin",
           "nvidia\\cufft\\bin", "nvidia\\cuda_runtime\\bin",
           "nvidia\\curand\\bin", "nvidia\\nvjitlink\\bin"]
    return [os.path.join(b, d) if d else b for d in rel]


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
                det_batch, rec_batch, dll_dirs, threads, gather=16):
    _gpu_init(server_dir, model_dir, det_batch, rec_batch, dll_dirs, threads)
    eng = _W.get("eng")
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
        det_batch: int = 16, rec_batch: int = 64, gpu_gather: int = 16,
        server_dir: str = "", jian: str = "", model_dir: str = "",
        dll_dirs: list | None = None, chunk: int = DEFAULT_CHUNK,
        progress=None, should_stop=None) -> dict:
    """CPU + GPU 共享队列跑一遍。返回统计（含各自处理量）。"""
    from . import ocr_batch as _ob
    from . import images as _images

    t_all = time.time()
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
    for r in conn.execute(
            "SELECT image_id, product_id, role, sequence, current_local_path, width, height"
            " FROM v3_image WHERE image_id IN (%s)" % ",".join("?" * len(tasks)),
            [int(x["image_id"]) for x in tasks]):
        d = dict(r)
        meta[int(d["image_id"])] = d

    _words = _images.build_words(conn)
    _wmeta = _images.words_meta(conn)
    gmap = {}
    for key, ids in groups.items():
        for i in ids:
            gmap[i] = ids

    ctx = mp.get_context("spawn")
    tq, rq, stop_evt = ctx.Queue(), ctx.Queue(), ctx.Event()
    procs = []
    for _ in range(max(0, int(cpu_workers))):
        p = ctx.Process(target=_worker_cpu,
                        args=(tq, rq, stop_evt, server_dir, jian, cpu_threads),
                        daemon=True, name="ocr-cpu")
        p.start(); procs.append(p)
    for _ in range(max(0, int(gpu_workers))):
        p = ctx.Process(target=_worker_gpu,
                        args=(tq, rq, stop_evt, server_dir, model_dir,
                              det_batch, rec_batch, dll_dirs, gpu_threads, gpu_gather),
                        daemon=True, name="ocr-gpu")
        p.start(); procs.append(p)

    # ★ 按尺寸排序后再入队（2026-12-07 实测）：800 张图有 44 种检测尺寸，
    #   随机顺序下 GPU 每批只能凑 1~3 张同尺寸，等于没批量化。
    #   排序后 GPU 连续拿到同尺寸，批量才真正生效；CPU 逐张处理，顺序无所谓。
    #   只读文件头拿宽高（PIL 不解码像素），1141 张约 1 秒。
    try:
        from PIL import Image
        def _dims(it):
            try:
                with Image.open(it["current_local_path"]) as im:
                    w, h = im.size
                return (int(h), int(w))
            except Exception:             # noqa: BLE001
                return (0, 0)
        tasks.sort(key=_dims)
    except Exception as e:                # noqa: BLE001
        out["sort_error"] = "%s: %s" % (type(e).__name__, e)

    for i in range(0, len(tasks), chunk):
        tq.put(tasks[i:i + chunk])

    written = 0
    last_progress = time.time()
    try:
        while out["done"] < len(tasks):
            if callable(should_stop) and should_stop():
                out["stopped"] = True
                break
            try:
                msg = rq.get(timeout=0.5)
            except _q.Empty:
                alive = [p for p in procs if p.is_alive()]
                if not alive:
                    out["stall"] = "所有 worker 已退出，剩余 %d 张未处理" % (len(tasks) - out["done"])
                    break
                # 挂起保护：10 分钟没有任何结果就收工，已写的保留（实测踩过 GPU worker 死掉后空转）
                if time.time() - last_progress > 600:
                    out["stall"] = "10 分钟无进展，已中止（剩 %d 张）" % (len(tasks) - out["done"])
                    break
                continue
            last_progress = time.time()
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
                if callable(progress) and (written % 10 == 0 or out["done"] == len(tasks)):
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
            if p.is_alive():
                try:
                    p.terminate()
                except Exception:             # noqa: BLE001
                    pass
        try:
            conn.commit()
        except Exception:                     # noqa: BLE001
            pass

    out["seconds"] = round(time.time() - t_all, 1)
    return out
