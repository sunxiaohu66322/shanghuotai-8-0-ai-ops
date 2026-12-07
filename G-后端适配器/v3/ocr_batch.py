# -*- coding: utf-8 -*-
"""批量并行 OCR —— 把「逐件逐图串行读」改成「整个包先并行读完，再逐件判定」。

为什么要有这个模块（2026-12-07 实测结论，不是猜的）：

    PP-OCRv6-small 是**小模型**，单张 160ms 左右，瓶颈全在「一张一停」的调度上。
    在 Xeon E5-2698B v3（16 核 32 线程）上实测 200 张唯一图：

        单进程 + onnxruntime 默认多线程        4.49 张/秒   → 全量 177 分钟
        DirectML（RTX 3070，走 GPU）           1.77 张/秒   → 全量 452 分钟（反而慢 2.5 倍）
        单进程 + 1 线程                        0.98 张/秒
        8 进程 × 1 线程                        6.64 张/秒
        16 进程 × 1 线程                      10.58 张/秒
        8 进程 × 2 线程                       11.07 张/秒  ← 最优

    GPU 不划算的原因：det/rec 都是 batch=1 的小张量，每层 kernel 启动与显存搬运的开销
    远大于计算本身。要真吃到 GPU 收益必须把 rec 的行拼成 batch 重写推理，那是另一件事；
    而"多进程 + 每进程 1~2 线程"零依赖、零风险，直接 2.5 倍。

    另外两条省钱的路（本模块一并做）：
      · sha256 去重：82,470 张里只有 47,845 张是唯一的（42.6% 是同一张图重复引用）
      · 每件限量：平均 57.4 张/件、最大 525 张/件；只读 main5 + detail10 + sku5
        就是 26,801 张（省 67.5%），精筛不需要看完全部细节图

写库策略：**子进程只算不写**。子进程返回 texts（OCR 原文 + 框），
主进程统一做词表命中、坐标换算、落 v3_image_ocr —— 避免多进程抢 SQLite 写锁
（v3.db 是 269MB 的共享库，1—6.0 还在写它）。
"""
from __future__ import annotations

import multiprocessing as mp
import os
import sqlite3
import sys
import threading
import time

DEFAULT_WORKERS = 8
VERIFY_MAX_ROWS = 20000    # 候选图超过这个数就不逐张核对文件存在（实测 8.2 万行要 20 秒）
DEFAULT_THREADS = 2

# 每件商品的取图上限（0 = 不限制）。精筛判「有没有违规字」，不需要把 525 张全读一遍。
CAP = {"main": 5, "carousel": 5, "detail": 10, "sku": 5}

_ROLE_ORDER = {"main": 0, "carousel": 1, "detail": 2, "sku": 3}

# 目录级存在性缓存：key=目录，value=该目录下的文件名集合。
# 实测（5.4 万张 / 2966 个目录）：逐张 isfile 14.52 秒 → scandir 缓存 1.36 秒。
_EXISTS_CACHE: dict[str, set] = {}


def _file_exists(path: str) -> bool:
    """判断文件在不在。同一目录只 scandir 一次，之后纯字典查名字。"""
    d = os.path.dirname(path)
    if not d:
        return os.path.isfile(path)
    names = _EXISTS_CACHE.get(d)
    if names is None:
        try:
            with os.scandir(d) as it:
                names = {e.name for e in it}
        except OSError:
            names = set()
        _EXISTS_CACHE[d] = names
    return os.path.basename(path) in names


# ============================================================ 任务规划
def plan(conn: sqlite3.Connection, pids=None, cap: dict | None = None,
         force: bool = False, only_missing: bool = True) -> dict:
    """列出「这次该读哪些图」，并按 sha256 去重。

    返回 {"tasks": [...], "groups": {sha: [image_id, ...]}, "stat": {...}}
      tasks  每个唯一 sha 只留一条（代表图），字段够子进程直接跑
      groups 同 sha 的所有 image_id —— 结果回填时逐个复制

    only_missing=True：已经有 ok/unreadable 记录的图直接跳过（断点续跑）。
    """
    # cap 两种写法：dict（按角色分别限张）或 int（每件总上限，与
    # flow.max_images_per_product 同义，保证并行与串行读的是同一批图）
    total_cap = 0
    if isinstance(cap, int):
        if cap <= 0:                 # 0 = 完全不限（与 flow 的 max_images_per_product=0 同义）
            total_cap, cap = 0, {}
        else:
            total_cap, cap = int(cap), {}
    elif cap is None:
        cap = CAP
    where, args = "i.role IN ('main','carousel','detail','sku')", []
    # ★ 2026-12-07 事故：1000 件商品时 `IN (?,?,…)` 有 1000 个参数，
    #   SQLite 上限 999 → OperationalError: too many SQL variables
    #   → 预读整个抛异常 → 退回逐件串行 → GPU 全程 0（用户看到的就是这个）。
    #   这里按 400 一批查，再拼起来。
    _SQL_CHUNK = 400
    rows = []
    base_where = where
    if pids:
        ids = [int(x) for x in pids]
        if not ids:
            return {"tasks": [], "groups": {}, "stat": {"planned": 0}}
        for s0 in range(0, len(ids), _SQL_CHUNK):
            part = ids[s0:s0 + _SQL_CHUNK]
            rows += conn.execute(
                "SELECT i.image_id, i.product_id, i.role, i.sequence, i.current_local_path,"
                " i.content_sha256, i.width, i.height"
                " FROM v3_image i WHERE " + base_where +
                " AND i.product_id IN (%s)" % ",".join("?" * len(part)) +
                " ORDER BY i.product_id, i.image_id", part).fetchall()
        rows.sort(key=lambda r: (r["product_id"] if hasattr(r, "keys") else r[1],
                                 r["image_id"] if hasattr(r, "keys") else r[0]))
    else:
        rows = conn.execute(
            "SELECT i.image_id, i.product_id, i.role, i.sequence, i.current_local_path,"
            " i.content_sha256, i.width, i.height"
            " FROM v3_image i WHERE " + base_where + " ORDER BY i.product_id, i.image_id",
            args).fetchall()

    # 每件每角色限量
    # ★ 存在性检查：**不再逐张 os.path.isfile**。实测 5.4 万行走 isfile 要 14.52 秒
    #   （每张一次 Windows 元数据查询），改成「按目录一次 scandir + 名字查表」1.36 秒，
    #   两者结果完全一致（54015/54015）。而且先限量再查盘：只查真正会进任务的图。
    #   候选行超过 VERIFY_MAX_ROWS 时干脆不查盘：缺图会被 worker 记成 unreadable
    #   （比静默丢掉更透明），不值得为千分之几的缺图付十几秒准备时间。
    _EXISTS_CACHE.clear()
    verify = len(rows) <= VERIFY_MAX_ROWS
    used: dict[tuple, int] = {}
    picked: list[dict] = []
    for r in rows:
        if isinstance(r, dict):
            d = dict(r)
        else:
            try:
                d = {k: r[k] for k in r.keys()}
            except Exception:            # 连接没设 row_factory 时是 tuple
                d = dict(zip(("image_id", "product_id", "role", "sequence",
                              "current_local_path", "content_sha256", "width", "height"),
                             tuple(r)))
        path = d.get("current_local_path") or ""
        if not path:
            continue
        limit = int(cap.get(d.get("role") or "", 0) or 0)
        key = (d["product_id"], d.get("role") or "")
        if limit and used.get(key, 0) >= limit:
            continue
        if total_cap:
            tk = ("__total__", d["product_id"])
            if used.get(tk, 0) >= total_cap:
                continue
            used[tk] = used.get(tk, 0) + 1
        if verify and not _file_exists(path):   # 先限量、后查盘（顺序换了，语义更合理）
            if total_cap:
                used[tk] = used.get(tk, 0) - 1
            continue
        used[key] = used.get(key, 0) + 1
        picked.append(d)

    # 已有结果的不再读
    if only_missing and not force:
        done = set()
        try:
            for r in conn.execute("SELECT image_id FROM v3_image_ocr"
                                  " WHERE state IN ('ok','unreadable')"):
                done.add(int(r[0]))
        except sqlite3.Error:
            done = set()
        if done:
            picked = [d for d in picked if int(d["image_id"]) not in done]

    # 按 sha 去重（没有 sha 的图各自独立）
    groups: dict[str, list[int]] = {}
    tasks: list[dict] = []
    for d in picked:
        sha = (d.get("content_sha256") or "").strip()
        key = sha or ("iid:%d" % int(d["image_id"]))
        groups.setdefault(key, []).append(int(d["image_id"]))
        if len(groups[key]) == 1:
            tasks.append(d)

    return {"tasks": tasks, "groups": groups,
            "stat": {"scanned": len(rows), "picked": len(picked),
                     "unique": len(tasks), "dup_saved": len(picked) - len(tasks)}}


# ============================================================ 子进程
_W = {}


def _winit(server_dir: str, jian: str, threads: int, db_path: str = ""):
    """子进程初始化：加载一次 PP-OCR + 词表，之后复用。"""
    try:
        os.environ["ORT_THREADS"] = str(int(threads or 1))
        os.environ["OMP_NUM_THREADS"] = str(int(threads or 1))
    except Exception:                # noqa: BLE001
        pass
    try:
        if server_dir and server_dir not in sys.path:
            sys.path.insert(0, server_dir)
        import importlib.util
        import onnxruntime as ort

        base = ort.SessionOptions

        class _SO(base):             # 关键：每进程 1~2 线程，否则 N 进程互相抢核反而更慢
            def __init__(self):
                super().__init__()
                self.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "1"))
                self.inter_op_num_threads = 1

        ort.SessionOptions = _SO
        spec = importlib.util.spec_from_file_location("xz_jiantu_w", jian)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _W["eng"] = mod.PPOCR(use_gpu=False)
        # 词表与坐标换算也在子进程做：实测主进程单线程做这两件事会成为瓶颈，
        # 把并行的收益全部吃掉（20 件 / 307 图：并行 230s vs 串行 205s）。
        if db_path:
            import sqlite3 as _sq
            from v3 import images as _im
            con = _sq.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
            con.row_factory = _sq.Row
            _W["words"] = _im.build_words(con)
            _W["wmeta"] = _im.words_meta(con)
            _W["im"] = _im
            con.close()
    except Exception as e:           # noqa: BLE001
        _W["err"] = "%s: %s" % (type(e).__name__, e)
        _W["eng"] = None


def _db_path(conn) -> str:
    """从连接里取出库文件路径，给子进程自己连只读（建词表用）。"""
    try:
        for r in conn.execute("PRAGMA database_list"):
            if (r[1] or "") == "main":
                return r[2] or ""
    except Exception:                # noqa: BLE001
        pass
    return ""


def _wrun(item: dict) -> dict:
    """读一张图，只回 OCR 原文与框，不写库。"""
    iid = int(item["image_id"])
    if _W.get("eng") is None:
        return {"image_id": iid, "ok": False, "error": _W.get("err") or "引擎未加载"}
    path = item.get("current_local_path") or ""
    t0 = time.time()
    try:
        texts = _W["eng"].run(path)
        out = {"image_id": iid, "ok": True, "texts": texts,
               "secs": round(time.time() - t0, 3)}
        ws = _W.get("words")
        im = _W.get("im")
        if ws is not None and im is not None:
            full, hits = [], []
            for t in texts:
                seg = (t.get("text") or "").strip()
                if not seg:
                    continue
                full.append(seg)
                for w, kind, pos in ws.match(seg):
                    hits.append({"word": w, "kind": kind,
                                 "conf": im._match_conf(seg, w),
                                 "snippet": im._snippet(seg, pos, len(w))})
            iw = int(item.get("width") or 0)
            ih = int(item.get("height") or 0)
            if not (iw and ih):
                try:
                    iw, ih = im.image_size(path)
                except Exception:        # noqa: BLE001
                    iw, ih = 0, 0
            try:
                boxes = im.boxes_from_ocr(texts, ws, iw, ih)
            except Exception:            # noqa: BLE001
                boxes = []
            out.update({"full": " ".join(full), "hits": hits, "boxes": boxes,
                        "iw": iw, "ih": ih, "n_seg": len(texts)})
        return out
    except Exception as e:           # noqa: BLE001
        # 长跑里引擎实例可能失效：重建一次再试（与 images.ocr_image 同一策略）
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "xz_jiantu_w2", os.environ.get("JT_PATH", ""))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _W["eng"] = mod.PPOCR(use_gpu=False)
            texts = _W["eng"].run(path)
            return {"image_id": iid, "ok": True, "texts": texts,
                    "secs": round(time.time() - t0, 3), "rebuilt": True,
                    "full": "", "hits": [], "boxes": []}
        except Exception as e2:      # noqa: BLE001
            return {"image_id": iid, "ok": False,
                    "error": "%s: %s" % (type(e2).__name__, e2)}


# ============================================================ 主入口
def run(conn: sqlite3.Connection, pids=None, cap: dict | None = None,
        workers: int = DEFAULT_WORKERS, threads: int = DEFAULT_THREADS,
        force: bool = False, only_missing: bool = True,
        progress=None, should_stop=None, server_dir: str = "", jian: str = "") -> dict:
    """并行把图读完并写库。返回统计。

    progress(event: dict) —— 可选；should_stop() → True 时尽快退出（已写入的保留）。
    """
    from . import images as _images      # 本地导入，避免子进程连带加载重模块

    t_all = time.time()
    t_plan = time.time()
    p = plan(conn, pids=pids, cap=cap, force=force, only_missing=only_missing)
    t_plan_sec = round(time.time() - t_plan, 2)
    tasks, groups = p["tasks"], p["groups"]
    out = {"ok": True, "planned": len(tasks), "done": 0, "ok_images": 0,
           "failed": 0, "reused": 0, "seconds": 0.0, "stopped": False,
           "prepare_sec": t_plan_sec,
           "stat": p["stat"], "workers": int(workers), "threads": int(threads)}
    if not tasks:
        out["seconds"] = round(time.time() - t_all, 1)
        if callable(progress):
            try:
                progress({"stage": "ocr_batch_done", **{k: out[k] for k in
                                                        ("planned", "done", "ok_images",
                                                         "failed", "reused", "seconds")}})
            except Exception:            # noqa: BLE001
                pass
        return out

    if callable(progress):
        # 自证口径：从 run() 进门起算（plan + 读 v3_image + 建词表），不只报 plan 本身
        prep_now = round(time.time() - t_all, 2)
        out["prepare_sec"] = prep_now
        try:
            progress({"stage": "ocr_batch_begin", "planned": len(tasks),
                      "prepare_sec": prep_now,
                      "skipped_done": p["stat"].get("scanned", 0) - p["stat"].get("picked", 0),
                      "dup_saved": p["stat"].get("dup_saved", 0),
                      "workers": int(workers), "threads": int(threads),
                      "title": "预读准备：%d 张，用时 %.2f 秒（%d 进程 × %d 线程 · 去重省 %d 张）"
                               % (len(tasks), prep_now, int(workers), int(threads),
                                  p["stat"].get("dup_saved", 0))})
        except Exception:                # noqa: BLE001
            pass

    # 图片元信息（写库要 role/sequence/尺寸）
    meta: dict[int, dict] = {}
    for r in conn.execute(
            "SELECT image_id, product_id, role, sequence, current_local_path, width, height"
            " FROM v3_image WHERE image_id IN (%s)" % ",".join("?" * len(tasks)),
            [int(x["image_id"]) for x in tasks]):
        d = dict(r)
        meta[int(d["image_id"])] = d

    os.environ["JT_PATH"] = jian or ""
    ctx = mp.get_context("spawn")
    nproc = max(1, min(int(workers), 32))
    pool = ctx.Pool(nproc, initializer=_winit,
                    initargs=(server_dir, jian, int(threads), _db_path(conn)))

    # ★ 词表只建一次：build_words 要读 1.9 万条品牌词 + 违禁词，
    #   放在逐图循环里会成倍拖慢主进程（实测过：这是并行反而更慢的主因之一）。
    _words = _images.build_words(conn)
    _wmeta = _images.words_meta(conn)

    written = 0
    last_tick = 0.0
    beat_stop = threading.Event()

    def _beat():
        """心跳线程：池模式下主线程阻塞在取结果上，没结果时界面会静默。

        注意：不能用 it.next(timeout=…)，本机 Python 3.13 的
        pool.imap_unordered 返回的是 generator，没有 next(timeout)。
        """
        while not beat_stop.wait(2.0):
            if not callable(progress):
                continue
            try:
                progress({"stage": "ocr_batch_tick", "done": out["done"],
                          "planned": len(tasks), "ok_images": out["ok_images"],
                          "failed": out["failed"],
                          "seconds": round(time.time() - t_all, 1),
                          "cpu": out["done"], "gpu": 0,
                          "title": "预读图 %d/%d（CPU %d 进程在跑）"
                                   % (out["done"], len(tasks), int(workers))})
            except Exception:            # noqa: BLE001
                pass

    _beat_th = threading.Thread(target=_beat, daemon=True, name="ocr-beat")
    _beat_th.start()
    try:
        for i, res in enumerate(pool.imap_unordered(_wrun, tasks, chunksize=4), 1):
            if callable(should_stop) and should_stop():
                out["stopped"] = True
                break
            iid = int(res.get("image_id"))
            rep = meta.get(iid) or {}
            sha_key = (rep.get("content_sha256") or "").strip()
            # 同一 sha 的所有图一起回填（去重的意义就在这里）
            targets = []
            for k, ids in groups.items():
                if iid in ids:
                    targets = ids
                    break
            if not targets:
                targets = [iid]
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
                    continue
                # 子进程已经把「文本 / 命中 / 框」都算好了，这里只按目标图补身份字段。
                n_seg = int(res.get("n_seg") or len(res.get("texts") or []))
                full_txt = res.get("full") or ""
                hits = []
                for h in (res.get("hits") or []):
                    h2 = dict(h)
                    h2["image_id"] = tid
                    h2["role"] = img["role"]
                    h2["sequence"] = img["sequence"]
                    hits.append(h2)
                iw, ih = int(res.get("iw") or 0), int(res.get("ih") or 0)
                seg_boxes = res.get("boxes") or []
                _images._save_ocr(conn, img, "ok", n_seg, hits, full_txt,
                                  float(res.get("secs") or 0), boxes=seg_boxes,
                                  img_size=(iw, ih), words_meta=_wmeta, commit=False, mark_image=False)
                if tid != iid:
                    out["reused"] += 1
            written += 1
            out["done"] = i
            if written % 20 == 0:            # 批量提交：把 0.35s/张 的 fsync 摊到 1/20
                try:
                    conn.commit()
                except Exception:            # noqa: BLE001
                    pass
            if res.get("ok"):
                out["ok_images"] += len(targets)
            else:
                out["failed"] += len(targets)
            # 每 10 张一条；「距上次 ≥2 秒」也补一条，避免界面几秒不动
            if callable(progress) and (i % 10 == 0 or i == len(tasks)
                                       or time.time() - last_tick >= 2.0):
                last_tick = time.time()
                try:
                    progress({"stage": "ocr_batch_tick", "done": i, "planned": len(tasks),
                              "ok_images": out["ok_images"], "failed": out["failed"],
                              "seconds": round(time.time() - t_all, 1),
                              "title": "并行预读图 %d/%d（成功图 %d · 失败 %d）"
                                       % (i, len(tasks), out["ok_images"], out["failed"])})
                except Exception:    # noqa: BLE001
                    pass
    finally:
        beat_stop.set()
        # ★ 2026-12-07 实测：pool.terminate() 在本机上要卡 26 秒才返回
        #   （Windows 下等子进程退出，onnxruntime 的线程不肯立刻收），
        #   把并行的收益全吃掉 —— 这是"并行反而更慢"的真正原因。
        #   正常 close + join 秒回；只有 join 卡住才退回 terminate。
        try:
            pool.close()
        except Exception:                # noqa: BLE001
            pass
        try:
            pool.join()
        except Exception:                # noqa: BLE001
            try:
                pool.terminate()
            except Exception:            # noqa: BLE001
                pass

    try:
        conn.commit()
    except Exception:                        # noqa: BLE001
        pass
    out["seconds"] = round(time.time() - t_all, 1)
    if out["done"] == 0 and tasks:           # ★ 0 产出必须显式报错，不许静默
        out["stall"] = ("预读 0 张：%d 个 worker 一条结果都没回来"
                        "（引擎加载失败 / 进程退出），已退回逐件串行" % int(workers))
        if callable(progress):
            try:
                progress({"stage": "warn", "msg": "预读中止：%s" % out["stall"]})
            except Exception:            # noqa: BLE001
                pass
    if callable(progress):
        try:
            progress({"stage": "ocr_batch_done", "planned": len(tasks),
                      "done": out["done"], "ok_images": out["ok_images"],
                      "failed": out["failed"], "reused": out["reused"],
                      "seconds": out["seconds"], "stopped": out["stopped"],
                      "prepare_sec": out.get("prepare_sec"), "stall": out.get("stall", ""),
                      "title": "预读结束：%d/%d 张，成功 %d / 失败 %d，用时 %.1f 秒"
                               "（准备 %.2f 秒）%s%s"
                               % (out["done"], len(tasks), out["ok_images"],
                                  out["failed"], out["seconds"],
                                  float(out.get("prepare_sec") or 0),
                                  "（已按停止提前结束）" if out["stopped"] else "",
                                  ("｜" + out["stall"]) if out.get("stall") else "")})
        except Exception:                # noqa: BLE001
            pass
    return out
