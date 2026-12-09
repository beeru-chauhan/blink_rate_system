# Blink Rate Monitoring System

This project uses OpenCV and MediaPipe Face Mesh to estimate eye aspect ratio
(EAR), count blinks, and record a session. It includes a Streamlit frontend and
a standalone OpenCV backend runner.

## Requirements

- Python 3.11 (recommended for the pinned MediaPipe version)
- A working webcam

## Setup and run (Windows PowerShell)

From this project folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
streamlit run frontend.py
```

If PowerShell blocks activation, run the script without activating the
environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run frontend.py
```

<<<<<<< HEAD
Open the local URL printed by Streamlit. Use **Start monitoring** and
**Stop monitoring** in the page; the live feed and metrics refresh while the
camera runs. The UI displays the generated graph and provides CSV and graph
downloads. Session files are saved in `output\blink_data.csv` and
`output\blink_rate_graph.png`. The CSV contains blink-event and periodic
metric rows; `blink_rate_bpm` is the cumulative session-average rate.
=======
Open the URL printed by Streamlit and allow camera access when prompted by your
browser. Use the camera control to start and stop the live feed; the metrics
refresh while it runs. The UI displays the generated graph and provides CSV and
graph downloads. Each session is saved to uniquely named files in `output\`.
The CSV contains blink-event and periodic metric rows; `blink_rate_bpm` is the
cumulative session-average rate.

The Streamlit interface captures video in the user's browser with WebRTC, so
the server does not need a locally attached webcam. On networks that block
direct WebRTC connections, a TURN server may also be required.
>>>>>>> clean-main

To run the standalone OpenCV window instead:

```powershell
python main.py
```

In the standalone window, press `q` or `ESC` to stop.

Run the rate-engine tests with:

```powershell
python -m unittest discover -s tests -v
```

Optional arguments:

```powershell
python main.py --camera 1
python main.py --ear-threshold 0.20 --min-closed-frames 2
python main.py --output-dir recordings\session1
```

The default EAR threshold is a starting point, not a medical measurement.
Lighting, camera placement, and individual eye shape can affect detection.
