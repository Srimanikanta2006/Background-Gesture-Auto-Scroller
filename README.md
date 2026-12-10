# ✌️ Background Hand Gesture Auto-Scroller

A lightweight, completely free, and 100% offline background utility for Windows that watches your webcam for a **2-finger peace sign** and slowly glides the screen downwards for comfortable hands-free reading.

Designed specifically for reading long responses on **ChatGPT**, blog posts, technical documentation, PDFs, and ebooks without ever touching your mouse or touchpad.

<p align="center">
  <img src="assets/demo.gif" alt="Background Gesture Auto-Scroller Demo Walkthrough" width="100%" style="border-radius: 8px;" />
</p>
<p align="center">
  <em>⚡ <b>Live Commercial Demo:</b> ✌ Raise 2 fingers to smoothly auto-scroll line-by-line &bull; ✊ Close your palm into a fist to stop instantly.</em><br>
  <em>(Also available as <a href="assets/demo.mp4">High-Resolution MP4 Video</a>)</em>
</p>

---

## ⚡ Quickstart (Command-Line)

If you prefer using the terminal (PowerShell or Command Prompt), follow these steps:

### 1. Clone the Repository
```bash
git clone https://github.com/Srimanikanta2006/Background-Gesture-Auto-Scroller.git
cd Background-Gesture-Auto-Scroller
```

### 2. Create and Activate Virtual Environment
```powershell
# Create isolated environment
python -m venv .venv

# Activate it (PowerShell)
.\.venv\Scripts\Activate.ps1

# (Optional) If you are using Command Prompt (cmd) instead:
# .venv\Scripts\activate.bat
```

### 3. Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Launch in the Background
```powershell
# Option A: Completely silent background launch (Recommended)
wscript start_silent.vbs

# Option B: Run via pythonw (no terminal window)
.\.venv\Scripts\pythonw.exe main.pyw
```
> The tool is now running silently! Look for the small icon in your **Windows System Tray** (bottom-right of your taskbar, next to the clock).

---

## 🖱️ Quickstart (1-Click GUI Method)

If you don't want to touch the terminal:

1. Download or clone this folder.
2. Double-click **`setup.bat`** (creates the `.venv` and installs all packages automatically).
3. Double-click **`start_silent.vbs`** to launch silently in the background.

---

## 🖐️ Hand Gestures Cheat Sheet

### Toggle Mode *(Default — Hands-Free Reading)*
No need to keep holding your hand in the air!

| Gesture | How to Hold Your Hand | What Happens |
|---|---|---|
| **✌ Peace Sign** *(flash once)* | **Index + Middle fingers extended up** | **Starts / Toggles Auto-Scroll Down** *(you can drop your hand!)* |
| **☝ 1 Finger** *(hold)* | **Index finger only extended up** | **Back-Scroll Up** while held *(pauses down-scroll when released)* |
| **🖐 Open Palm** | All 4–5 fingers extended | **Instant Stop (Idle)** |
| **✊ Closed Fist** | All fingers curled inward | **Ignored** *(never stops auto-scroll or triggers scroll)* |

### Hold Mode *(Switchable via System Tray)*
Prefer scrolling only while your hand is raised? Switch to **Hold Mode** from the tray menu:
- **✌ 2 Fingers held** $\rightarrow$ Scroll Down
- **☝ 1 Finger held** $\rightarrow$ Back-Scroll Up
- **✊ Fist / 🖐 Open Palm / Hand Down** $\rightarrow$ Instant Stop

> **Palm Safety Feature**: Closed palms or loose fists will **never** trigger scrolling. The engine calculates bone elongation ratios and requires exact finger alignment before sending any scroll pulse.

---

## 🎛️ System Tray Menu & Controls

Right-click the circular icon in your Windows Taskbar Tray (near the clock) to access the menu:

* **Pause / Resume Detection**: Temporarily freeze gesture tracking without quitting.
* **Control Mode**:
  * `Toggle Mode (Flash 2 Fingers = Auto-Scroll)` *(Default)*
  * `Hold Mode (Scroll Only While Held)`
* **Scroll Speed**:
  * `Ultra Slow (Reading Speed - Recommended)`: Gentle line-by-line reading speed.
  * `Slow (Comfortable Reading)`: Smooth teleprompter speed.
  * `Normal (Glide)`: Faster skimming speed.
  * `Fast`: Quick navigation.
* **Show Camera Test (Preview)**: Opens a live preview window with your hand landmarks drawn. Press `q` to close.
* **Exit Gesture Scroller**: Cleanly frees your webcam and terminates the background process.

---

## 🧪 Testing & Diagnostics

### 1. Visual Camera & Gesture Test
Test your webcam lighting and verify gesture detection with live diagnostic banners:
```powershell
.\.venv\Scripts\python.exe test_camera.py
```
* Shows `2 Fingers -> SCROLLING DOWN`, `1 Finger -> BACK-SCROLL UP`, or `Open Palm / Closed Fist -> IDLE`.
* Press **`m`** to switch between Toggle and Hold modes, and **`q`** to close the preview window.

### 2. Run Automated Unit Tests
Run the deterministic geometric & state-machine test suite (requires no camera, runs in < 0.3s):
```powershell
.\.venv\Scripts\python.exe -m unittest discover -v tests
```

---

## 🛑 Stopping the Background App

To stop the background process at any time:

### Using the Batch Script:
Double-click **`stop.bat`**.

### Or via PowerShell:
```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*main.pyw*' } | Stop-Process -Force
```

---

## 🔒 Security & Privacy

* **100% Offline**: All computer vision runs locally on your CPU using Google MediaPipe.
* **Zero Telemetry**: No camera frames, images, or metrics are ever saved to disk or transmitted over the internet.
* **Single-Instance Mutex**: Uses native Windows `CreateMutexW` to prevent duplicate background instances from competing for your webcam.
* **Top-Left Corner Fail-Safe & Timeout**: Moving your mouse cursor into the top-left corner of your primary screen immediately pauses scrolling, and Toggle Mode auto-stops after 30 minutes of continuous unattended scrolling.
* **Adaptive Low-Load Polling**: Drops webcam checks to ~5.5 FPS when no hand is in frame and releases the camera completely when paused.

---

## 📁 Project Structure

```text
Background-Gesture-Auto-Scroller/
├── engine/
│   ├── camera.py            # Low-latency DirectShow webcam opener & overlay helper
│   ├── gesture_detector.py  # Scale-invariant MediaPipe 2-finger / 1-finger / palm detector
│   └── scroller.py          # Win32 smooth wheel scroller, fail-safe, & Toggle/Hold state machine
├── tests/
│   ├── test_gesture.py      # Gesture classification & edge-case unit tests
│   └── test_scroller.py     # Scroller, fail-safe, & Toggle/Hold unit tests
├── assets/
│   ├── demo.gif             # Animated README walkthrough
│   └── demo.mp4             # High-resolution video walkthrough
├── main.pyw                 # Invisible background runner & Windows System Tray app
├── test_camera.py           # Live camera preview & gesture diagnostic tool
├── generate_promo_video.py  # Script to regenerate demo.gif / demo.mp4
├── setup.bat                # One-click virtual environment & dependency installer
├── start_silent.vbs         # Stealth background launcher (zero terminal window)
├── start.bat                # Standard background launcher
├── stop.bat                 # Folder-scoped background process stopper
└── requirements.txt         # Pinned Python dependencies
```

---

## 🛠️ Troubleshooting

| Problem | Cause | Solution Command / Action |
|---|---|---|
| Camera not opening | Another app (Zoom, Teams, Chrome) is using it | Close other camera apps and restart with `start_silent.vbs` |
| `setup.bat` fails | Python not installed or not in system PATH | Install Python 3.10 or 3.11 from [python.org](https://www.python.org/) and check **"Add Python to PATH"** |
| Execution Policy Error in PowerShell | PowerShell script execution restricted | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` before activating `.venv` |
| Process won't stop | Process running under another PID | Run `stop.bat` or kill via PowerShell command shown above |
