@extends('layouts.app')
@section('judul', 'Pengukuran')

@push('head')
<style>
    .iot-page { --iot-primary:#0b8587; --iot-ink:#183b42; --iot-muted:#64777a; --iot-border:#dce7e5; --iot-soft:#f4f9f8; --iot-ok:#168052; --iot-warn:#a36a08; --iot-danger:#b4232c; }
    .iot-page * { box-sizing:border-box; }
    .iot-child-strip { display:flex; flex-wrap:wrap; align-items:center; gap:8px 22px; padding:13px 16px; margin:14px 0 18px; border:1px solid var(--iot-border); border-radius:12px; background:var(--iot-soft); color:var(--iot-muted); font-size:13px; }
    .iot-child-strip strong { color:var(--iot-ink); }
    .iot-intro { margin:5px 0 17px; color:var(--iot-muted); line-height:1.6; }
    .iot-connection-line { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; margin-bottom:16px; }
    .iot-connection-line h2 { margin:0; font-size:20px; color:var(--iot-ink); }
    .iot-pill { display:inline-flex; align-items:center; gap:8px; padding:6px 11px; border:1px solid #d6e5e1; border-radius:999px; background:#f3f7f6; color:#566b6b; font-size:12px; font-weight:700; }
    .iot-pill::before { content:''; width:7px; height:7px; border-radius:50%; background:#94a3a3; }
    .iot-pill[data-state="ok"] { background:#e8f6ef; border-color:#c5e8d5; color:#16653f; }
    .iot-pill[data-state="ok"]::before { background:#19945b; }
    .iot-pill[data-state="warn"] { background:#fff6df; border-color:#f2e2b7; color:#805b0d; }
    .iot-pill[data-state="warn"]::before { background:#d49a18; }
    .iot-pill[data-state="error"] { background:#fff0f0; border-color:#f1cccc; color:#982b32; }
    .iot-pill[data-state="error"]::before { background:#c7353d; }
    .iot-workspace { display:grid; grid-template-columns:minmax(0,1.12fr) minmax(330px,.88fr); gap:18px; align-items:start; }
    .iot-card { min-width:0; padding:18px; border:1px solid var(--iot-border); border-radius:16px; background:#fff; box-shadow:0 3px 12px rgba(23,58,63,.035); }
    .iot-card + .iot-card { margin-top:14px; }
    .iot-card-title { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; margin-bottom:13px; }
    .iot-card-title h3 { margin:0; color:var(--iot-ink); font-size:16px; }
    .iot-card-title p { margin:5px 0 0; color:var(--iot-muted); font-size:12px; line-height:1.55; }
    .iot-camera-stage { position:relative; width:min(100%,470px); aspect-ratio:3 / 4; margin:0 auto; overflow:hidden; background:#101a19; border:1px solid #d0deda; border-radius:15px; cursor:crosshair; }
    .iot-camera-stage img { position:absolute; inset:0; display:none; width:100%; height:100%; object-fit:contain; background:#101a19; }
    #iot-calibration-overlay { position:absolute; inset:0; width:100%; height:100%; overflow:visible; pointer-events:none; }
    .iot-camera-placeholder { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; padding:24px; text-align:center; color:#d5e2df; background:linear-gradient(160deg,#172825,#101a19); }
    .iot-camera-placeholder .iot-camera-icon { display:grid; place-items:center; width:54px; height:54px; border:1px solid #42635d; border-radius:16px; color:#8ac6b5; font-size:25px; }
    .iot-camera-placeholder strong { font-size:15px; }
    .iot-camera-placeholder span { max-width:300px; color:#b9cbc6; font-size:12px; line-height:1.55; }
    .iot-camera-hint { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; margin:11px 0 0; color:var(--iot-muted); font-size:12px; line-height:1.5; }
    .iot-calibration { margin-top:17px; padding:14px; border:1px solid var(--iot-border); border-radius:12px; background:#fbfdfc; }
    .iot-calibration summary { cursor:pointer; color:var(--iot-ink); font-size:14px; font-weight:700; }
    .iot-calibration p { margin:10px 0; color:var(--iot-muted); font-size:12px; line-height:1.65; }
    .iot-label { display:block; margin:12px 0 5px; color:#3c595d; font-size:12px; font-weight:700; }
    .iot-input { display:block; width:100%; min-height:40px; padding:9px 11px; border:1px solid #cfdedb; border-radius:9px; background:#fff; color:var(--iot-ink); font:inherit; font-size:13px; }
    .iot-input:focus { outline:2px solid rgba(11,133,135,.14); border-color:var(--iot-primary); }
    .iot-btn-row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    .iot-btn { display:inline-flex; align-items:center; justify-content:center; gap:7px; min-height:38px; padding:9px 13px; border:1px solid #d6e1df; border-radius:9px; background:#fff; color:#33565b; font:inherit; font-size:12px; font-weight:700; line-height:1.2; cursor:pointer; transition:background .15s,border-color .15s,transform .15s; }
    .iot-btn:hover { background:#f3f8f7; border-color:#a9c6c0; }
    .iot-btn:disabled { opacity:.48; cursor:not-allowed; }
    .iot-btn-primary { background:var(--iot-primary); border-color:var(--iot-primary); color:#fff; }
    .iot-btn-primary:hover { background:#087477; border-color:#087477; }
    .iot-btn-soft { background:#f2f7f6; }
    .iot-btn-danger { color:#a4272d; border-color:#f0cece; background:#fff5f5; }
    .iot-btn-danger:hover { background:#ffebeb; }
    .iot-small-note { color:var(--iot-muted); font-size:11px; line-height:1.55; overflow-wrap:anywhere; }
    .iot-reading-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
    .iot-reading { min-width:0; padding:15px; border:1px solid var(--iot-border); border-radius:13px; background:linear-gradient(180deg,#fff,#f7fbfa); }
    .iot-reading-label { color:#557074; font-size:12px; font-weight:700; }
    .iot-reading-value { margin:7px 0 4px; color:var(--iot-ink); font-size:clamp(25px,2.5vw,34px); font-weight:800; letter-spacing:-.035em; white-space:nowrap; }
    .iot-reading-value.pending { color:#91a2a2; }
    .iot-reading-live { color:var(--iot-muted); font-size:11px; line-height:1.5; }
    .iot-progress { height:6px; margin-top:12px; overflow:hidden; border-radius:99px; background:#e8efed; }
    .iot-progress span { display:block; height:100%; width:0; background:linear-gradient(90deg,#22a783,#74c5a6); border-radius:99px; transition:width .2s; }
    .iot-state-box { display:flex; gap:9px; align-items:flex-start; margin-top:13px; padding:12px 13px; border:1px solid #e3ecea; border-radius:11px; background:#f7faf9; color:#456366; font-size:12px; line-height:1.6; }
    .iot-state-dot { flex:0 0 8px; width:8px; height:8px; margin-top:5px; border-radius:50%; background:#d49a18; }
    .iot-state-box[data-state="ok"] { background:#eef9f3; border-color:#cfeada; color:#205c40; }
    .iot-state-box[data-state="ok"] .iot-state-dot { background:#1f9c62; }
    .iot-state-box[data-state="error"] { background:#fff1f1; border-color:#f1d1d1; color:#902c33; }
    .iot-state-box[data-state="error"] .iot-state-dot { background:#c7353d; }
    .iot-session-meta { margin-top:10px; color:var(--iot-muted); font-size:11px; line-height:1.6; overflow-wrap:anywhere; }
    .iot-serial { margin-top:10px; padding:10px 11px; border-radius:9px; background:#f6f9f8; color:#5a7274; font:11px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace; overflow-wrap:anywhere; }
    .iot-correction .iot-small-note { margin:7px 0 0; }
    .iot-final-note { display:flex; gap:10px; align-items:flex-start; margin-top:18px; padding:13px 15px; border:1px solid #d4e8df; border-radius:12px; background:#f0faf5; color:#365d4d; font-size:12px; line-height:1.65; }
    .iot-final-note strong { color:#1a6142; }
    .iot-save-status { margin-top:12px; padding:10px 12px; border-radius:9px; background:#fff6df; color:#805b0d; font-size:12px; line-height:1.55; }
    .iot-save-status[data-state="ok"] { background:#e9f7ef; color:#176743; }
    .iot-save-status[data-state="error"] { background:#fff0f0; color:#9a2831; }
    .iot-footer-actions { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-top:20px; }
    .iot-footer-actions .tombol { min-height:42px; }
    .iot-errors { margin-top:10px; color:#b4232c; font-size:12px; }
    @media(max-width:1040px) { .iot-workspace { grid-template-columns:minmax(0,1fr); } .iot-camera-stage { width:min(100%,430px); } }
    @media(max-width:560px) { .iot-child-strip { gap:7px 13px; } .iot-card { padding:13px; } .iot-reading-grid { gap:8px; } .iot-reading { padding:12px; } .iot-reading-value { font-size:26px; } .iot-btn-row .iot-btn { flex:1 1 auto; } .iot-footer-actions { flex-direction:column-reverse; align-items:stretch; } .iot-footer-actions .tombol { width:100%; } }
</style>
@endpush

@section('konten')
    <x-remah :items="['Kunjungan Baru', 'Pengukuran']" />
    <div class="judul-halaman"><h1>Pengukuran</h1></div>
    @include('kunjungan._langkah', ['aktif' => 2, 'nama' => ['Data Batita', 'Pengukuran', 'Hasil Pemantauan']])
    <x-notifikasi />

    @php
        $tanggalKunjunganIoT = \Carbon\Carbon::parse($draf['tanggal_kunjungan']);
        $usiaAnakPadaKunjungan = $anak->usiaBulan($tanggalKunjunganIoT);
        $alatIoTUrl = rtrim(config('services.alat.kamera_url', 'http://127.0.0.1:8080'), '/');
        $beratAwal = old('berat_badan', isset($draf['berat_badan']) ? number_format((float) str_replace(',', '.', (string) $draf['berat_badan']), 2, '.', '') : '');
        $tinggiAwalNilai = $draf['tinggi_ukur'] ?? ($draf['tinggi_badan'] ?? null);
        $tinggiAwal = old('tinggi_badan', $tinggiAwalNilai !== null ? number_format((float) str_replace(',', '.', (string) $tinggiAwalNilai), 1, '.', '') : '');
        $caraUkurAwal = old('cara_ukur', $draf['cara_ukur'] ?? '');
    @endphp

    <form method="POST" action="{{ route('kunjungan.pengukuran') }}" class="kartu iot-page" id="iot-measure-form">
        @csrf
        <div class="iot-connection-line">
            <div>
                <h2>Pengukuran Antropometri</h2>
                <p class="iot-intro">Kamera, kalibrasi, dan timbangan dikendalikan langsung dari halaman SiTumbuh.</p>
            </div>
            <span class="iot-pill" id="iot-connection-pill" data-state="warn">Menghubungkan IoT…</span>
        </div>

        <div class="iot-child-strip">
            <strong>{{ $anak->nama }}</strong>
            <span>Usia saat kunjungan: <strong>{{ $usiaAnakPadaKunjungan }} bulan</strong></span>
            <span>Jenis kelamin: <strong>{{ $anak->jenis_kelamin_label ?? $anak->jenis_kelamin }}</strong></span>
            <span>Tanggal kunjungan: <strong>{{ $tanggalKunjunganIoT->format('d-m-Y') }}</strong></span>
        </div>

        <div class="iot-workspace">
            <section class="iot-card" aria-labelledby="iot-camera-heading">
                <div class="iot-card-title">
                    <div>
                        <h3 id="iot-camera-heading">Kamera &amp; Kalibrasi</h3>
                        <p>Kalibrasi pada marker dilakukan langsung dengan mengeklik titik pada video.</p>
                    </div>
                    <span class="iot-pill" id="iot-calibration-pill" data-state="warn">Memeriksa kalibrasi</span>
                </div>

                <div class="iot-camera-stage" id="iot-camera-stage">
                    <img id="iot-camera-stream" alt="Video kamera YOLO SiTumbuh" draggable="false">
                    <svg id="iot-calibration-overlay" aria-hidden="true"></svg>
                    <div class="iot-camera-placeholder" id="iot-camera-placeholder">
                        <div class="iot-camera-icon">⌁</div>
                        <strong id="iot-camera-placeholder-title">Menghubungkan kamera…</strong>
                        <span id="iot-camera-placeholder-text">SiTumbuh sedang memeriksa layanan kamera dan timbangan lokal.</span>
                    </div>
                </div>
                <div class="iot-camera-hint">
                    <span id="iot-camera-caption">Kamera belum terhubung.</span>
                    <span id="iot-next-point-caption">Titik kalibrasi berikutnya: 0 cm</span>
                </div>

                <details class="iot-calibration" id="iot-calibration-panel" open>
                    <summary>Kalibrasi kamera multi-titik</summary>
                    <p>Letakkan marker tegak di tengah pijakan timbangan dengan titik 0 cm tepat pada permukaan pijakan. Saat kalibrasi terbuka, klik tanda marker dari titik terendah ke tertinggi, sesuai daftar tinggi.</p>
                    <label class="iot-label" for="iot-cm-list">Daftar tinggi titik marker (cm, dipisah koma)</label>
                    <input class="iot-input" type="text" id="iot-cm-list" value="0,30,60,90,120,150" autocomplete="off">
                    <div class="iot-small-note" id="iot-point-info" aria-live="polite">Belum ada titik kalibrasi baru.</div>
                    <div class="iot-btn-row">
                        <button class="iot-btn iot-btn-primary" type="button" id="iot-lock-calibration">Kunci Kalibrasi</button>
                        <button class="iot-btn iot-btn-soft" type="button" id="iot-undo-point">Hapus Titik Terakhir</button>
                        <button class="iot-btn iot-btn-soft" type="button" id="iot-reset-points">Reset Titik</button>
                        <button class="iot-btn iot-btn-danger" type="button" id="iot-unlock-calibration">Buka Kunci / Ulang</button>
                    </div>
                    <div class="iot-save-status" id="iot-calibration-message" data-state="warn" role="status">Memeriksa kondisi kalibrasi.</div>
                </details>
            </section>

            <div class="iot-side-panels">
                <section class="iot-card" aria-labelledby="iot-readings-heading">
                    <div class="iot-card-title">
                        <div>
                            <h3 id="iot-readings-heading">Hasil Pengukuran</h3>
                            <p id="iot-session-caption">Menunggu sesi pengukuran.</p>
                        </div>
                        <span class="iot-pill" id="iot-session-pill" data-state="warn">Menunggu subjek</span>
                    </div>
                    <div class="iot-reading-grid">
                        <div class="iot-reading">
                            <div class="iot-reading-label">Tinggi badan · final</div>
                            <div class="iot-reading-value pending" id="iot-height-final">-- cm</div>
                            <div class="iot-reading-live" id="iot-height-live">Live: -- cm</div>
                            <div class="iot-progress"><span id="iot-height-progress"></span></div>
                            <div class="iot-reading-live" id="iot-height-progress-label">0/15 frame stabil</div>
                        </div>
                        <div class="iot-reading">
                            <div class="iot-reading-label">Berat badan · final</div>
                            <div class="iot-reading-value pending" id="iot-weight-final">-- kg</div>
                            <div class="iot-reading-live" id="iot-weight-live">Live: -- kg</div>
                            <div class="iot-progress"><span id="iot-weight-progress"></span></div>
                            <div class="iot-reading-live" id="iot-weight-state">Menunggu timbangan terkunci</div>
                        </div>
                    </div>
                    <div class="iot-state-box" id="iot-measurement-state" data-state="warn" role="status">
                        <span class="iot-state-dot"></span>
                        <span id="iot-measurement-message">Menghubungkan ke layanan IoT.</span>
                    </div>
                    <div class="iot-session-meta" id="iot-diagnostics">Diagnostik kamera akan muncul di sini.</div>
                </section>

                <section class="iot-card" aria-labelledby="iot-control-heading">
                    <div class="iot-card-title">
                        <div>
                            <h3 id="iot-control-heading">Kontrol Timbangan &amp; Sesi</h3>
                            <p>Pastikan pijakan timbangan kosong sebelum TARE.</p>
                        </div>
                    </div>
                    <div class="iot-btn-row">
                        <button class="iot-btn iot-btn-primary" type="button" id="iot-tare">TARE Timbangan</button>
                        <button class="iot-btn iot-btn-soft" type="button" id="iot-remeasure">Ukur Ulang Tinggi</button>
                        <button class="iot-btn iot-btn-soft" type="button" id="iot-new-subject">Reset Sesi Pengukuran</button>
                    </div>
                    <div class="iot-serial" id="iot-serial-raw">Serial timbangan: menunggu data.</div>
                </section>

                <section class="iot-card iot-correction" aria-labelledby="iot-correction-heading">
                    <div class="iot-card-title">
                        <div>
                            <h3 id="iot-correction-heading">Koreksi terhadap Alat Baku</h3>
                            <p>Gunakan hasil alat ukur pembanding untuk subjek yang sama. Kumpulkan beberapa subjek dengan rentang tinggi berbeda.</p>
                        </div>
                    </div>
                    <label class="iot-label" for="iot-reference-height">Tinggi hasil alat baku (cm)</label>
                    <input class="iot-input" type="number" id="iot-reference-height" min="30" max="200" step="0.1" placeholder="Contoh: 92.4">
                    <div class="iot-btn-row">
                        <button class="iot-btn iot-btn-primary" type="button" id="iot-add-correction">Simpan Pasangan Koreksi</button>
                        <button class="iot-btn iot-btn-danger" type="button" id="iot-reset-correction">Hapus Koreksi</button>
                    </div>
                    <div class="iot-small-note" id="iot-correction-info">Belum ada koreksi alat baku.</div>
                </section>
            </div>
        </div>

        {{-- Field tersembunyi ini mengirim data final ke controller Laravel; tidak ada input manual BB/TB di layar. --}}
        <input type="hidden" name="berat_badan" id="iot-weight-submit" value="{{ $beratAwal }}">
        <input type="hidden" name="tinggi_badan" id="iot-height-submit" value="{{ $tinggiAwal }}">
        <input type="hidden" name="cara_ukur" id="iot-method-submit" value="{{ $caraUkurAwal }}">

        <div class="iot-final-note">
            <span aria-hidden="true">✓</span>
            <div><strong>Penilaian status gizi dilakukan oleh SiTumbuh.</strong><br>Setelah hasil tinggi dan berat final diterima, klik “Simpan &amp; Hitung Hasil”. Sistem menggunakan usia, jenis kelamin, dan data anak yang sudah dipilih pada langkah sebelumnya untuk menampilkan hasil pemantauan dan tindak lanjut.</div>
        </div>
        <div class="iot-save-status" id="iot-save-status" data-state="warn" aria-live="polite">Menunggu hasil tinggi final dan berat terkunci dari perangkat.</div>
        @error('berat_badan') <div class="iot-errors">{{ $message }}</div> @enderror
        @error('tinggi_badan') <div class="iot-errors">{{ $message }}</div> @enderror

        <div class="iot-footer-actions">
            <a href="{{ route('kunjungan.baru', ['lanjut' => 1]) }}" class="tombol tombol-garis">Kembali</a>
            <button type="submit" class="tombol tombol-utama" id="iot-submit-measurement">Simpan &amp; Hitung Hasil</button>
        </div>
    </form>
@endsection

@push('scripts')
<script>
(() => {
    'use strict';
    const ALAT_URL = {{ \Illuminate\Support\Js::from($alatIoTUrl) }};
    const camera = document.getElementById('iot-camera-stream');
    const cameraStage = document.getElementById('iot-camera-stage');
    const overlay = document.getElementById('iot-calibration-overlay');
    const cameraPlaceholder = document.getElementById('iot-camera-placeholder');
    const connectionPill = document.getElementById('iot-connection-pill');
    const calibrationPill = document.getElementById('iot-calibration-pill');
    const calibrationMessage = document.getElementById('iot-calibration-message');
    const measurementMessage = document.getElementById('iot-measurement-message');
    const measurementState = document.getElementById('iot-measurement-state');
    const saveMessage = document.getElementById('iot-save-status');
    const weightInput = document.getElementById('iot-weight-submit');
    const heightInput = document.getElementById('iot-height-submit');
    const methodInput = document.getElementById('iot-method-submit');
    const cmInput = document.getElementById('iot-cm-list');
    const referenceInput = document.getElementById('iot-reference-height');

    let latestStatus = null;
    let lastSessionId = null;
    let busyPolling = false;
    let streamStarted = false;
    let calibrationLocked = false;
    let calibrationPoints = [];
    let existingDraftMeasurement = Boolean(weightInput.value && heightInput.value && methodInput.value === 'berdiri');

    const fmt = (value, digits = 1) => value === null || value === undefined || !Number.isFinite(Number(value)) ? '--' : Number(value).toFixed(digits).replace('.', ',');
    const setPill = (el, text, state) => { el.textContent = text; el.dataset.state = state; };
    const setBanner = (el, text, state = 'warn') => { el.textContent = text; el.dataset.state = state; };
    function setMeasurementMessage(text, state = 'warn') {
        measurementMessage.textContent = text;
        measurementState.dataset.state = state;
    }

    async function apiPost(path, payload = {}) {
        const response = await fetch(ALAT_URL + path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
            cache: 'no-store'
        });
        let data;
        try { data = await response.json(); }
        catch (_) { throw new Error('Respons layanan IoT bukan JSON yang valid.'); }
        if (!response.ok || data.ok === false) throw new Error(data.error || `Layanan IoT memberi respons HTTP ${response.status}.`);
        return data;
    }

    function cmValues() {
        return cmInput.value.split(',').map(v => Number.parseFloat(v.trim())).filter(v => Number.isFinite(v));
    }
    function nextCm() {
        const values = cmValues();
        return calibrationPoints.length < values.length ? values[calibrationPoints.length] : null;
    }
    function imageGeometry() {
        const rect = camera.getBoundingClientRect();
        const naturalWidth = camera.naturalWidth;
        const naturalHeight = camera.naturalHeight;
        if (!naturalWidth || !naturalHeight || rect.width <= 0 || rect.height <= 0) return null;
        const imageAspect = naturalWidth / naturalHeight;
        const boxAspect = rect.width / rect.height;
        let renderWidth = rect.width, renderHeight = rect.height, offsetX = 0, offsetY = 0;
        if (boxAspect > imageAspect) {
            renderHeight = rect.height;
            renderWidth = renderHeight * imageAspect;
            offsetX = (rect.width - renderWidth) / 2;
        } else {
            renderWidth = rect.width;
            renderHeight = renderWidth / imageAspect;
            offsetY = (rect.height - renderHeight) / 2;
        }
        return { rect, naturalWidth, naturalHeight, renderWidth, renderHeight, offsetX, offsetY };
    }

    function drawCalibrationPoints() {
        const stageRect = cameraStage.getBoundingClientRect();
        const g = imageGeometry();
        overlay.setAttribute('viewBox', `0 0 ${Math.max(1, stageRect.width)} ${Math.max(1, stageRect.height)}`);
        if (!g || calibrationPoints.length === 0) {
            overlay.innerHTML = '';
            document.getElementById('iot-point-info').textContent = 'Belum ada titik kalibrasi baru.';
            document.getElementById('iot-next-point-caption').textContent = `Titik kalibrasi berikutnya: ${nextCm() ?? 'selesai'} cm`;
            return;
        }
        let markup = '';
        calibrationPoints.forEach((point, index) => {
            const x = g.offsetX + (point[0] / g.naturalWidth) * g.renderWidth;
            const y = g.offsetY + (point[1] / g.naturalHeight) * g.renderHeight;
            markup += `<line x1="${Math.max(0, x - 24)}" y1="${y}" x2="${Math.min(stageRect.width, x + 24)}" y2="${y}" stroke="#facc15" stroke-width="1.4" stroke-dasharray="4 3"/>`;
            markup += `<circle cx="${x}" cy="${y}" r="5" fill="#e5484d" stroke="#fff" stroke-width="1.5"/>`;
            markup += `<text x="${Math.min(stageRect.width - 45, x + 8)}" y="${Math.max(15, y - 8)}" fill="#facc15" stroke="#17231f" stroke-width=".4" paint-order="stroke" font-size="12" font-weight="700">${point[2]} cm</text>`;
        });
        overlay.innerHTML = markup;
        document.getElementById('iot-point-info').textContent = 'Titik baru: ' + calibrationPoints.map(p => `${p[2]} cm`).join(' · ');
        document.getElementById('iot-next-point-caption').textContent = `Titik kalibrasi berikutnya: ${nextCm() ?? 'selesai'} cm`;
    }

    cameraStage.addEventListener('click', event => {
        if (calibrationLocked) {
            return;
        }
        if (!latestStatus || !streamStarted || !camera.naturalWidth) {
            setBanner(calibrationMessage, 'Kamera belum siap. Tunggu hingga video muncul.', 'error');
            return;
        }
        const heights = cmValues();
        if (heights.length < 2 || heights.some(v => !Number.isFinite(v))) {
            setBanner(calibrationMessage, 'Masukkan minimal dua nilai tinggi pada daftar kalibrasi.', 'error');
            return;
        }
        const g = imageGeometry();
        if (!g) return;
        const relX = event.clientX - g.rect.left - g.offsetX;
        const relY = event.clientY - g.rect.top - g.offsetY;
        if (relX < 0 || relY < 0 || relX > g.renderWidth || relY > g.renderHeight) return;
        const cm = nextCm();
        if (cm === null) {
            setBanner(calibrationMessage, 'Semua titik sudah dipilih. Klik Kunci Kalibrasi atau ubah daftar tinggi.', 'warn');
            return;
        }
        const x = Math.round((relX / g.renderWidth) * g.naturalWidth * 10) / 10;
        const y = Math.round((relY / g.renderHeight) * g.naturalHeight * 10) / 10;
        calibrationPoints.push([x, y, cm]);
        drawCalibrationPoints();
        setBanner(calibrationMessage, `Titik ${cm} cm ditambahkan. Klik tanda marker berikutnya dari bawah ke atas.`, 'warn');
    });

    cmInput.addEventListener('change', () => {
        calibrationPoints = [];
        drawCalibrationPoints();
        setBanner(calibrationMessage, 'Daftar tinggi berubah; titik yang belum disimpan dibersihkan.', 'warn');
    });
    window.addEventListener('resize', drawCalibrationPoints);

    async function saveCalibration() {
        const heights = cmValues();
        if (calibrationLocked) {
            setBanner(calibrationMessage, 'Kalibrasi sedang terkunci. Klik Buka Kunci / Ulang bila posisi alat berubah.', 'warn');
            return;
        }
        if (calibrationPoints.length < 2) {
            setBanner(calibrationMessage, 'Klik minimal dua titik pada marker. Empat hingga enam titik lebih disarankan.', 'error');
            return;
        }
        if (calibrationPoints.length < 4 && !window.confirm('Kalibrasi hanya memiliki kurang dari empat titik. Hasil tidak dapat divalidasi dengan baik. Tetap simpan?')) return;
        if (calibrationPoints.length !== heights.length) {
            if (!window.confirm(`Daftar berisi ${heights.length} tinggi, tetapi ${calibrationPoints.length} titik telah dipilih. Simpan titik yang sudah ada?`)) return;
        }
        try {
            const result = await apiPost('/api/calibrate', { points: calibrationPoints });
            calibrationPoints = [];
            drawCalibrationPoints();
            setBanner(calibrationMessage, `Kalibrasi tersimpan (${result.scale.model.type}, ${result.scale.model.n} titik). ${result.peringatan?.join(' ') || ''}`, 'ok');
            await pollStatus();
        } catch (error) {
            setBanner(calibrationMessage, error.message, 'error');
        }
    }

    async function unlockCalibration() {
        if (!window.confirm('Buka kunci kalibrasi? Kalibrasi geometri dan seluruh koreksi alat baku akan direset. Lanjutkan hanya jika siap mengkalibrasi ulang.')) return;
        try {
            await apiPost('/api/unlock');
            calibrationPoints = [];
            drawCalibrationPoints();
            setBanner(calibrationMessage, 'Kalibrasi dibuka. Klik titik marker dari nilai terendah sampai tertinggi, lalu kunci kembali.', 'warn');
            await pollStatus();
        } catch (error) { setBanner(calibrationMessage, error.message, 'error'); }
    }
    document.getElementById('iot-lock-calibration').addEventListener('click', saveCalibration);
    document.getElementById('iot-unlock-calibration').addEventListener('click', unlockCalibration);
    document.getElementById('iot-undo-point').addEventListener('click', () => {
        if (calibrationLocked) return;
        calibrationPoints.pop(); drawCalibrationPoints();
    });
    document.getElementById('iot-reset-points').addEventListener('click', () => {
        if (calibrationLocked) return;
        calibrationPoints = []; drawCalibrationPoints();
        setBanner(calibrationMessage, 'Titik kalibrasi yang belum disimpan telah direset.', 'warn');
    });

    function displayCamera() {
        if (streamStarted) return;
        streamStarted = true;
        camera.src = ALAT_URL + '/stream';
    }
    camera.addEventListener('load', () => {
        camera.style.display = 'block';
        cameraPlaceholder.style.display = 'none';
        document.getElementById('iot-camera-caption').textContent = 'Video langsung dari kamera YOLO. Klik marker hanya saat kalibrasi terbuka.';
        drawCalibrationPoints();
    });
    camera.addEventListener('error', () => {
        camera.style.display = 'none';
        cameraPlaceholder.style.display = 'flex';
        document.getElementById('iot-camera-placeholder-title').textContent = 'Video kamera belum tersedia';
        document.getElementById('iot-camera-placeholder-text').textContent = 'Layanan status IoT dapat dijangkau, tetapi stream kamera belum bisa dibuka. Periksa kamera dan terminal Python.';
        document.getElementById('iot-camera-caption').textContent = 'Stream kamera tidak tersedia.';
    });

    function clearSubmittedMeasurement() {
        weightInput.value = '';
        heightInput.value = '';
        methodInput.value = '';
        existingDraftMeasurement = false;
        setBanner(saveMessage, 'Sesi berubah. Nilai dari subjek sebelumnya dihapus; tunggu hasil final subjek baru.', 'warn');
    }

    function updateReadings(d) {
        const s = d.sesi || {};
        const hasHeight = s.tinggi_final_cm !== null && s.tinggi_final_cm !== undefined;
        const hasWeight = s.berat_final_kg !== null && s.berat_final_kg !== undefined;
        const hasFinal = hasHeight && hasWeight && Number.isFinite(Number(s.tinggi_final_cm)) && Number.isFinite(Number(s.berat_final_kg));

        const heightValue = document.getElementById('iot-height-final');
        heightValue.textContent = hasHeight ? `${fmt(s.tinggi_final_cm, 1)} cm` : '-- cm';
        heightValue.classList.toggle('pending', !hasHeight);
        document.getElementById('iot-height-live').textContent = `Live: ${fmt(d.tinggi_live_cm, 1)} cm` + (s.sd_final_cm != null ? ` · SD ${fmt(s.sd_final_cm, 2)} cm` : '');
        document.getElementById('iot-height-progress').style.width = (hasHeight ? 100 : Math.min(100, 100 * Number(s.n_frame || 0) / Math.max(1, Number(s.n_target || 15)))) + '%';
        document.getElementById('iot-height-progress-label').textContent = hasHeight ? 'Tinggi final stabil' : `${s.n_frame || 0}/${s.n_target || 15} frame stabil`;

        const weightValue = document.getElementById('iot-weight-final');
        weightValue.textContent = hasWeight ? `${fmt(s.berat_final_kg, 2)} kg` : '-- kg';
        weightValue.classList.toggle('pending', !hasWeight);
        document.getElementById('iot-weight-live').textContent = `Live: ${fmt(d.berat_live_kg, 2)} kg`;
        document.getElementById('iot-weight-progress').style.width = hasWeight ? '100%' : (d.scale_ok ? '45%' : '0%');
        document.getElementById('iot-weight-state').textContent = hasWeight ? `Timbangan ${d.scale_state || 'LOCKED'}` : (d.scale_ok ? `Status: ${d.scale_state || 'menunggu stabil'}` : 'Menunggu data timbangan');

        if (hasFinal) {
            weightInput.value = Number(s.berat_final_kg).toFixed(2);
            heightInput.value = Number(s.tinggi_final_cm).toFixed(1);
            methodInput.value = 'berdiri';
            existingDraftMeasurement = true;
            setBanner(saveMessage, `Hasil final siap disimpan · Berat ${fmt(s.berat_final_kg, 2)} kg · Tinggi ${fmt(s.tinggi_final_cm, 1)} cm. Penilaian gizi akan dihitung oleh SiTumbuh.`, 'ok');
        } else if (!existingDraftMeasurement) {
            methodInput.value = '';
            if (hasHeight && !hasWeight) setBanner(saveMessage, 'Tinggi sudah stabil. Menunggu timbangan mencapai status LOCKED sebelum menyimpan.', 'warn');
            else if (hasWeight && !hasHeight) setBanner(saveMessage, 'Berat sudah terkunci. Tunggu tinggi badan stabil sebelum menyimpan.', 'warn');
            else setBanner(saveMessage, 'Menunggu hasil tinggi final dan berat terkunci dari perangkat.', 'warn');
        }

        const stateText = s.state === 'SELESAI' ? 'TINGGI STABIL' : (s.state === 'MENGUKUR' ? 'SEDANG MENGUKUR' : 'MENUNGGU SUBJEK');
        setPill(document.getElementById('iot-session-pill'), stateText, hasFinal ? 'ok' : (s.state === 'MENGUKUR' ? 'warn' : 'warn'));
        document.getElementById('iot-session-caption').textContent = `Sesi #${s.id ?? '-'} · ${s.alasan || 'Sesi pengukuran aktif'}`;
        document.getElementById('iot-measurement-message').textContent = d.status || 'Menunggu hasil dari kamera.';
        measurementState.dataset.state = hasFinal ? 'ok' : ((String(d.status || '').startsWith('ERROR')) ? 'error' : 'warn');
        document.getElementById('iot-diagnostics').textContent = `FPS ${fmt(d.fps, 1)} · Sumber ubun-ubun: ${d.head_src || '-'} · Tinggi pergelangan kaki: ${d.ankle_h_cm != null ? fmt(d.ankle_h_cm, 1) + ' cm' : '-'} · Tinggi mentah: ${d.raw_live_cm != null ? fmt(d.raw_live_cm, 1) + ' cm' : '-'}`;
        document.getElementById('iot-serial-raw').textContent = `Serial timbangan: ${d.raw_serial || 'menunggu data'}`;
        return hasFinal;
    }

    function updateCalibration(d) {
        const c = d.calib || {};
        calibrationLocked = !!c.locked;
        if (calibrationLocked) {
            const rmse = c.rmse_cm == null ? 'RMSE n/a' : `RMSE ${fmt(c.rmse_cm, 2)} cm`;
            setPill(calibrationPill, `TERKUNCI · ${c.n || 0} titik`, 'ok');
            setBanner(calibrationMessage, `Kalibrasi ${c.type || '-'} tersimpan · ${c.n || 0} titik · ${rmse}. Buka kunci hanya jika posisi kamera/alat berubah.`, 'ok');
            document.getElementById('iot-camera-placeholder-text').textContent = 'Layanan kamera terhubung. Video akan tampil di area ini.';
        } else {
            setPill(calibrationPill, 'BELUM TERKUNCI', 'warn');
            if (!calibrationPoints.length) setBanner(calibrationMessage, 'Klik titik marker dari tinggi terendah ke tertinggi. Gunakan empat hingga enam titik jika memungkinkan.', 'warn');
        }
        const ppc = c.px_per_cm != null ? `${fmt(c.px_per_cm, 2)} px/cm` : 'belum tersedia';
        document.getElementById('iot-camera-caption').textContent = calibrationLocked ? `Kalibrasi aktif · ${ppc}` : 'Kalibrasi belum terkunci; gunakan marker untuk menetapkan titik acuan.';
        document.getElementById('iot-next-point-caption').textContent = calibrationLocked ? 'Kalibrasi sudah terkunci' : `Titik kalibrasi berikutnya: ${nextCm() ?? 'selesai'} cm`;
    }

    function updateCorrection(d) {
        const k = d.koreksi || {};
        if (Number(k.n || 0) > 0) {
            const intercept = Number(k.intercept || 0);
            document.getElementById('iot-correction-info').textContent = `n = ${k.n} · TB = ${fmt(k.slope, 4)} × mentah ${intercept >= 0 ? '+' : '−'} ${fmt(Math.abs(intercept), 2)} cm · RMSE ${k.rmse_cm == null ? 'n/a' : fmt(k.rmse_cm, 2) + ' cm'}`;
        } else {
            document.getElementById('iot-correction-info').textContent = 'Belum ada koreksi alat baku (slope 1; offset 0).';
        }
    }

    async function pollStatus() {
        if (busyPolling) return;
        busyPolling = true;
        try {
            const response = await fetch(ALAT_URL + '/api/status', { cache: 'no-store' });
            if (!response.ok) throw new Error(`Status HTTP ${response.status}`);
            const d = await response.json();
            latestStatus = d;
            if (lastSessionId !== null && d.sesi && d.sesi.id !== lastSessionId) clearSubmittedMeasurement();
            if (d.sesi && d.sesi.id !== undefined) lastSessionId = d.sesi.id;
            setPill(connectionPill, d.scale_ok ? 'IoT & timbangan aktif' : 'IoT aktif · cek timbangan', d.scale_ok ? 'ok' : 'warn');
            displayCamera();
            updateCalibration(d);
            updateReadings(d);
            updateCorrection(d);
            if (!streamStarted || camera.style.display === 'none') {
                if (!streamStarted) displayCamera();
            }
        } catch (error) {
            setPill(connectionPill, 'Layanan IoT tidak terhubung', 'error');
            cameraPlaceholder.style.display = 'flex';
            document.getElementById('iot-camera-placeholder-title').textContent = 'Layanan IoT belum merespons';
            document.getElementById('iot-camera-placeholder-text').textContent = 'Jalankan Start-SiTumbuh.bat dari folder utama project agar layanan Python, Laravel, dan Vite aktif bersama.';
            setMeasurementMessage(error.message + '. Pastikan layanan IoT aktif pada alamat ' + ALAT_URL + '.', 'error');
            if (!existingDraftMeasurement) setBanner(saveMessage, 'Belum menerima data dari alat. Pastikan launcher SiTumbuh berjalan dan alamat lokal sesuai.', 'error');
        } finally {
            busyPolling = false;
        }
    }

    document.getElementById('iot-tare').addEventListener('click', async () => {
        if (!window.confirm('Pastikan pijakan timbangan KOSONG. Kirim perintah TARE?')) return;
        try {
            const result = await apiPost('/api/tare');
            if (!result.ok) throw new Error('Timbangan belum terhubung melalui serial.');
            setMeasurementMessage('Perintah TARE dikirim. Pastikan nilai kembali mendekati nol sebelum anak naik.', 'ok');
            clearSubmittedMeasurement();
            await pollStatus();
        } catch (error) { setMeasurementMessage(error.message, 'error'); }
    });

    document.getElementById('iot-remeasure').addEventListener('click', async () => {
        try {
            await apiPost('/api/session/remeasure');
            clearSubmittedMeasurement();
            setMeasurementMessage('Pengukuran tinggi diulang. Minta anak kembali pada posisi yang benar dan berdiri tegak.', 'warn');
            await pollStatus();
        } catch (error) { setMeasurementMessage(error.message, 'error'); }
    });

    document.getElementById('iot-new-subject').addEventListener('click', async () => {
        if (!window.confirm('Reset sesi pengukuran untuk anak yang sedang dipilih? Hasil ukur sementara yang belum disimpan akan dibersihkan.')) return;
        try {
            await apiPost('/api/session/reset');
            clearSubmittedMeasurement();
            setMeasurementMessage('Sesi pengukuran direset. Ukur anak yang sedang dipilih pada ringkasan data di atas.', 'warn');
            await pollStatus();
        } catch (error) { setMeasurementMessage(error.message, 'error'); }
    });

    document.getElementById('iot-add-correction').addEventListener('click', async () => {
        const referenceHeight = Number.parseFloat(referenceInput.value);
        if (!Number.isFinite(referenceHeight)) {
            setBanner(calibrationMessage, 'Masukkan tinggi dari alat baku terlebih dahulu.', 'error');
            return;
        }
        try {
            const result = await apiPost('/api/correction/add', { ref_cm: referenceHeight, sesi_id: latestStatus?.sesi?.id ?? null });
            const warnings = result.peringatan?.length ? ' ' + result.peringatan.join(' ') : '';
            setBanner(calibrationMessage, 'Pasangan koreksi berhasil disimpan.' + warnings, 'ok');
            referenceInput.value = '';
            await pollStatus();
        } catch (error) { setBanner(calibrationMessage, error.message, 'error'); }
    });

    document.getElementById('iot-reset-correction').addEventListener('click', async () => {
        if (!window.confirm('Hapus semua pasangan koreksi alat baku?')) return;
        try {
            await apiPost('/api/correction/reset');
            setBanner(calibrationMessage, 'Koreksi alat baku dihapus. Geometri kalibrasi kamera tetap tersimpan.', 'ok');
            await pollStatus();
        } catch (error) { setBanner(calibrationMessage, error.message, 'error'); }
    });

    document.getElementById('iot-measure-form').addEventListener('submit', event => {
        const weight = Number.parseFloat(String(weightInput.value).replace(',', '.'));
        const height = Number.parseFloat(String(heightInput.value).replace(',', '.'));
        const currentFinal = latestStatus && latestStatus.sesi &&
            latestStatus.sesi.berat_final_kg != null && latestStatus.sesi.tinggi_final_cm != null;
        const valid = Number.isFinite(weight) && weight >= 1 && weight <= 40 && Number.isFinite(height) && height >= 40 && height <= 130;
        if (!valid || (!currentFinal && !existingDraftMeasurement) || methodInput.value !== 'berdiri') {
            event.preventDefault();
            setBanner(saveMessage, 'Belum bisa menyimpan. Tunggu sampai tinggi final stabil dan berat timbangan terkunci, lalu periksa hasil ukur sebelum menekan Simpan & Hitung Hasil.', 'error');
            return;
        }
        const submitButton = document.getElementById('iot-submit-measurement');
        submitButton.disabled = true;
        submitButton.textContent = 'Menyimpan hasil pengukuran…';
    });

    drawCalibrationPoints();
    async function initializeMeasurementPage() {
        // Hindari data anak sebelumnya terbawa ke kunjungan baru. Jika pengguna
        // kembali dengan hasil draf yang sudah final, pertahankan hasil tersebut.
        if (!existingDraftMeasurement) {
            try { await apiPost('/api/session/reset'); } catch (_) { /* pollStatus akan menampilkan status koneksi */ }
        }
        await pollStatus();
        window.setInterval(pollStatus, 700);
    }
    initializeMeasurementPage();
})();
</script>
@endpush
