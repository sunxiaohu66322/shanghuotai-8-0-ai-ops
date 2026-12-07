# -*- coding: utf-8 -*-
"""批量 OCR 引擎 —— 检测按图批量、识别按行批量，CPU / CUDA 同一套代码。

为什么要这个模块（2026-12-07 实测）：

    现有 鉴图.py 的 PPOCR 是「一张图 → 一次 det → 每行一次 rec」。
    实测 40 张图：det 250 次 + rec 1449 次调用，单次 rec 只要 21.6ms，
    其中绝大部分是**调用开销**而不是计算 —— 这就是批量的空间。

    同一批 40 张图、同一个模型：
        CPU  单张单行            5.65 张/秒
        CUDA 单张单行            1.07 张/秒   ← GPU 在 batch=1 上完全是负收益
    所以本模块的核心不是"换 GPU"，而是"把 GPU 喂饱"：
        det 一次吃 det_batch 张图
        rec 一次吃 rec_batch 行（跨图收集）
    只有这样 GPU 才有机会超过 CPU。

与旧引擎的关系：
    · 预处理 / 后处理与 鉴图.py 逐行对齐（resize 640、DB 后处理、unclip、48 高 rec），
      保证同一张图出来的框与文字一致；
    · 唯一差异是 det 输入按批次 padding 到同一尺寸（padding 值 = 归一化空间的 0，
      等价于均值色，不引入黑边）。
    · 旧引擎一行不动，本模块是可选加速路径，出问题可整体关掉。
"""
from __future__ import annotations

import os
import time

import numpy as np

DEFAULT_MODEL_DIR = r"J:\aixitong\小猪\xiaozhu4\models\v6"
DET_NAME = "PP-OCRv6_det_small.onnx"
REC_NAME = "PP-OCRv6_rec_small.onnx"
DIC_NAME = "ppocrv6_dict.txt"

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def _norm_chw(img_bgr):
    x = img_bgr.astype(np.float32) / 255.0
    return np.transpose(x, (2, 0, 1))


def det_target(h, w, max_side=640):
    """与 鉴图.py·_det_input 完全一致的目标尺寸（32 的倍数）。"""
    sr = max_side / max(h, w) if max(h, w) > max_side else 1.0
    nh = max(32, int(round(h * sr / 32) * 32))
    nw = max(32, int(round(w * sr / 32) * 32))
    return nh, nw


class FastOCR:
    """批量推理。run_many() 一次处理多张图，内部 det/rec 都是批量的。"""

    def __init__(self, model_dir: str = DEFAULT_MODEL_DIR,
                 providers: list[str] | None = None,
                 det_batch: int = 8, rec_batch: int = 32,
                 threads: int = 0, max_side: int = 640,
                 thresh: float = 0.3, box_thresh: float = 0.5, unclip: float = 1.6,
                 provider_options: list[dict] | None = None, pad_round: int = 0):
        import onnxruntime as ort

        self.model_dir = model_dir
        self.det_batch = max(1, int(det_batch))
        self.rec_batch = max(1, int(rec_batch))
        self.max_side = int(max_side)
        # pad_round>0：把检测输入尺寸向上归并到 N 的倍数（如 128），同桶批量跑。
        #   实测 800 张图有 44 种尺寸、平均每种只有 18 张 → GPU 每批被拆成 1~3 张。
        #   归并到 128 后只剩 12 种、平均每桶 67 张，GPU 才喂得饱。
        self.pad_round = int(pad_round or 0)
        self.thresh, self.box_thresh, self.unclip = thresh, box_thresh, unclip

        so = ort.SessionOptions()
        so.log_severity_level = 3
        if threads:
            so.intra_op_num_threads = int(threads)
            so.inter_op_num_threads = 1

        provs = list(providers or ["CPUExecutionProvider"])
        avail = ort.get_available_providers()
        self.providers = [p for p in provs if p in avail] or ["CPUExecutionProvider"]
        self.dropped = [p for p in provs if p not in avail]
        opts = provider_options if provider_options else None

        det = os.path.join(model_dir, DET_NAME)
        rec = os.path.join(model_dir, REC_NAME)
        kw = {"providers": self.providers}
        if opts and len(opts) == len(self.providers):
            kw["provider_options"] = opts
        self.det = ort.InferenceSession(det, so, **kw)
        self.rec = ort.InferenceSession(rec, so, **kw)
        self.det_in = self.det.get_inputs()[0].name
        self.rec_in = self.rec.get_inputs()[0].name

        with open(os.path.join(model_dir, DIC_NAME), "r", encoding="utf-8") as f:
            self.chars = [" "] + f.read().splitlines()
        self.stats = {"images": 0, "det_calls": 0, "rec_calls": 0, "rec_rows": 0,
                      "det_sec": 0.0, "rec_sec": 0.0, "decode_sec": 0.0,
                      "rows": 0, "chars": 0}

    # ---------------------------------------------------------------- 内部
    def _boxes(self, prob, ratio_w, ratio_h):
        """DB 后处理。与 鉴图.py·_boxes 逐行等价（含 unclip 与 core）。"""
        import cv2
        import pyclipper

        seg = (prob > self.thresh).astype(np.uint8)
        contours, _ = cv2.findContours(seg, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        boxes, scores = [], []
        for c in contours:
            if cv2.contourArea(c) < 12:
                continue
            rect = cv2.minAreaRect(c)
            pts = cv2.boxPoints(rect)
            m = np.zeros_like(seg)
            cv2.fillPoly(m, [pts.astype(np.int32)], 1)
            s = float(prob[m > 0].mean()) if (m > 0).any() else 0.0
            if s < self.box_thresh:
                continue
            boxes.append(pts)
            scores.append(s)
        if not boxes:
            return []
        outs = []
        for pts, s in zip(boxes, scores):
            poly = pyclipper.PyclipperOffset()
            poly.AddPath(pts.tolist(), pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
            ex = poly.Execute(max(2.0, np.sqrt(abs(cv2.contourArea(pts.astype(np.int32))))
                                 * self.unclip * 0.5))
            if not ex:
                continue
            box = np.array(ex[0], np.float32)
            box[:, 0] = np.clip(box[:, 0] * ratio_w, 0, None)
            box[:, 1] = np.clip(box[:, 1] * ratio_h, 0, None)
            core = np.array(pts, np.float32).copy()
            core[:, 0] = np.clip(core[:, 0] * ratio_w, 0, None)
            core[:, 1] = np.clip(core[:, 1] * ratio_h, 0, None)
            outs.append((box.astype(np.int32), float(s), core.astype(np.int32)))
        return outs

    @staticmethod
    def _crop(im, box):
        """轴对齐裁切 + 竖排转正 + 48 高。与 鉴图.py·_rec_one 一致。"""
        import cv2
        H, W = im.shape[:2]
        x0 = int(max(0, box[:, 0].min())); x1 = int(min(W, box[:, 0].max()))
        y0 = int(max(0, box[:, 1].min())); y1 = int(min(H, box[:, 1].max()))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return None
        crop = im[y0:y1, x0:x1]
        h, w = crop.shape[:2]
        if h > w * 1.5:
            crop = np.rot90(crop)
            h, w = crop.shape[:2]
        nh = 48
        nw = max(4, int(round(w * nh / h)))
        nw = min(nw, 4000)
        return cv2.resize(crop, (nw, nh))

    def _decode(self, out_b):
        """CTC 贪心解码（整批）。返回 list[str]。"""
        idx = out_b.argmax(axis=2)                      # (B, T)
        res = []
        for row in idx:
            txt, prev = [], -1
            for i in row:
                if i != prev and 0 < i < len(self.chars):
                    txt.append(self.chars[i])
                prev = i
            res.append("".join(txt).strip())
        return res

    # ---------------------------------------------------------------- 对外
    def run_many(self, paths, on_progress=None):
        """批量识别。返回 [[{'text','box'}...], ...]，与 paths 一一对应。

        ★ 尺寸分组（2026-12-07 实测教训）：
          朴素做法是「整批 padding 到最大尺寸」，结果 200 张里只有 41 张文字与旧引擎一致
          —— 因为 det 看到更大的画布，概率图变了、框也变了；而且 padding 出来的空白
          照样要算，速度反而更慢（4.5 张/秒 vs 旧引擎 5.8）。
          所以：**det 按目标尺寸精确分组**（同组逐像素一致），**rec 按宽度排序后分块**
          （把 padding 浪费压到最小）。
        """
        import cv2

        t_all = time.time()
        imgs = []
        for p in paths:
            try:
                im = cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_COLOR)
            except Exception:               # noqa: BLE001
                im = None
            imgs.append(im)
        t_dec = time.time() - t_all

        results = [[] for _ in imgs]

        # ---- det：按 (nh,nw) 精确分组，组内无 padding ----
        buckets: dict[tuple, list] = {}
        for i, im in enumerate(imgs):
            if im is None:
                continue
            h, w = im.shape[:2]
            nh, nw = det_target(h, w, self.max_side)
            if self.pad_round:
                r0 = self.pad_round
                kh = int((nh + r0 - 1) // r0 * r0)
                kw = int((nw + r0 - 1) // r0 * r0)
                buckets.setdefault((kh, kw, nh, nw), []).append(i)
            else:
                buckets.setdefault((nh, nw, nh, nw), []).append(i)

        t_det = 0.0
        t_crop = 0.0
        rows, owner = [], []
        for (kh, kw, nh, nw), idxs in buckets.items():
            for s0 in range(0, len(idxs), self.det_batch):
                chunk = idxs[s0:s0 + self.det_batch]
                batch = np.zeros((len(chunk), 3, kh, kw), np.float32)
                t_p = time.time()
                for k, i in enumerate(chunk):
                    r = cv2.resize(imgs[i], (nw, nh))
                    x = (r.astype(np.float32) / 255.0 - _MEAN) / _STD
                    batch[k, :, :nh, :nw] = np.transpose(x, (2, 0, 1))
                self.stats["det_pre_sec"] = self.stats.get("det_pre_sec", 0.0) + (time.time() - t_p)
                t0 = time.time()
                prob = self.det.run(None, {self.det_in: batch})[0][:, 0]
                t_det += time.time() - t0
                self.stats["det_calls"] += 1

                t1 = time.time()
                for k, i in enumerate(chunk):
                    h, w = imgs[i].shape[:2]
                    rw, rh = w / float(nw), h / float(nh)
                    for box, score, core in self._boxes(prob[k, :nh, :nw], rw, rh):
                        crop = self._crop(imgs[i], box)
                        if crop is None:
                            continue
                        rows.append(crop)
                        owner.append((i, box, score))
                t_crop += time.time() - t1

        # ---- rec：按宽度排序分块，块内 padding 到本块最大宽 ----
        t_rec = 0.0
        if rows:
            order_r = sorted(range(len(rows)), key=lambda k: rows[k].shape[1])
            for s0 in range(0, len(order_r), self.rec_batch):
                sel = order_r[s0:s0 + self.rec_batch]
                wmax = max(rows[k].shape[1] for k in sel)
                arr = np.zeros((len(sel), 3, 48, wmax), np.float32)
                t_p = time.time()
                for n, k in enumerate(sel):
                    c = rows[k]
                    arr[n, :, :, :c.shape[1]] = _norm_chw(c)
                self.stats["rec_pre_sec"] = self.stats.get("rec_pre_sec", 0.0) + (time.time() - t_p)
                t0 = time.time()
                out = self.rec.run(None, {self.rec_in: arr})[0]
                t_rec += time.time() - t0
                texts = self._decode(out)
                t2 = time.time()
                for k, txt in zip(sel, texts):
                    if txt:
                        i, box, score = owner[k]
                        # 记 _k 是为了最后按「det 出框顺序」还原 —— rec 是按宽度重排过的，
                        # 直接按解码顺序写回会让同一张图的文字顺序变掉（实测 200 张只有 45 张一致）
                        results[i].append({"_k": k, "text": txt, "box": box.tolist(),
                                           "score": score})
                self.stats["rec_calls"] += 1
                self.stats["rec_rows"] += len(sel)
                t_rec += time.time() - t2

        for r in results:                # 还原 det 出框顺序
            if r and "_k" in r[0]:
                r.sort(key=lambda x: x["_k"])
                for x in r:
                    x.pop("_k", None)

        self.stats["images"] += len(imgs)
        self.stats["det_sec"] += t_det
        self.stats["rec_sec"] += t_rec
        self.stats["decode_sec"] += t_dec
        self.stats["crop_sec"] = self.stats.get("crop_sec", 0.0) + t_crop
        self.stats["rows"] += sum(len(r) for r in results)
        self.stats["chars"] += sum(len(x["text"]) for r in results for x in r)
        self.stats["last_total_sec"] = round(time.time() - t_all, 3)
        if callable(on_progress):
            try:
                on_progress(len(imgs), self.stats)
            except Exception:               # noqa: BLE001
                pass
        return results

    def run_one(self, path):
        r = self.run_many([path])
        return r[0] if r else []


def make_engine(kind: str = "cpu", **kw):
    """kind: cpu / cuda / cuda_fp16（fp16 需外部提供 fp16 模型目录）。"""
    if kind == "cpu":
        kw.setdefault("providers", ["CPUExecutionProvider"])
    elif kind == "cuda":
        kw.setdefault("providers", ["CUDAExecutionProvider", "CPUExecutionProvider"])
    else:
        raise ValueError(kind)
    return FastOCR(**kw)
