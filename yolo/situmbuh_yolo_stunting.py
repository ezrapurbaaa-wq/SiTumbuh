import copy
import json
import math
import os
import re
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
import serial
from serial.tools import list_ports
from ultralytics import YOLO

try:
    from pygrowup import Calculator
    HAS_PYGROWUP = True
except ImportError:
    Calculator = None
    HAS_PYGROWUP = False

# ==================================================================
# KONFIGURASI PERANGKAT & MODEL
# ==================================================================
SERIAL_PORT = "com3"
BAUD_RATE = 115200
CAM_INDEX = 0
# Rotasi kamera agar tampil vertikal: 0 (normal), 90 (searah jarum jam), 180, 270 (berlawanan jarum jam)
CAM_ROTATE = 270
FRAME_W, FRAME_H = 640, 480
WEB_PORT = 8080

# Model YOLO Pose (otomatis diunduh Ultralytics saat pertama kali dijalankan)
YOLO_MODEL_PATH = "yolo11n-pose.pt"
# Model segmentasi untuk mencari ubun-ubun dari siluet kepala, bukan dari tepi atas
# bounding box (tepi atas bbox ikut naik bila tangan terangkat). Set False bila
# komputer terlalu lambat; sistem otomatis kembali memakai tepi atas bbox.
USE_SEG_HEAD = True
YOLO_SEG_PATH = "yolo11n-seg.pt"
SKALA_PATH = "skala.json"

# Batas berat yang masuk akal; di luar ini dianggap data rusak
BERAT_MIN_KG, BERAT_MAX_KG = 0.0, 200.0
# Jika tidak ada baris valid dari ESP32 selama ini (detik), data dianggap basi
SERIAL_STALE_S = 2.0

KPT_CONF = 0.4  # ambang confidence keypoint

# ---------------- Kalibrasi multi-titik ----------------
MIN_CALIB_SPAN_CM = 50.0     # rentang tinggi antar titik kalibrasi minimal
MAX_OFFLINE_PX = 20.0        # simpangan maks. titik dari garis marker (semua titik harus segaris)
CALIB_RMSE_WARN_CM = 0.5     # di atas ini kalibrasi dianggap kurang teliti
CORR_SLOPE_RANGE = (0.90, 1.10)  # slope koreksi di luar rentang ini = geometri kalibrasi salah

# ---------------- Gerbang posisi & postur ----------------
# Semua nilai di blok ini adalah titik awal, bukan hasil validasi. Sesuaikan dengan data alatmu.
ZONE_HALF_WIDTH_CM = 25.0    # jarak horizontal maks. titik tengah kaki dari garis marker
ANKLE_H_MIN_CM, ANKLE_H_MAX_CM = 0.0, 11.0  # tinggi terkalibrasi pergelangan kaki yang dianggap "di titik ukur"
KNEE_MIN_DEG = 165.0
LEAN_MAX_DEG = 6.0

# ---------------- Sesi pengukuran per subjek ----------------
PRESENCE_KG = 1.0            # timbangan dianggap terisi bila berat >= ini
ABSENT_RESET_S = 1.5         # subjek hilang dari area ukur selama ini -> sesi baru
HEIGHT_WINDOW = 15           # jumlah frame valid untuk satu hasil tinggi
HEIGHT_MAX_SD_CM = 0.8       # simpangan baku maks. di jendela agar dianggap stabil

# Format baris dari firmware ESP32:
# State: READY | Raw: 0.3 g | Filter: 0.1 g | Tampil: 0.0 g
LINE_RE = re.compile(
    r"State:\s*(.*?)\s*\|\s*Raw:\s*(-?\d+(?:\.\d+)?)\s*g\s*\|\s*"
    r"Filter:\s*(-?\d+(?:\.\d+)?)\s*g\s*\|\s*Tampil:\s*(-?\d+(?:\.\d+)?)\s*g"
)

# Indeks 17 Keypoint COCO pada Ultralytics YOLO Pose
NOSE = 0
L_EYE, R_EYE = 1, 2
L_EAR, R_EAR = 3, 4
L_SHOULDER, R_SHOULDER = 5, 6
L_ELBOW, R_ELBOW = 7, 8
L_WRIST, R_WRIST = 9, 10
L_HIP, R_HIP = 11, 12
L_KNEE, R_KNEE = 13, 14
L_ANKLE, R_ANKLE = 15, 16

POSE_CONNECTIONS = [
    (L_SHOULDER, R_SHOULDER),
    (L_SHOULDER, L_HIP), (R_SHOULDER, R_HIP),
    (L_HIP, R_HIP),
    (L_HIP, L_KNEE), (L_KNEE, L_ANKLE),
    (R_HIP, R_KNEE), (R_KNEE, R_ANKLE),
    (L_SHOULDER, L_ELBOW), (L_ELBOW, L_WRIST),
    (R_SHOULDER, R_ELBOW), (R_ELBOW, R_WRIST),
]

# ==================================================================
# STATE GLOBAL (THREAD-SAFE)
# ==================================================================
state_lock = threading.Lock()
latest_state = {
    "tinggi_live_cm": None,   # tinggi per frame (sudah dikoreksi), hanya untuk tampilan
    "raw_live_cm": None,      # tinggi per frame sebelum koreksi
    "ankle_h_cm": None,       # tinggi terkalibrasi pergelangan kaki (diagnostik posisi)
    "head_src": "-",          # sumber ubun-ubun: segmentasi / bbox
    "berat_live_kg": None,
    "scale_state": "-",
    "status": "Menunggu...",
    "valid": False,
    "fps": 0.0,
    "raw_serial": "",
}
latest_jpeg = None
serial_ts = 0.0


def default_scale():
    return {
        "locked": False,
        "points": [],        # [[x_px, y_px, tinggi_cm], ...] titik tanda pada marker
        "model": None,       # hasil fit_vertical_model()
        "corr_pairs": [],    # [[tinggi_alat_cm, tinggi_acuan_cm], ...]
        "slope": 1.0,
        "intercept": 0.0,
        "corr_rmse_cm": None,
    }


scale_lock = threading.Lock()
scale_cfg = default_scale()

ser_lock = threading.Lock()
ser_obj = None

zscore_calc = Calculator(adjust_height_data=False, adjust_weight_scores=False) if HAS_PYGROWUP else None


# ==================================================================
# MODEL KALIBRASI VERTIKAL (MULTI-TITIK, PROYEKTIF 1-D)
# ------------------------------------------------------------------
# Titik-titik pada satu garis lurus di dunia nyata (marker) dipetakan kamera
# pinhole ke garis di gambar lewat transformasi proyektif 1-D:
#       h = (a*s + b) / (c*s + 1)
# s = posisi titik di sepanjang garis marker pada gambar (ternormalisasi).
# Model ini tetap benar walaupun kamera menunduk/mendongak, sedangkan model
# 2 titik (px_per_cm konstan) hanya benar bila sensor kamera sejajar marker.
# ==================================================================
def model_h(model, pt):
    """Tinggi (cm) dari sebuah titik gambar menurut model kalibrasi."""
    mx, my = model["mean"]
    ux, uy = model["u"]
    s = ((float(pt[0]) - mx) * ux + (float(pt[1]) - my) * uy) / model["S"]
    a, b, c = model["coef"]
    return float((a * s + b) / (c * s + 1.0))


def model_point(model, h_cm):
    """Titik gambar pada garis marker untuk tinggi h_cm (invers model_h)."""
    a, b, c = model["coef"]
    den = a - c * h_cm
    if abs(den) < 1e-9:
        return None
    s = (h_cm - b) / den
    mx, my = model["mean"]
    ux, uy = model["u"]
    S = model["S"]
    return np.array([mx + ux * s * S, my + uy * s * S], dtype=np.float64)


def model_px_per_cm_at(model, h_cm):
    """Skala lokal (px per cm) di sekitar tinggi h_cm."""
    a, b, c = model["coef"]
    s = (h_cm - b) / (a - c * h_cm)
    dh_ds = (a - c * b) / (c * s + 1.0) ** 2
    return float(model["S"] / dh_ds)


def model_jarak_px(model, pt):
    """Jarak tegak lurus (px) sebuah titik dari garis marker."""
    mx, my = model["mean"]
    ux, uy = model["u"]
    return abs((float(pt[0]) - mx) * (-uy) + (float(pt[1]) - my) * ux)


def fit_vertical_model(points):
    if len(points) < 2:
        raise ValueError("Minimal 2 titik kalibrasi (disarankan >= 4).")
    P = np.array([[p[0], p[1]] for p in points], dtype=np.float64)
    H = np.array([p[2] for p in points], dtype=np.float64)
    if len(np.unique(np.round(H, 3))) != len(H):
        raise ValueError("Ada dua titik dengan nilai tinggi (cm) yang sama.")
    if np.ptp(H) < MIN_CALIB_SPAN_CM:
        raise ValueError(f"Rentang tinggi titik kalibrasi minimal {MIN_CALIB_SPAN_CM:.0f} cm.")

    mean = P.mean(axis=0)
    d = (P[1] - P[0]) if len(P) == 2 else np.linalg.svd(P - mean)[2][0]
    u = d / (np.linalg.norm(d) + 1e-12)
    s = (P - mean) @ u
    if np.corrcoef(s, H)[0, 1] < 0:   # arahkan u ke arah cm membesar
        u, s = -u, -s
    if u[1] >= 0:  # gambar sudah dirotasi tegak: cm membesar harus ke ATAS (y mengecil)
        raise ValueError("Urutan klik terbalik: titik bernilai cm lebih besar harus berada lebih atas di gambar.")
    S = float(np.ptp(s))
    if S < 40.0:
        raise ValueError("Titik kalibrasi terlalu berdekatan di gambar (< 40 px).")
    off = np.abs((P - mean) @ np.array([-u[1], u[0]]))
    if off.max() > MAX_OFFLINE_PX:
        raise ValueError(
            f"Titik tidak segaris (simpangan {off.max():.0f} px). Klik semua titik tepat pada marker yang sama."
        )
    order = np.argsort(s)
    if np.any(np.diff(H[order]) <= 0):
        raise ValueError("Urutan titik tidak konsisten: titik bernilai cm lebih besar harus lebih atas di gambar.")

    sn = s / S
    tipe, coef = "linear", None
    if len(P) >= 3:
        A = np.column_stack([sn, np.ones_like(sn), -sn * H])
        a, b, c = np.linalg.lstsq(A, H, rcond=None)[0]
        grid = np.linspace(sn.min() - 0.5, sn.max() + 0.5, 101)  # termasuk ekstrapolasi 50%
        den = c * grid + 1.0
        if np.all(den > 0.2) and np.all(np.diff((a * grid + b) / den) > 0):
            tipe, coef = "proyektif", [float(a), float(b), float(c)]
    if coef is None:
        a, b = np.polyfit(sn, H, 1)
        coef = [float(a), float(b), 0.0]

    model = {"type": tipe, "mean": mean.tolist(), "u": u.tolist(), "S": S, "coef": coef}
    res = H - np.array([model_h(model, p) for p in P])
    n_par = 3 if tipe == "proyektif" else 2
    model["rmse_cm"] = float(np.sqrt(np.mean(res ** 2))) if len(P) > n_par else None
    model["max_res_cm"] = float(np.max(np.abs(res)))
    model["px_per_cm"] = float(S / np.ptp(H))
    model["n"] = int(len(P))
    model["min_cm"] = float(H.min())
    model["max_cm"] = float(H.max())
    return model


def peringatan_kalibrasi(model):
    w = []
    n = model["n"]
    if n == 2:
        w.append("Hanya 2 titik: model linear, tidak mengoreksi kemiringan kamera dan tidak bisa divalidasi. Pakai >= 4 titik.")
    elif model["type"] == "linear":
        w.append("Fit proyektif tidak stabil, dipakai model linear. Periksa ulang posisi klik.")
    elif n == 3:
        w.append("3 titik: model proyektif pas tepat sehingga galat tidak terukur. Pakai >= 4 titik.")
    if model["rmse_cm"] is not None and model["rmse_cm"] > CALIB_RMSE_WARN_CM:
        w.append(
            f"RMSE {model['rmse_cm']:.2f} cm > {CALIB_RMSE_WARN_CM} cm: klik ulang lebih teliti "
            "(perbesar tampilan) atau periksa distorsi lensa."
        )
    if model["min_cm"] > 5.0:
        w.append(f"Titik terendah {model['min_cm']:.0f} cm: titik 0 cm (permukaan pijakan) sebaiknya ikut diklik.")
    return w


def fit_correction(pairs):
    """Koreksi statistik terhadap alat baku (microtoise/stadiometer).
    < 3 pasangan atau rentang < 15 cm -> hanya offset (slope tidak bisa diestimasi stabil)."""
    if not pairs:
        return 1.0, 0.0, None
    raw = np.array([p[0] for p in pairs], dtype=np.float64)
    ref = np.array([p[1] for p in pairs], dtype=np.float64)
    if len(pairs) < 3 or np.ptp(raw) < 15.0:
        slope, intercept = 1.0, float(np.mean(ref - raw))
    else:
        slope, intercept = np.polyfit(raw, ref, 1)
    pred = slope * raw + intercept
    rmse = float(np.sqrt(np.mean((ref - pred) ** 2))) if len(pairs) >= 3 else None
    return float(slope), float(intercept), rmse


# ==================================================================
# PENYIMPANAN KALIBRASI (skala.json)
# ==================================================================
def _parse_pt(pt):
    if isinstance(pt, dict):
        return float(pt["x"]), float(pt["y"])
    return float(pt[0]), float(pt[1])


def load_scale():
    cfg = default_scale()
    if not os.path.exists(SKALA_PATH):
        return cfg
    try:
        with open(SKALA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"[skala] Gagal membaca {SKALA_PATH}: {e}")
        return cfg

    pts = data.get("points")
    if not pts and data.get("floor_pt") and data.get("top_pt") and data.get("ref_cm"):
        # Format lama (2 titik): ubah ke format multi-titik
        fx, fy = _parse_pt(data["floor_pt"])
        tx, ty = _parse_pt(data["top_pt"])
        pts = [[fx, fy, 0.0], [tx, ty, float(data["ref_cm"])]]
    if pts:
        try:
            cfg["points"] = [[float(p[0]), float(p[1]), float(p[2])] for p in pts]
            cfg["model"] = fit_vertical_model(cfg["points"])
            cfg["locked"] = bool(data.get("locked", True))
        except (ValueError, TypeError, IndexError) as e:
            print(f"[skala] Kalibrasi tersimpan tidak valid ({e}); silakan kalibrasi ulang.")
            return default_scale()

    # Koreksi TIDAK lagi di-reset ke 1.0/0.0 saat program dinyalakan
    cfg["corr_pairs"] = [[float(a), float(b)] for a, b in (data.get("corr_pairs") or [])]
    cfg["slope"], cfg["intercept"], cfg["corr_rmse_cm"] = fit_correction(cfg["corr_pairs"])
    return cfg


def save_scale(cfg):
    with open(SKALA_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def calibrate_and_lock(points):
    pts = [[float(p[0]), float(p[1]), float(p[2])] for p in points]
    model = fit_vertical_model(pts)
    with scale_lock:
        scale_cfg.update(
            locked=True, points=pts, model=model,
            # Geometri berubah -> koreksi lama tidak berlaku lagi
            corr_pairs=[], slope=1.0, intercept=0.0, corr_rmse_cm=None,
        )
        snapshot = copy.deepcopy(scale_cfg)
    save_scale(snapshot)
    sesi.reset("Kalibrasi baru dikunci")
    return snapshot


def unlock_calibration():
    with scale_lock:
        scale_cfg.update(default_scale())
        snapshot = copy.deepcopy(scale_cfg)
    save_scale(snapshot)
    sesi.reset("Kalibrasi dibuka")
    return snapshot


def add_correction(ref_cm, sesi_id=None):
    ref_cm = float(ref_cm)
    if not (30.0 <= ref_cm <= 200.0):
        raise ValueError("Tinggi acuan harus 30-200 cm.")
    snap = sesi.snapshot(1.0, 0.0)
    if sesi_id is not None and int(sesi_id) != snap["id"]:
        raise ValueError("Subjek sudah berganti. Ukur ulang sebelum menyimpan pasangan koreksi.")
    raw = snap["raw_final_cm"]
    if raw is None:
        raise ValueError("Belum ada tinggi final (stabil) untuk subjek saat ini.")
    with scale_lock:
        if not scale_cfg["locked"]:
            raise ValueError("Kunci kalibrasi terlebih dahulu.")
        pairs = scale_cfg["corr_pairs"] + [[round(raw, 2), round(ref_cm, 1)]]
        slope, intercept, rmse = fit_correction(pairs)
        lo, hi = CORR_SLOPE_RANGE
        if not (lo <= slope <= hi):
            raise ValueError(
                f"Slope regresi {slope:.3f} di luar {lo}-{hi}. Galat bersifat skala: perbaiki kalibrasi "
                "titik marker, jangan ditambal dengan regresi. Pasangan ini tidak disimpan."
            )
        scale_cfg.update(corr_pairs=pairs, slope=slope, intercept=intercept, corr_rmse_cm=rmse)
        snapshot = copy.deepcopy(scale_cfg)
    save_scale(snapshot)
    w = []
    if len(pairs) < 3:
        w.append("Koreksi masih offset saja (n < 3). Kumpulkan >= 5 subjek dengan rentang TB >= 15 cm.")
    if slope == 1.0 and abs(intercept) > 3.0:
        w.append(
            f"Offset {intercept:+.1f} cm cukup besar: cek apakah titik 0 cm marker sejajar permukaan pijakan "
            "dan marker berdiri di posisi badan anak."
        )
    return snapshot, w


def reset_correction():
    with scale_lock:
        scale_cfg.update(corr_pairs=[], slope=1.0, intercept=0.0, corr_rmse_cm=None)
        snapshot = copy.deepcopy(scale_cfg)
    save_scale(snapshot)
    return snapshot


# ==================================================================
# SESI PENGUKURAN PER SUBJEK
# ------------------------------------------------------------------
# Satu sesi = satu anak. Tinggi final = median dari HEIGHT_WINDOW frame valid
# yang sebarannya <= HEIGHT_MAX_SD_CM. Berat final = berat saat ESP32 LOCKED.
# Keduanya dibuang otomatis saat anak pergi (hilang dari area ukur atau turun
# dari timbangan), sehingga data anak sebelumnya tidak terbawa.
# ==================================================================
class SesiUkur:
    def __init__(self):
        self._lock = threading.Lock()
        self._id = 0
        self._scale_terisi = False
        self._reset_unlocked("Sistem dimulai")

    def _reset_unlocked(self, alasan):
        self._id += 1
        self.state = "KOSONG"
        self.buf = deque(maxlen=HEIGHT_WINDOW)
        self.raw_final_cm = None
        self.sd_final_cm = None
        self.berat_final_kg = None
        self.last_seen = None
        self.alasan = alasan

    def reset(self, alasan="Reset manual"):
        with self._lock:
            self._reset_unlocked(alasan)

    def ukur_ulang_tinggi(self):
        with self._lock:
            self.buf.clear()
            self.raw_final_cm = None
            self.sd_final_cm = None
            if self.state != "KOSONG":
                self.state = "MENGUKUR"

    def update_vision(self, hadir, raw_cm, now):
        with self._lock:
            if not hadir:
                if (
                    self.state != "KOSONG"
                    and self.last_seen is not None
                    and now - self.last_seen > ABSENT_RESET_S
                ):
                    self._reset_unlocked("Subjek meninggalkan area ukur")
                return
            self.last_seen = now
            if self.state == "KOSONG":
                self.state = "MENGUKUR"
            if self.raw_final_cm is not None or raw_cm is None:
                return
            self.buf.append(float(raw_cm))
            if len(self.buf) == self.buf.maxlen:
                arr = np.asarray(self.buf)
                sd = float(np.std(arr, ddof=1))
                if sd <= HEIGHT_MAX_SD_CM:
                    self.raw_final_cm = float(np.median(arr))
                    self.sd_final_cm = sd
                    self.state = "SELESAI"

    def update_berat(self, kg, scale_state):
        with self._lock:
            terisi = kg >= PRESENCE_KG
            if self._scale_terisi and not terisi and (self.state != "KOSONG" or self.berat_final_kg is not None):
                self._reset_unlocked("Subjek turun dari timbangan")
            self._scale_terisi = terisi
            if terisi and scale_state == "LOCKED" and self.berat_final_kg is None:
                self.berat_final_kg = round(float(kg), 2)

    def snapshot(self, slope, intercept):
        with self._lock:
            sd_buf = float(np.std(np.asarray(self.buf), ddof=1)) if len(self.buf) >= 3 else None
            tf = None
            if self.raw_final_cm is not None:
                tf = round(slope * self.raw_final_cm + intercept, 1)
            return {
                "id": self._id,
                "state": self.state,
                "alasan": self.alasan,
                "n_frame": len(self.buf),
                "n_target": HEIGHT_WINDOW,
                "sd_buf_cm": round(sd_buf, 2) if sd_buf is not None else None,
                "raw_final_cm": round(self.raw_final_cm, 2) if self.raw_final_cm is not None else None,
                "tinggi_final_cm": tf,
                "sd_final_cm": round(self.sd_final_cm, 2) if self.sd_final_cm is not None else None,
                "berat_final_kg": self.berat_final_kg,
                "timbangan_terisi": self._scale_terisi,
            }


sesi = SesiUkur()


# ==================================================================
# KLASIFIKASI STUNTING & STATUS GIZI (PERMENKES NO. 2 TAHUN 2020)
# ==================================================================
def classify_tbu(z):
    if z < -3.0:
        return "Sangat pendek (Severely stunted)", "danger", True
    if z < -2.0:
        return "Pendek (Stunted)", "warn", True
    if z <= 3.0:
        return "Normal", "ok", False
    return "Tinggi", "ok", False


def classify_bbu(z):
    if z < -3.0:
        return "Berat badan sangat kurang (Severely underweight)", "danger"
    if z < -2.0:
        return "Berat badan kurang (Underweight)", "warn"
    if z <= 1.0:
        return "Berat badan normal", "ok"
    return "Risiko berat badan lebih", "warn"


def classify_bbtb(z):
    if z < -3.0:
        return "Gizi buruk (Severely wasted)", "danger"
    if z < -2.0:
        return "Gizi kurang (Wasted)", "warn"
    if z <= 1.0:
        return "Gizi baik (Normal)", "ok"
    if z <= 2.0:
        return "Berisiko gizi lebih (Possible risk of overweight)", "warn"
    if z <= 3.0:
        return "Gizi lebih (Overweight)", "warn"
    return "Obesitas (Obese)", "danger"


def evaluate_antropometri(tinggi_cm, berat_kg, usia_bulan, jenis_kelamin):
    if not HAS_PYGROWUP or zscore_calc is None:
        return {
            "ok": False,
            "error": "Library 'pygrowup' belum terpasang. Jalankan: pip install pygrowup",
        }

    try:
        usia = int(usia_bulan)
        tb = float(tinggi_cm)
        bb = float(berat_kg)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Data tinggi, berat, atau usia tidak valid."}

    if not (0 <= usia <= 60):
        return {"ok": False, "error": "Standar Permenkes No. 2/2020 ini untuk usia 0–60 bulan."}
    if tb <= 0 or bb <= 0:
        return {"ok": False, "error": "Tinggi badan dan berat badan harus > 0."}

    jk = str(jenis_kelamin).strip().upper()
    sex = "M" if jk in ("L", "M", "LAKI-LAKI", "MALE") else "F"

    # Sesuai Permenkes No. 2 Tahun 2020:
    # Anak usia 0-24 bulan yang diukur berdiri dikoreksi +0.7 cm menjadi Panjang Badan (PB)
    tb_koreksi = tb + 0.7 if usia <= 24 else tb
    koreksi_ket = "Dikoreksi +0.7 cm (ukur berdiri <=24 bln)" if usia <= 24 else "Tanpa koreksi (>24 bln)"

    try:
        z_tbu = float(zscore_calc.lhfa(tb_koreksi, usia, sex))
        z_bbu = float(zscore_calc.wfa(bb, usia, sex))
        if usia < 24:
            z_bbtb = float(zscore_calc.wfl(bb, usia, sex, height=tb_koreksi))
        else:
            z_bbtb = float(zscore_calc.wfh(bb, usia, sex, height=tb_koreksi))
    except Exception as e:
        return {"ok": False, "error": f"Gagal menghitung Z-score (periksa rentang TB/usia): {e}"}

    tbu_label, tbu_sev, is_stunted = classify_tbu(z_tbu)
    bbu_label, bbu_sev = classify_bbu(z_bbu)
    bbtb_label, bbtb_sev = classify_bbtb(z_bbtb)

    return {
        "ok": True,
        "usia_bulan": usia,
        "jenis_kelamin": "Laki-laki" if sex == "M" else "Perempuan",
        "tinggi_ukur_cm": round(tb, 1),
        "tinggi_standar_cm": round(tb_koreksi, 1),
        "koreksi_ket": koreksi_ket,
        "berat_kg": round(bb, 2),
        "stunting": is_stunted,
        "kesimpulan": "STUNTING" if is_stunted else "TIDAK STUNTING",
        "tb_u": {"z": round(z_tbu, 2), "kategori": tbu_label, "level": tbu_sev},
        "bb_u": {"z": round(z_bbu, 2), "kategori": bbu_label, "level": bbu_sev},
        "bb_tb": {"z": round(z_bbtb, 2), "kategori": bbtb_label, "level": bbtb_sev},
    }


# ==================================================================
# SERIAL LOAD CELL (ESP32)
# ==================================================================
def find_serial_port():
    ports = list(list_ports.comports())
    names = [p.device for p in ports]
    for p in ports:
        if p.device.lower() == SERIAL_PORT.lower():
            return p.device, names
    for p in ports:
        desc = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in desc for k in ("cp210", "ch340", "uart", "usb serial", "silicon labs")):
            return p.device, names
    return SERIAL_PORT, names


def open_serial():
    port_name, avail = find_serial_port()
    s = serial.Serial()
    s.port = port_name
    s.baudrate = BAUD_RATE
    s.timeout = 1
    s.dtr = False
    s.rts = False
    try:
        s.open()
    except Exception as e:
        avail_str = ", ".join(avail) if avail else "tidak ada"
        raise RuntimeError(f"{e} (Port tersedia: {avail_str})")
    return s, port_name


def serial_loop():
    global ser_obj, serial_ts
    while True:
        s = None
        try:
            s, active_port = open_serial()
            with ser_lock:
                ser_obj = s
            with state_lock:
                latest_state["raw_serial"] = f"Terhubung ke {active_port}"
            while True:
                line = s.readline().decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                m = LINE_RE.search(line)
                with state_lock:
                    latest_state["raw_serial"] = line[:160]
                if not m:
                    continue
                kg = float(m.group(4)) / 1000.0
                if not (BERAT_MIN_KG <= kg <= BERAT_MAX_KG):
                    continue
                st = m.group(1).strip().strip("*").strip()
                with state_lock:
                    latest_state["scale_state"] = st
                    latest_state["berat_live_kg"] = round(kg, 3)
                    serial_ts = time.time()
                # Di luar state_lock agar tidak ada penguncian bersarang
                sesi.update_berat(kg, st)
        except Exception as e:
            with state_lock:
                latest_state["raw_serial"] = f"ERR serial: {e}"
        finally:
            with ser_lock:
                ser_obj = None
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
        time.sleep(2)


def send_tare():
    with ser_lock:
        if ser_obj is None:
            return False
        ser_obj.write(b"t")
        ser_obj.flush()
    sesi.reset("Tare timbangan")
    return True


# ==================================================================
# VISION: PEMILIHAN SUBJEK, UBUN-UBUN, GERBANG POSTUR
# ==================================================================
def angle_deg(a, b, c):
    ba, bc = a - b, c - b
    cosv = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-9)
    return math.degrees(math.acos(np.clip(cosv, -1.0, 1.0)))


def iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return float(inter / union) if union > 0 else 0.0


def titik_kaki(pts, vis, box):
    if vis[L_ANKLE] >= KPT_CONF and vis[R_ANKLE] >= KPT_CONF:
        return (pts[L_ANKLE] + pts[R_ANKLE]) / 2.0
    return np.array([(box[0] + box[2]) / 2.0, box[3]], dtype=np.float64)


def pilih_subjek(kxy, kcf, boxes, model):
    """Pilih orang yang kakinya paling dekat ke titik ukur (garis marker, level 0 cm).
    Mengembalikan (indeks, berada_di_area_ukur)."""
    if model is None:
        area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
        return int(np.argmax(area)), False
    ppc = model_px_per_cm_at(model, 0.0)
    best, best_key, best_ok = 0, (True, float("inf")), False
    for i in range(len(boxes)):
        f = titik_kaki(kxy[i], kcf[i], boxes[i])
        d_cm = model_jarak_px(model, f) / ppc
        h_f = model_h(model, f)
        in_zone = d_cm <= ZONE_HALF_WIDTH_CM and -20.0 <= h_f <= 30.0
        key = (not in_zone, d_cm)
        if key < best_key:
            best, best_key, best_ok = i, key, in_zone
    return best, best_ok


def mask_untuk_box(seg_res, box, fw, fh):
    """Ambil mask segmentasi milik orang yang sama (IoU bbox tertinggi)."""
    if seg_res is None or seg_res.masks is None or seg_res.boxes is None or len(seg_res.boxes) == 0:
        return None
    sboxes = seg_res.boxes.xyxy.cpu().numpy()
    ious = [iou(box, sb) for sb in sboxes]
    j = int(np.argmax(ious))
    if ious[j] < 0.5:
        return None
    m = seg_res.masks.data[j].cpu().numpy()
    if m.shape != (fh, fw):
        m = cv2.resize(m, (fw, fh), interpolation=cv2.INTER_LINEAR)
    return m > 0.5


def cari_ubun_ubun(pts, vis, box, seg_mask):
    """Titik tertinggi siluet di kolom selebar kepala (di atas wajah).
    Fallback: tepi atas bbox (kurang akurat; ikut naik bila tangan terangkat)."""
    ok = [i for i in (NOSE, L_EYE, R_EYE, L_EAR, R_EAR) if vis[i] >= KPT_CONF]
    hx = float(np.mean([pts[i][0] for i in ok]))
    y_wajah = float(min(pts[i][1] for i in ok))
    if vis[L_EAR] >= KPT_CONF and vis[R_EAR] >= KPT_CONF:
        lebar = abs(float(pts[L_EAR][0] - pts[R_EAR][0]))
    elif vis[L_EYE] >= KPT_CONF and vis[R_EYE] >= KPT_CONF:
        lebar = 2.2 * abs(float(pts[L_EYE][0] - pts[R_EYE][0]))
    else:
        lebar = 0.2 * float(box[2] - box[0])
    half = max(4.0, 0.3 * lebar)

    if seg_mask is not None:
        h, w = seg_mask.shape
        x0, x1 = int(max(0, hx - half)), int(min(w, hx + half + 1))
        y_lim = int(max(0, min(h, y_wajah)))
        if x1 - x0 >= 3 and y_lim > 0:
            cnt = seg_mask[:y_lim, x0:x1].sum(axis=1)
            rows = np.nonzero(cnt >= max(2, int(0.15 * (x1 - x0))))[0]
            if rows.size:
                return np.array([hx, float(rows[0])], dtype=np.float64), "segmentasi"
    return np.array([hx, float(box[1])], dtype=np.float64), "bbox"


def ukur_subjek(pts, vis, box, seg_mask, model):
    """Mengembalikan (tinggi_cm_mentah | None, status, info)."""
    info = {"ankle_h_cm": None, "head_src": "-", "head_pt": None}

    def ok(i):
        return vis[i] >= KPT_CONF

    if not (ok(NOSE) or ok(L_EYE) or ok(R_EYE)):
        return None, "Kepala/wajah belum terdeteksi (hadap kamera)", info
    if not (ok(L_ANKLE) and ok(R_ANKLE)):
        return None, "Kedua pergelangan kaki harus terlihat", info

    # Gerbang kedalaman: kaki harus berada di titik tempat marker dikalibrasi.
    # Maju ke kamera -> terbaca lebih rendah; mundur / berjinjit -> lebih tinggi.
    ankle_h = 0.5 * (model_h(model, pts[L_ANKLE]) + model_h(model, pts[R_ANKLE]))
    info["ankle_h_cm"] = round(ankle_h, 1)
    if not (ANKLE_H_MIN_CM <= ankle_h <= ANKLE_H_MAX_CM):
        return None, f"Kaki tidak di titik ukur / berjinjit (pergelangan {ankle_h:.1f} cm)", info

    if all(ok(i) for i in (L_HIP, R_HIP, L_KNEE, R_KNEE)):
        knee = min(
            angle_deg(pts[L_HIP], pts[L_KNEE], pts[L_ANKLE]),
            angle_deg(pts[R_HIP], pts[R_KNEE], pts[R_ANKLE]),
        )
        if knee < KNEE_MIN_DEG:
            return None, f"Lutut ditekuk ({knee:.0f} deg), berdiri tegak", info

    y_mata = min(pts[i][1] for i in (NOSE, L_EYE, R_EYE) if ok(i))
    for wr in (L_WRIST, R_WRIST):
        if ok(wr) and pts[wr][1] < y_mata:
            return None, "Turunkan kedua tangan", info

    if ok(L_SHOULDER) and ok(R_SHOULDER):
        v = (pts[L_SHOULDER] + pts[R_SHOULDER]) / 2.0 - (pts[L_ANKLE] + pts[R_ANKLE]) / 2.0
        nv = float(np.linalg.norm(v))
        if nv > 1.0:
            ang = math.degrees(math.acos(np.clip(np.dot(v / nv, np.asarray(model["u"])), -1.0, 1.0)))
            if ang > LEAN_MAX_DEG:
                return None, f"Badan condong ({ang:.0f} deg), berdiri tegak lurus", info

    head_pt, src = cari_ubun_ubun(pts, vis, box, seg_mask)
    info["head_pt"] = head_pt
    info["head_src"] = src
    if head_pt[1] <= 2.0:
        return None, "Kepala terpotong di tepi atas frame", info

    raw = model_h(model, head_pt)
    if not (40.0 <= raw <= 200.0):
        return None, f"Tinggi terbaca {raw:.1f} cm di luar rentang wajar", info
    return raw, "Terukur", info


# ==================================================================
# VISION: OVERLAY
# ==================================================================
def _ipt(p):
    return int(round(float(p[0]))), int(round(float(p[1])))


def gambar_kalibrasi(img, model, locked, points):
    fh, fw = img.shape[:2]
    if model is None:
        guide_y = int(fh * 0.90)
        for gx in range(0, fw, 20):
            cv2.line(img, (gx, guide_y), (min(gx + 10, fw), guide_y), (180, 180, 180), 1)
        cv2.putText(img, "Belum dikalibrasi", (12, max(guide_y - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 180), 1)
        return
    col = (255, 180, 0) if locked else (0, 165, 255)
    top_cm = max(model["max_cm"], 130.0)
    p0, p1 = model_point(model, 0.0), model_point(model, top_cm)
    if p0 is None or p1 is None:
        return
    cv2.line(img, _ipt(p0), _ipt(p1), col, 1)
    ux, uy = model["u"]
    perp = np.array([-uy, ux])
    for h in range(0, int(top_cm) + 1, 10):
        p = model_point(model, float(h))
        if p is None:
            continue
        L = 10 if h % 50 == 0 else 5
        cv2.line(img, _ipt(p - perp * L), _ipt(p + perp * L), col, 1)
        if h % 30 == 0:
            cv2.putText(img, str(h), _ipt(p + perp * (L + 4) + np.array([0, 4])),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.38, col, 1)
    # Garis level pijakan (0 cm)
    cv2.line(img, (0, int(p0[1])), (fw, int(p0[1])), (0, 255, 128), 1)
    cv2.putText(img, "PIJAKAN 0 cm", (12, max(int(p0[1]) - 6, 20)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 128), 1)
    for p in points:
        cv2.circle(img, _ipt(p), 3, (0, 0, 255), -1)


def gambar_skeleton(img, pts, vis, aktif):
    col_l = (0, 200, 255) if aktif else (120, 120, 120)
    col_p = (0, 255, 0) if aktif else (150, 150, 150)
    for a, b in POSE_CONNECTIONS:
        if vis[a] >= KPT_CONF and vis[b] >= KPT_CONF:
            cv2.line(img, _ipt(pts[a]), _ipt(pts[b]), col_l, 2)
    for i in range(len(pts)):
        if vis[i] >= KPT_CONF:
            cv2.circle(img, _ipt(pts[i]), 3, col_p, -1)


def open_camera(idx):
    if os.name == "nt":
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap
        cap.release()
    return cv2.VideoCapture(idx)


def _rotasi(frame):
    if CAM_ROTATE == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if CAM_ROTATE == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    if CAM_ROTATE == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


def _set_status(txt):
    with state_lock:
        latest_state["status"] = txt


def vision_loop():
    global latest_jpeg
    _set_status("Memuat model YOLO Pose...")
    pose_model = YOLO(YOLO_MODEL_PATH)
    seg_model = None
    if USE_SEG_HEAD:
        _set_status("Memuat model segmentasi...")
        try:
            seg_model = YOLO(YOLO_SEG_PATH)
        except Exception as e:
            print(f"[seg] Gagal memuat {YOLO_SEG_PATH}: {e} -> ubun-ubun memakai tepi atas bbox")

    _set_status(f"Membuka kamera index {CAM_INDEX}...")
    cap = open_camera(CAM_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)

    t_prev = time.time()
    fps = 0.0

    try:
        while True:
            ok, frame = cap.read()
            now = time.time()
            if not ok:
                blank = np.zeros((FRAME_H, FRAME_W, 3), dtype=np.uint8)
                cv2.putText(blank, f"Kamera index {CAM_INDEX} gagal membaca frame", (30, FRAME_H // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 180, 255), 2)
                ok_b, jpg_b = cv2.imencode(".jpg", blank)
                with state_lock:
                    if ok_b:
                        latest_jpeg = jpg_b.tobytes()
                    latest_state["status"] = f"Kamera index {CAM_INDEX} gagal membaca frame"
                sesi.update_vision(False, None, now)
                time.sleep(0.2)
                continue

            frame = _rotasi(frame)
            # PENTING: inferensi memakai frame bersih. Overlay digambar di salinan,
            # supaya garis/teks kalibrasi tidak ikut "dilihat" YOLO.
            disp = frame.copy()
            fh, fw = frame.shape[:2]

            with scale_lock:
                locked = bool(scale_cfg["locked"])
                model = scale_cfg["model"] if locked else None
                points = list(scale_cfg["points"])
                slope = float(scale_cfg["slope"])
                intercept = float(scale_cfg["intercept"])

            gambar_kalibrasi(disp, model, locked, points)

            raw_cm = None
            hadir = False
            status = "Orang tidak terdeteksi"
            info = {"ankle_h_cm": None, "head_src": "-", "head_pt": None}

            res = pose_model.predict(frame, verbose=False, conf=0.5)
            r = res[0] if res else None
            if r is not None and r.keypoints is not None and r.boxes is not None and len(r.boxes) > 0:
                kxy = r.keypoints.xy.cpu().numpy()
                kcf = (r.keypoints.conf.cpu().numpy() if r.keypoints.conf is not None
                       else np.ones(kxy.shape[:2], dtype=np.float32))
                boxes = r.boxes.xyxy.cpu().numpy()
                idx, hadir = pilih_subjek(kxy, kcf, boxes, model)
                pts, vis, box = kxy[idx], kcf[idx], boxes[idx]
                gambar_skeleton(disp, pts, vis, aktif=hadir)

                if model is None:
                    status = "Belum dikalibrasi: klik titik-titik marker lalu Kunci Kalibrasi"
                elif not hadir:
                    status = "Subjek belum berdiri di titik ukur (pijakan timbangan)"
                else:
                    seg_mask = None
                    if seg_model is not None:
                        try:
                            sr = seg_model.predict(frame, verbose=False, conf=0.4, classes=[0], retina_masks=True)
                            seg_mask = mask_untuk_box(sr[0] if sr else None, box, fw, fh)
                        except Exception as e:
                            print(f"[seg] {type(e).__name__}: {e}")
                    raw_cm, status, info = ukur_subjek(pts, vis, box, seg_mask, model)

                    for a in (L_ANKLE, R_ANKLE):
                        if vis[a] >= KPT_CONF:
                            cv2.circle(disp, _ipt(pts[a]), 6, (255, 0, 255), 2)
                    hp = info["head_pt"]
                    if hp is not None:
                        hx, hy = _ipt(hp)
                        cv2.circle(disp, (hx, hy), 5, (0, 255, 255), -1)
                        cv2.line(disp, (max(hx - 40, 0), hy), (min(hx + 40, fw), hy), (0, 255, 255), 2)
                        if raw_cm is not None:
                            cv2.putText(disp, f"{slope * raw_cm + intercept:.1f} cm",
                                        (max(hx - 35, 10), max(hy - 10, 45)),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            sesi.update_vision(hadir and model is not None, raw_cm, now)
            snap = sesi.snapshot(slope, intercept)

            dt = max(now - t_prev, 1e-3)
            fps = 0.9 * fps + 0.1 * (1.0 / dt) if fps else (1.0 / dt)
            t_prev = now

            lock_badge = "LOCKED" if locked else "UNLOCKED"
            cv2.putText(disp, f"[{lock_badge}] {status}", (10, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)
            if snap["tinggi_final_cm"] is not None:
                sesi_txt = f"Subjek #{snap['id']}  FINAL {snap['tinggi_final_cm']} cm (SD {snap['sd_final_cm']})"
            else:
                sesi_txt = f"Subjek #{snap['id']}  {snap['state']} {snap['n_frame']}/{snap['n_target']}  {fps:.1f} FPS"
            cv2.putText(disp, sesi_txt, (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

            tinggi_live = round(slope * raw_cm + intercept, 1) if raw_cm is not None else None
            ok_jpg, jpg = cv2.imencode(".jpg", disp, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
            if ok_jpg:
                with state_lock:
                    latest_jpeg = jpg.tobytes()
                    latest_state["tinggi_live_cm"] = tinggi_live
                    latest_state["raw_live_cm"] = round(raw_cm, 2) if raw_cm is not None else None
                    latest_state["ankle_h_cm"] = info["ankle_h_cm"]
                    latest_state["head_src"] = info["head_src"]
                    latest_state["status"] = status
                    latest_state["valid"] = raw_cm is not None
                    latest_state["fps"] = round(fps, 1)
    finally:
        cap.release()


def vision_loop_safe():
    try:
        vision_loop()
    except Exception as e:
        import traceback
        traceback.print_exc()
        with state_lock:
            latest_state["status"] = f"ERROR vision: {type(e).__name__}: {e}"


# ==================================================================
# ANTARMUKA WEB
# ==================================================================
HTML_PAGE = r"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>SiTumbuh - YOLO Pose &amp; Deteksi Stunting</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 1360px; margin: 14px auto; padding: 0 14px 18px; background: #0f172a; color: #f1f5f9; }
    h2 { margin-bottom: 12px; }
    .layout { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.95fr); gap: 16px; align-items: start; }
    @media (max-width: 800px) { .layout { grid-template-columns: 1fr; } }
    .card { background: #1e293b; padding: 16px; border-radius: 12px; margin-bottom: 14px; }
    .val { font-size: 1.9rem; font-weight: 700; color: #4ade80; }
    .val.pending { color: #64748b; }
    .warn { color: #f87171; }
    .badge { display: inline-block; padding: 3px 10px; border-radius: 99px; font-size: 0.8rem; font-weight: 600; }
    .badge-ok { background: #166534; color: #dcfce7; }
    .badge-warn { background: #854d0e; color: #fef9c3; }
    .badge-danger { background: #991b1b; color: #fee2e2; }
    .badge-idle { background: #334155; color: #e2e8f0; }
    button { padding: 9px 14px; font-size: 0.9rem; border: 0; border-radius: 8px; background: #2563eb; color: #fff; cursor: pointer; margin-right: 6px; margin-top: 6px; }
    button.sec { background: #475569; }
    button.danger { background: #dc2626; }
    input, select { padding: 8px 10px; border-radius: 6px; border: 1px solid #334155; background: #0f172a; color: #f8fafc; width: 100%; box-sizing: border-box; margin-top: 4px; }
    label { font-size: 0.85rem; color: #cbd5e1; display: block; margin-top: 8px; }
    .cam-wrap { position: relative; width: 100%; max-width: 520px; aspect-ratio: 3 / 4; max-height: 680px; min-height: 280px; margin: 0 auto; cursor: crosshair; overflow: hidden; background: #000; border-radius: 10px; }
    #cam { width: 100%; height: 100%; max-height: none; min-height: 0; border-radius: 10px; background: #000; display: block; object-fit: contain; }
    #calib_svg { position: absolute; left: 0; top: 0; width: 100%; height: 100%; pointer-events: none; }
    small { color: #94a3b8; word-break: break-word; }
    .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .res-item { background: #0f172a; padding: 10px 12px; border-radius: 8px; margin-top: 8px; border-left: 4px solid #3b82f6; }
    .res-ok { border-left-color: #22c55e; }
    .res-warn { border-left-color: #eab308; }
    .res-danger { border-left-color: #ef4444; }
    .progress { height: 6px; background: #334155; border-radius: 99px; overflow: hidden; margin-top: 6px; }
    .progress > div { height: 100%; background: #22c55e; width: 0%; }
  </style>
</head>
<body>
  <h2>SiTumbuh &mdash; Antropometri YOLO Pose &amp; Analisis Stunting</h2>
  <div class="layout">
    <div>
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <strong>Kamera YOLO Pose</strong>
          <span id="lock_badge" class="badge badge-warn">MEMUAT...</span>
        </div>
        <details id="calib_panel" open style="margin-bottom:10px; background:#0f172a; padding:10px; border-radius:8px;">
          <summary style="cursor:pointer; font-size:0.9rem; color:#cbd5e1; font-weight:600;">Kalibrasi Kamera (multi-titik pada marker)</summary>
          <div style="margin-top:8px;">
            <small>1) Berdirikan marker tegak di <b>tengah pijakan timbangan</b>, titik 0 cm tepat di permukaan pijakan.
            2) Klik tanda-tanda pada marker <b>berurutan</b> sesuai daftar tinggi di bawah.
            3) Tekan <b>Kunci Kalibrasi</b>, lalu singkirkan marker. Kalibrasi hanya diulang bila kamera/timbangan bergeser.</small>
            <label>Daftar tinggi titik yang akan diklik (cm, dipisah koma)</label>
            <input type="text" id="cm_list" value="0,30,60,90,120,150" oninput="renderPts()">
            <div style="margin-top:6px;"><small>Klik berikutnya: <b id="next_cm">0</b> cm</small></div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <button id="btn_lock" onclick="saveCalibration()">Kunci Kalibrasi</button>
              <button class="sec" onclick="undoPoint()">Hapus Titik Terakhir</button>
              <button class="sec" onclick="resetPoints()">Reset Titik</button>
              <button class="danger" onclick="unlockCam()">Buka Kunci / Ulang</button>
            </div>
            <div style="margin-top:6px;"><small id="pts_info">Titik: -</small></div>
          </div>
        </details>
        <div><small id="calib_info">-</small></div>
        <div class="cam-wrap" id="cam_wrap">
          <img id="cam" src="/stream" alt="Kamera" onclick="onCamClick(event)" onload="renderPts()">
          <svg id="calib_svg"></svg>
        </div>
      </div>
    </div>

    <div>
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <strong>Subjek #<span id="sesi_id">-</span></strong>
          <span id="sesi_badge" class="badge badge-idle">-</span>
        </div>
        <div class="row2" style="margin-top:8px;">
          <div>
            <div>Tinggi Badan (final)</div>
            <div class="val pending" id="tinggi_final">-- cm</div>
            <small id="tinggi_info">Live: -- cm</small>
            <div class="progress"><div id="prog"></div></div>
          </div>
          <div>
            <div>Berat Badan (terkunci)</div>
            <div class="val pending" id="berat_final">-- kg</div>
            <small>Live: <span id="live">--</span> kg &middot; <span id="sstate">-</span></small>
          </div>
        </div>
        <div style="margin-top:6px;"><small id="sesi_info">-</small></div>
        <button onclick="ukurUlang()">Ukur Ulang Tinggi</button>
        <button class="sec" onclick="subjekBaru()">Subjek Berikutnya</button>
      </div>

      <div class="card">
        <small>Status: <span id="status">Memuat...</span></small><br>
        <small id="diag">-</small>
      </div>

      <div class="card">
        <button onclick="tare()">TARE Timbangan (harus kosong)</button>
        <div style="margin-top:6px;"><small id="serial_raw">Serial: -</small></div>
      </div>

      <div class="card">
        <strong>Koreksi terhadap Alat Baku</strong>
        <div><small>Ukur anak yang sama dengan microtoise/stadiometer, isi hasilnya, lalu simpan saat tinggi final alat sudah muncul.
        Kumpulkan &ge; 5 anak dengan tinggi berbeda. Bukan tinggi "kata orang tua".</small></div>
        <label>TB alat baku (cm)</label>
        <input type="number" id="ref_cm" step="0.1" min="30" max="200" placeholder="mis. 92.4">
        <button onclick="tambahKoreksi()">Simpan Pasangan</button>
        <button class="sec" onclick="resetKoreksi()">Hapus Koreksi</button>
        <div style="margin-top:6px;"><small id="koreksi_info">-</small></div>
      </div>

      <div class="card" id="hasil_stunting_card">
        <strong>Penilaian Hasil di SiTumbuh</strong>
        <div id="hasil_stunting" style="margin-top:10px;">
          <small>Setelah berat dan tinggi final tersedia, tekan tombol Simpan &amp; Hitung Hasil pada halaman SiTumbuh. Penilaian akan menggunakan data anak yang dipilih pada langkah sebelumnya.</small>
        </div>
      </div>
    </div>
  </div>

  <script>
    let calibPts = [];   // [x, y, cm] dalam piksel asli frame
    let isLocked = false;
    let sesiId = null;

    function laporKeSiTumbuh(type, payload = {}) {
      if (window.parent === window) return;
      try { window.parent.postMessage({ source: 'situmbuh-iot', type, ...payload }, '*'); } catch (_) {}
    }
    function laporTinggiFrame() {
      const height = Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);
      laporKeSiTumbuh('resize', { height });
    }
    window.addEventListener('load', laporTinggiFrame);
    window.addEventListener('resize', laporTinggiFrame);
    if ('ResizeObserver' in window) {
      const iotResizeObserver = new ResizeObserver(laporTinggiFrame);
      iotResizeObserver.observe(document.body);
    }

    function esc(s) {
      return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    async function postJSON(url, body) {
      const r = await fetch(url, { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {}) });
      return r.json();
    }
    function cmList() {
      return document.getElementById('cm_list').value.split(',').map(s => parseFloat(s.trim())).filter(v => !isNaN(v));
    }
    function nextCm() {
      const L = cmList();
      return calibPts.length < L.length ? L[calibPts.length] : null;
    }
    function imgGeom() {
      const img = document.getElementById('cam');
      const rect = img.getBoundingClientRect();
      const natW = img.naturalWidth || 480, natH = img.naturalHeight || 640;
      const imgAspect = natW / natH, boxAspect = rect.width / rect.height;
      let rw = rect.width, rh = rect.height, ox = 0, oy = 0;
      if (boxAspect > imgAspect) { rh = rect.height; rw = rh * imgAspect; ox = (rect.width - rw) / 2; }
      else { rw = rect.width; rh = rw / imgAspect; oy = (rect.height - rh) / 2; }
      return { rect, natW, natH, rw, rh, ox, oy };
    }

    function onCamClick(e) {
      if (isLocked) {
        alert('Kalibrasi sedang TERKUNCI. Klik "Buka Kunci / Ulang" jika kamera atau timbangan bergeser.');
        return;
      }
      const g = imgGeom();
      const relX = e.clientX - g.rect.left - g.ox;
      const relY = e.clientY - g.rect.top - g.oy;
      if (relX < 0 || relY < 0 || relX > g.rw || relY > g.rh) return;
      const cm = nextCm();
      if (cm === null) {
        alert('Semua tinggi pada daftar sudah diklik. Tekan Kunci Kalibrasi atau tambah nilai pada daftar.');
        return;
      }
      const x = Math.round(relX / g.rw * g.natW * 10) / 10;
      const y = Math.round(relY / g.rh * g.natH * 10) / 10;
      calibPts.push([x, y, cm]);
      renderPts();
    }

    function renderPts() {
      const g = imgGeom();
      let html = '';
      calibPts.forEach(p => {
        const vx = g.ox + p[0] / g.natW * g.rw, vy = g.oy + p[1] / g.natH * g.rh;
        html += `<line x1="0" y1="${vy}" x2="${g.rect.width}" y2="${vy}" stroke="#facc15" stroke-width="0.6" stroke-dasharray="4,4"/>`;
        html += `<circle cx="${vx}" cy="${vy}" r="5" fill="#ef4444" stroke="#fff" stroke-width="1.5"/>`;
        html += `<text x="${vx + 9}" y="${vy + 4}" fill="#facc15" font-size="12" font-weight="700">${p[2]} cm</text>`;
      });
      document.getElementById('calib_svg').innerHTML = html;
      document.getElementById('pts_info').innerText = calibPts.length
        ? 'Titik: ' + calibPts.map(p => `${p[2]}cm(${p[0]},${p[1]})`).join('  ')
        : 'Titik: -';
      const n = nextCm();
      document.getElementById('next_cm').innerText = n === null ? '(daftar habis)' : n;
      document.getElementById('btn_lock').style.background = calibPts.length >= 4 ? '#16a34a' : '#2563eb';
    }
    window.addEventListener('resize', renderPts);

    function undoPoint() { if (!isLocked) { calibPts.pop(); renderPts(); } }
    function resetPoints() { if (!isLocked) { calibPts = []; renderPts(); } }

    async function saveCalibration() {
      if (calibPts.length < 2) { alert('Klik minimal 2 titik (disarankan 4-6) pada marker.'); return; }
      if (calibPts.length < 4 && !confirm('Kurang dari 4 titik: galat kalibrasi tidak bisa diukur. Tetap kunci?')) return;
      const d = await postJSON('/api/calibrate', { points: calibPts });
      if (!d.ok) { alert(d.error || 'Gagal kalibrasi'); return; }
      const m = d.scale.model;
      let msg = `Kalibrasi ${m.type}, ${m.n} titik, ${m.px_per_cm.toFixed(2)} px/cm.\n`;
      msg += m.rmse_cm !== null ? `RMSE titik = ${m.rmse_cm.toFixed(2)} cm, residu maks = ${m.max_res_cm.toFixed(2)} cm.` : 'RMSE tidak dapat dihitung.';
      if (d.peringatan && d.peringatan.length) msg += '\n\nPERINGATAN:\n- ' + d.peringatan.join('\n- ');
      msg += '\n\nCek: garis skala oranye di video harus jatuh tepat pada tanda marker. Lalu singkirkan marker.';
      alert(msg);
      calibPts = []; renderPts();
      document.getElementById('calib_panel').open = false;
      refreshStatus();
    }

    async function unlockCam() {
      if (!confirm('Buka kunci kalibrasi? Koreksi terhadap alat baku juga akan dihapus.')) return;
      await postJSON('/api/unlock');
      calibPts = []; renderPts();
      document.getElementById('calib_panel').open = true;
      refreshStatus();
    }

    async function ukurUlang() { await postJSON('/api/session/remeasure'); refreshStatus(); }
    async function subjekBaru() { await postJSON('/api/session/reset'); refreshStatus(); }

    async function tambahKoreksi() {
      const ref = parseFloat(document.getElementById('ref_cm').value);
      if (isNaN(ref)) { alert('Isi TB hasil alat baku.'); return; }
      const d = await postJSON('/api/correction/add', { ref_cm: ref, sesi_id: sesiId });
      if (!d.ok) { alert(d.error); return; }
      let msg = `Tersimpan. n = ${d.scale.corr_pairs.length}, slope = ${d.scale.slope.toFixed(4)}, intercept = ${d.scale.intercept.toFixed(2)} cm`;
      if (d.peringatan && d.peringatan.length) msg += '\n\n- ' + d.peringatan.join('\n- ');
      alert(msg);
      document.getElementById('ref_cm').value = '';
      refreshStatus();
    }
    async function resetKoreksi() {
      if (!confirm('Hapus semua pasangan koreksi?')) return;
      await postJSON('/api/correction/reset'); refreshStatus();
    }

    const SESI_LABEL = { KOSONG: ['MENUNGGU SUBJEK', 'badge-idle'], MENGUKUR: ['MENGUKUR', 'badge-warn'], SELESAI: ['TINGGI FINAL', 'badge-ok'] };

    async function refreshStatus() {
      try {
        const r = await fetch('/api/status');
        const d = await r.json();
        isLocked = !!d.calib.locked;

        const lb = document.getElementById('lock_badge');
        lb.innerText = isLocked ? `TERKUNCI (${d.calib.type}, ${d.calib.n} titik)` : 'BELUM TERKUNCI';
        lb.className = 'badge ' + (isLocked ? 'badge-ok' : 'badge-warn');
        document.getElementById('calib_info').innerText = isLocked
          ? `Skala ~${d.calib.px_per_cm} px/cm (1 px ~ ${(1 / d.calib.px_per_cm).toFixed(2)} cm) | RMSE titik: ${d.calib.rmse_cm ?? 'n/a'} cm`
          : 'Belum ada kalibrasi.';
        if (!window._calibInitDone) {
          window._calibInitDone = true;
          if (isLocked) document.getElementById('calib_panel').open = false;
        }

        const s = d.sesi;
        if (sesiId !== null && s.id !== sesiId) {
          document.getElementById('hasil_stunting').innerHTML = '<small>Subjek berubah. Hasil sebelumnya dibuang. Setelah pengukuran final tersedia, gunakan Simpan &amp; Hitung Hasil pada halaman SiTumbuh.</small>';
        }
        sesiId = s.id;
        document.getElementById('sesi_id').innerText = s.id;
        const lab = SESI_LABEL[s.state] || [s.state, 'badge-idle'];
        const sb = document.getElementById('sesi_badge');
        sb.innerText = lab[0]; sb.className = 'badge ' + lab[1];

        const tf = document.getElementById('tinggi_final');
        tf.innerText = s.tinggi_final_cm !== null ? s.tinggi_final_cm + ' cm' : '-- cm';
        tf.className = 'val' + (s.tinggi_final_cm !== null ? '' : ' pending');
        document.getElementById('tinggi_info').innerText =
          `Live: ${d.tinggi_live_cm !== null ? d.tinggi_live_cm : '--'} cm` + (s.sd_final_cm !== null ? ` | SD final ${s.sd_final_cm} cm` : (s.sd_buf_cm !== null ? ` | SD jendela ${s.sd_buf_cm} cm` : ''));
        document.getElementById('prog').style.width = (s.tinggi_final_cm !== null ? 100 : Math.round(100 * s.n_frame / s.n_target)) + '%';

        const bf = document.getElementById('berat_final');
        bf.innerText = s.berat_final_kg !== null ? s.berat_final_kg + ' kg' : '-- kg';
        bf.className = 'val' + (s.berat_final_kg !== null ? '' : ' pending');
        document.getElementById('live').innerText = d.berat_live_kg !== null ? d.berat_live_kg : '--';
        const ss = document.getElementById('sstate');
        ss.innerText = d.scale_ok ? d.scale_state : 'TIDAK ADA DATA';
        ss.className = d.scale_ok ? '' : 'warn';
        document.getElementById('sesi_info').innerText = `Sesi dibuat karena: ${s.alasan}`;

        document.getElementById('status').innerText = `${d.status} (${d.fps} FPS)`;
        document.getElementById('diag').innerText =
          `Ubun-ubun: ${d.head_src} | Pergelangan kaki: ${d.ankle_h_cm !== null ? d.ankle_h_cm + ' cm' : '-'} | Mentah: ${d.raw_live_cm !== null ? d.raw_live_cm + ' cm' : '-'}`;
        document.getElementById('serial_raw').innerText = 'Serial: ' + (d.raw_serial || '-');

        const k = d.koreksi;
        document.getElementById('koreksi_info').innerText = k.n
          ? `n = ${k.n} | TB = ${k.slope.toFixed(4)} x mentah ${k.intercept >= 0 ? '+' : '-'} ${Math.abs(k.intercept).toFixed(2)} | RMSE ${k.rmse_cm ?? 'n/a'} cm`
          : 'Belum ada koreksi (slope 1, intercept 0).';

        // Kirim status final ke form Laravel yang membungkus halaman ini.
        // Parent memeriksa origin pesan sebelum memakai nilai ini.
        laporKeSiTumbuh('status', {
          sesi: s,
          tinggi_live_cm: d.tinggi_live_cm,
          berat_live_kg: d.berat_live_kg,
          scale_ok: d.scale_ok,
          scale_state: d.scale_state,
          status: d.status,
          fps: d.fps,
          calib: d.calib,
          koreksi: d.koreksi
        });
        laporTinggiFrame();
      } catch (e) {}
    }

    async function tare() {
      if (!confirm('Pastikan timbangan KOSONG. Lanjut TARE?')) return;
      await postJSON('/api/tare');
    }

    async function hitungStunting() {
      const usia_bulan = parseInt(document.getElementById('usia').value, 10);
      const jenis_kelamin = document.getElementById('jk').value;
      const d = await postJSON('/api/evaluate', { usia_bulan, jenis_kelamin, sesi_id: sesiId });
      if (!d.ok) {
        document.getElementById('hasil_stunting').innerHTML = `<div class="res-item res-danger">${esc(d.error)}</div>`;
        return;
      }
      const badgeCls = d.stunting ? 'badge-danger' : 'badge-ok';
      document.getElementById('hasil_stunting').innerHTML = `
        <div style="margin-bottom:8px;">
          Subjek #${d.sesi_id} &mdash; Kesimpulan: <span class="badge ${badgeCls}">${esc(d.kesimpulan)}</span>
          <br><small>TB: ${d.tinggi_standar_cm} cm (${esc(d.koreksi_ket)}) | BB: ${d.berat_kg} kg</small>
        </div>
        <div class="res-item res-${d.tb_u.level}"><strong>TB/U (Z = ${d.tb_u.z})</strong>: ${esc(d.tb_u.kategori)}</div>
        <div class="res-item res-${d.bb_u.level}"><strong>BB/U (Z = ${d.bb_u.z})</strong>: ${esc(d.bb_u.kategori)}</div>
        <div class="res-item res-${d.bb_tb.level}"><strong>BB/TB (Z = ${d.bb_tb.z})</strong>: ${esc(d.bb_tb.kategori)}</div>
      `;
    }

    renderPts();
    setInterval(refreshStatus, 500);
    refreshStatus();
  </script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    # Izinkan halaman Laravel lokal membaca API alat. Browser menganggap
    # port 8000 dan 8080 sebagai origin berbeda, jadi API perlu CORS.
    ALLOWED_ORIGINS = {"http://127.0.0.1:8000", "http://localhost:8000"}

    def end_headers(self):
        origin = self.headers.get("Origin", "")
        if origin in self.ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        # Preflight browser untuk POST dengan Content-Type: application/json.
        origin = self.headers.get("Origin", "")
        if origin not in self.ALLOWED_ORIGINS:
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _status(self):
        with state_lock:
            d = dict(latest_state)
            d["scale_ok"] = (time.time() - serial_ts) <= SERIAL_STALE_S
        if not d["scale_ok"]:
            d["berat_live_kg"] = None
        with scale_lock:
            m = scale_cfg["model"]
            d["calib"] = {
                "locked": bool(scale_cfg["locked"]),
                "type": m["type"] if m else None,
                "n": m["n"] if m else 0,
                "rmse_cm": round(m["rmse_cm"], 3) if m and m["rmse_cm"] is not None else None,
                "px_per_cm": round(m["px_per_cm"], 3) if m else None,
            }
            slope, intercept = float(scale_cfg["slope"]), float(scale_cfg["intercept"])
            d["koreksi"] = {
                "n": len(scale_cfg["corr_pairs"]),
                "slope": slope,
                "intercept": intercept,
                "rmse_cm": round(scale_cfg["corr_rmse_cm"], 3) if scale_cfg["corr_rmse_cm"] is not None else None,
            }
        d["sesi"] = sesi.snapshot(slope, intercept)
        return d

    def do_GET(self):
        if self.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/status":
            self._send_json(self._status())
        elif self.path == "/api/tare":
            self._send_json({"ok": send_tare()})
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            try:
                while True:
                    with state_lock:
                        jpg = latest_jpeg
                    if jpg:
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
                    time.sleep(0.08)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        try:
            data = self._read_json()
        except Exception:
            self._send_json({"ok": False, "error": "JSON tidak valid"}, code=400)
            return

        try:
            if self.path == "/api/calibrate":
                pts = data.get("points")
                if not pts and data.get("floor_pt") and data.get("top_pt"):
                    # kompatibel dengan permintaan format lama
                    fx, fy = _parse_pt(data["floor_pt"])
                    tx, ty = _parse_pt(data["top_pt"])
                    pts = [[fx, fy, 0.0], [tx, ty, float(data.get("ref_cm") or 0)]]
                cfg = calibrate_and_lock(pts or [])
                self._send_json({"ok": True, "scale": cfg, "peringatan": peringatan_kalibrasi(cfg["model"])})
            elif self.path == "/api/unlock":
                self._send_json({"ok": True, "scale": unlock_calibration()})
            elif self.path == "/api/tare":
                self._send_json({"ok": send_tare()})
            elif self.path == "/api/session/reset":
                sesi.reset("Tombol Subjek Berikutnya")
                self._send_json({"ok": True})
            elif self.path == "/api/session/remeasure":
                sesi.ukur_ulang_tinggi()
                self._send_json({"ok": True})
            elif self.path in ("/api/correction/add", "/api/calibrate_adjust"):
                cfg, w = add_correction(data.get("ref_cm", data.get("actual_cm")), data.get("sesi_id"))
                self._send_json({"ok": True, "scale": cfg, "peringatan": w})
            elif self.path in ("/api/correction/reset", "/api/reset_adjustment"):
                self._send_json({"ok": True, "scale": reset_correction()})
            elif self.path == "/api/evaluate":
                with scale_lock:
                    slope, intercept = float(scale_cfg["slope"]), float(scale_cfg["intercept"])
                snap = sesi.snapshot(slope, intercept)
                sid = data.get("sesi_id")
                if sid is not None and int(sid) != snap["id"]:
                    self._send_json({"ok": False, "error": "Subjek sudah berganti. Tunggu hasil subjek baru."})
                    return
                if snap["tinggi_final_cm"] is None:
                    self._send_json({"ok": False, "error": "Tinggi final belum stabil. Minta anak berdiri tegak dan diam."})
                    return
                if snap["berat_final_kg"] is None:
                    self._send_json({"ok": False, "error": "Berat belum terkunci (tunggu status LOCKED dari timbangan)."})
                    return
                res = evaluate_antropometri(
                    snap["tinggi_final_cm"], snap["berat_final_kg"], data.get("usia_bulan"), data.get("jenis_kelamin")
                )
                res["sesi_id"] = snap["id"]
                self._send_json(res)
            else:
                self._send_json({"ok": False, "error": "Endpoint tidak ditemukan"}, code=404)
        except (ValueError, TypeError) as e:
            self._send_json({"ok": False, "error": str(e)}, code=400)

    def log_message(self, *args):
        pass


def main():
    loaded = load_scale()
    with scale_lock:
        scale_cfg.update(loaded)

    threading.Thread(target=serial_loop, daemon=True).start()
    threading.Thread(target=vision_loop_safe, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", WEB_PORT), Handler)
    print(f"Web aktif di http://127.0.0.1:{WEB_PORT}")
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
