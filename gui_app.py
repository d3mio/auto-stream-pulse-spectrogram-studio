import os
import queue
import threading
import time
import numpy as np

import customtkinter as ctk
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class TelemetryWorker(threading.Thread):
    def __init__(self, data_queue, config):
        super().__init__(daemon=True)
        self.data_queue = data_queue
        self.config = config
        self.running = threading.Event()
        self.running.set()
        self.step = 0

    def run(self):
        fs = 500.0  # Sampling frequency
        while self.running.is_set():
            if not self.config.get("streaming", True):
                time.sleep(0.05)
                continue

            # Generate time vector for chunk
            n_samples = 50
            t = np.arange(self.step, self.step + n_samples) / fs
            self.step += n_samples

            freq1 = self.config.get("freq1", 10.0)
            freq2 = self.config.get(
                "freq2", 45.0
            )  # Ensure well within Nyquist (250Hz)
            noise_level = self.config.get("noise", 0.2)

            # Base signals
            signal = np.sin(2 * np.pi * freq1 * t) + 0.5 * np.cos(
                2 * np.pi * freq2 * t
            )

            # Apply modulation if enabled
            if self.config.get("modulation", False):
                mod = 1.5 + 0.5 * np.sin(2 * np.pi * 1.0 * t)
                signal *= mod

            # Add noise
            noise = np.random.normal(0, noise_level, size=t.shape)
            composite = signal + noise

            # Push to queue
            try:
                self.data_queue.put_nowait((t, composite))
            except queue.Full:
                pass

            time.sleep(0.04)

    def stop(self):
        self.running.clear()


class StreamPulseStudio(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("StreamPulse Real-Time Telemetry & Spectrogram Studio")
        self.geometry("1400x850")
        self.minsize(1100, 700)

        # Config and State
        self.data_queue = queue.Queue(maxsize=100)
        self.config = {
            "streaming": True,
            "freq1": 12.0,
            "freq2": 45.0,
            "noise": 0.25,
            "modulation": True,
            "filter_mode": "Raw (None)",
        }

        self.time_buffer = np.array([])
        self.signal_buffer = np.array([])
        self.max_buffer_len = 1000

        # Spectrogram history matrix (frequencies x time_frames)
        self.spec_history_len = 100
        self.spec_matrix = np.zeros((64, self.spec_history_len))

        # Build UI Layout
        self._setup_layout()

        # Start Worker Thread
        self.worker = TelemetryWorker(self.data_queue, self.config)
        self.worker.start()

        # Start GUI polling loop
        self.after(50, self._poll_data)

    def _setup_layout(self):
        # Main Grid: 2 columns (Sidebar, Workspace)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---------------------------------------------------------
        # SIDEBAR / CONTROL PANEL
        # ---------------------------------------------------------
        self.sidebar = ctk.CTkFrame(self, width=320, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(9, weight=1)

        # App Branding
        self.logo_label = ctk.CTkLabel(
            self.sidebar,
            text="StreamPulse Studio",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

        self.sub_label = ctk.CTkLabel(
            self.sidebar,
            text="Real-Time Telemetry & Spectrogram",
            font=ctk.CTkFont(size=11),
            text_color="gray70",
        )
        self.sub_label.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="w")

        # Stream Control Section
        self.stream_frame = ctk.CTkFrame(self.sidebar)
        self.stream_frame.grid(
            row=2, column=0, padx=15, pady=10, sticky="ew"
        )

        self.btn_toggle = ctk.CTkButton(
            self.stream_frame,
            text="Pause Stream",
            fg_color="#d97706",
            hover_color="#b45309",
            command=self._toggle_stream,
        )
        self.btn_toggle.pack(
            side="left", fill="x", expand=True, padx=10, pady=10
        )

        self.btn_reset = ctk.CTkButton(
            self.stream_frame,
            text="Reset",
            fg_color="#4b5563",
            hover_color="#374151",
            command=self._reset_buffers,
            width=70,
        )
        self.btn_reset.pack(
            side="right", fill="x", expand=False, padx=(0, 10), pady=10
        )

        # Telemetry Parameters
        self.param_frame = ctk.CTkFrame(self.sidebar)
        self.param_frame.grid(
            row=3, column=0, padx=15, pady=10, sticky="ew"
        )

        ctk.CTkLabel(
            self.param_frame,
            text="Signal Generator Controls",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(10, 5))

        # Freq 1 Slider
        self.lbl_f1 = ctk.CTkLabel(
            self.param_frame, text=f"Carrier Freq 1: {self.config['freq1']} Hz"
        )
        self.lbl_f1.pack(anchor="w", padx=15, pady=(5, 0))
        self.slider_f1 = ctk.CTkSlider(
            self.param_frame,
            from_=1.0,
            to=50.0,
            number_of_steps=49,
            command=self._update_freq1,
        )
        self.slider_f1.set(self.config["freq1"])
        self.slider_f1.pack(anchor="center", padx=15, pady=(0, 10), fill="x")

        # Freq 2 Slider
        self.lbl_f2 = ctk.CTkLabel(
            self.param_frame,
            text=f"Harmonic Freq 2: {self.config['freq2']} Hz",
        )
        self.lbl_f2.pack(anchor="w", padx=15, pady=(5, 0))
        self.slider_f2 = ctk.CTkSlider(
            self.param_frame,
            from_=10.0,
            to=120.0,
            number_of_steps=110,
            command=self._update_freq2,
        )
        self.slider_f2.set(self.config["freq2"])
        self.slider_f2.pack(anchor="center", padx=15, pady=(0, 10), fill="x")

        # Noise Slider
        self.lbl_noise = ctk.CTkLabel(
            self.param_frame,
            text=f"Noise Floor: {self.config['noise']:.2f} V",
        )
        self.lbl_noise.pack(anchor="w", padx=15, pady=(5, 0))
        self.slider_noise = ctk.CTkSlider(
            self.param_frame,
            from_=0.0,
            to=1.0,
            number_of_steps=20,
            command=self._update_noise,
        )
        self.slider_noise.set(self.config["noise"])
        self.slider_noise.pack(anchor="center", padx=15, pady=(0, 15), fill="x")

        # Custom Filters & Modulations
        self.filter_frame = ctk.CTkFrame(self.sidebar)
        self.filter_frame.grid(
            row=4, column=0, padx=15, pady=10, sticky="ew"
        )

        ctk.CTkLabel(
            self.filter_frame,
            text="DSP & Filter Pipeline",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.chk_mod = ctk.CTkCheckBox(
            self.filter_frame,
            text="Amplitude Modulation",
            command=self._toggle_mod,
        )
        self.chk_mod.pack(anchor="w", padx=15, pady=5)
        self.chk_mod.select()

        ctk.CTkLabel(self.filter_frame, text="Digital Filter Mode:").pack(
            anchor="w", padx=15, pady=(5, 0)
        )
        self.opt_filter = ctk.CTkOptionMenu(
            self.filter_frame,
            values=[
                "Raw (None)",
                "Low-Pass (30Hz)",
                "Band-Pass (10-60Hz)",
                "High-Pass (20Hz)",
            ],
            command=self._change_filter,
        )
        self.opt_filter.pack(anchor="center", padx=15, pady=(5, 15), fill="x")

        # System Status Box
        self.status_frame = ctk.CTkFrame(self.sidebar, fg_color="#111827")
        self.status_frame.grid(
            row=10, column=0, padx=15, pady=15, sticky="nsew"
        )

        self.lbl_status_title = ctk.CTkLabel(
            self.status_frame,
            text="System Telemetry Stats",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#38bdf8",
        )
        self.lbl_status_title.pack(
            anchor="w", padx=12, pady=(10, 5)
        )  # Added missing closing parenthesis

        self.lbl_stat_rms = ctk.CTkLabel(
            self.status_frame, text="RMS Voltage: 0.00 V", font=("Consolas", 11)
        )
        self.lbl_stat_rms.pack(anchor="w", padx=12, pady=2)

        self.lbl_stat_peak = ctk.CTkLabel(
            self.status_frame,
            text="Peak Amplitude: 0.00 V",
            font=("Consolas", 11),
        )
        self.lbl_stat_peak.pack(anchor="w", padx=12, pady=2)

        self.lbl_stat_rate = ctk.CTkLabel(
            self.status_frame,
            text="Packet Ingest: 500 Hz",
            font=("Consolas", 11),
        )
        self.lbl_stat_rate.pack(anchor="w", padx=12, pady=(2, 10))

        # ---------------------------------------------------------
        # WORKSPACE AREA (PLOTS)
        # ---------------------------------------------------------
        self.workspace = ctk.CTkFrame(self, fg_color="transparent")
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=15, pady=15)
        self.workspace.grid_rowconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(1, weight=1)
        self.workspace.grid_columnconfigure(0, weight=1)

        # Matplotlib Figure setup with dark theme
        plt.style.use("dark_background")
        self.fig, (self.ax_wave, self.ax_spec) = plt.subplots(
            2, 1, figsize=(10, 7)
        )
        self.fig.patch.set_facecolor("#1a1a1a")

        # Waveform Subplot
        self.ax_wave.set_facecolor("#111111")
        self.ax_wave.set_title(
            "Real-Time Telemetry Waveform", color="#f3f4f6", fontsize=11
        )
        self.ax_wave.set_xlabel("Time (s)", color="#9ca3af", fontsize=9)
        self.ax_wave.set_ylabel("Amplitude (V)", color="#9ca3af", fontsize=9)
        self.ax_wave.grid(True, color="#333333", linestyle="--", alpha=0.7)
        (self.line_wave,) = self.ax_wave.plot(
            [], [], color="#38bdf8", linewidth=1.5
        )

        # Spectrogram Subplot
        self.ax_spec.set_facecolor("#111111")
        self.ax_spec.set_title(
            "Streaming Frequency Spectrogram (FFT Magnitude)",
            color="#f3f4f6",
            fontsize=11,
        )
        self.ax_spec.set_xlabel(
            "Time Frames (history)", color="#9ca3af", fontsize=9
        )
        self.ax_spec.set_ylabel(
            "Frequency Bin", color="#9ca3af", fontsize=9
        )

        # Initialize imshow with zeros matrix
        self.im_spec = self.ax_spec.imshow(
            self.spec_matrix,
            aspect="auto",
            origin="lower",
            cmap="magma",
            extent=[0, self.spec_history_len, 0, 250],
        )
        self.fig.colorbar(
            self.im_spec, ax=self.ax_spec, format="%2.1f dB", pad=0.02
        )

        self.fig.tight_layout()

        # Embed into Tkinter Canvas
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.workspace)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.grid(
            row=0, column=0, rowspan=2, sticky="nsew", padx=5, pady=5
        )

    # ---------------------------------------------------------
    # EVENT HANDLERS & LOGIC
    # ---------------------------------------------------------
    def _toggle_stream(self):
        current = self.config["streaming"]
        self.config["streaming"] = not current
        if self.config["streaming"]:
            self.btn_toggle.configure(
                text="Pause Stream",
                fg_color="#d97706",
                hover_color="#b45309",
            )
        else:
            self.btn_toggle.configure(
                text="Resume Stream",
                fg_color="#16a34a",
                hover_color="#15803d",
            )

    def _reset_buffers(self):
        self.time_buffer = np.array([])
        self.signal_buffer = np.array([])
        self.spec_matrix.fill(0)

    def _update_freq1(self, val):
        self.config["freq1"] = float(val)
        self.lbl_f1.configure(text=f"Carrier Freq 1: {float(val):.1f} Hz")

    def _update_freq2(self, val):
        self.config["freq2"] = float(val)
        self.lbl_f2.configure(text=f"Harmonic Freq 2: {float(val):.1f} Hz")

    def _update_noise(self, val):
        self.config["noise"] = float(val)
        self.lbl_noise.configure(text=f"Noise Floor: {float(val):.2f} V")

    def _toggle_mod(self):
        self.config["modulation"] = bool(self.chk_mod.get())

    def _change_filter(self, choice):
        self.config["filter_mode"] = choice

    def _apply_dsp_filter(self, sig):
        mode = self.config["filter_mode"]
        if mode == "Low-Pass (30Hz)":
            # Simple moving average approximation for low-pass smoothing
            window_size = 5
            if len(sig) >= window_size:
                return np.convolve(
                    sig, np.ones(window_size) / window_size, mode="same"
                )
        elif mode == "High-Pass (20Hz)":
            # Simple difference high-pass filter
            if len(sig) > 1:
                return sig - np.concatenate(([sig[0]], sig[:-1]))
        elif mode == "Band-Pass (10-60Hz)":
            # Combined smooth & difference
            if len(sig) > 5:
                smoothed = np.convolve(sig, np.ones(3) / 3, mode="same")
                return smoothed - np.concatenate(
                    ([smoothed[0], smoothed[1]], smoothed[:-2])
                )
        return sig

    def _poll_data(self):
        # Pull all available chunks from queue
        updated = False
        while not self.data_queue.empty():
            try:
                t_chunk, sig_chunk = self.data_queue.get_nowait()
                # Apply DSP filter pipeline
                sig_chunk = self._apply_dsp_filter(sig_chunk)

                self.time_buffer = np.concatenate((self.time_buffer, t_chunk))
                self.signal_buffer = np.concatenate(
                    (self.signal_buffer, sig_chunk)
                )
                updated = True
            except queue.Empty:
                break

        # Keep fixed buffer size window
        if len(self.time_buffer) > self.max_buffer_len:
            self.time_buffer = self.time_buffer[-self.max_buffer_len :]
            self.signal_buffer = self.signal_buffer[-self.max_buffer_len :]

        if updated and len(self.signal_buffer) > 50:
            # Update Waveform plot
            self.line_wave.set_xdata(self.time_buffer)
            self.line_wave.set_ydata(self.signal_buffer)

            self.ax_wave.set_xlim(
                self.time_buffer[0], self.time_buffer[-1] + 0.01
            )
            ymin, ymax = np.min(self.signal_buffer), np.max(
                self.signal_buffer
            )
            margin = (ymax - ymin) * 0.1 if ymax != ymin else 1.0
            self.ax_wave.set_ylim(ymin - margin, ymax + margin)

            # Compute Real-Time FFT magnitude for Spectrogram column
            windowed_sig = self.signal_buffer[
                -256:
            ]  # take latest 256 samples
            if len(windowed_sig) == 256:
                fft_res = np.abs(np.fft.rfft(windowed_sig * np.hanning(256)))
                fft_db = 20 * np.log10(
                    fft_res + 1e-6
                )  # Convert to dB scale

                # Resize to match 64 bins
                if len(fft_res) >= 64:
                    bin_slice = fft_db[:64]
                else:
                    bin_slice = np.pad(
                        fft_db, (0, 64 - len(fft_db)), "constant"
                    )

                # Shift spectrogram matrix left and insert new column
                self.spec_matrix = np.roll(self.spec_matrix, -1, axis=1)
                self.spec_matrix[:, -1] = bin_slice

                self.im_spec.set_data(self.spec_matrix)
                self.im_spec.set_clim(
                    vmin=np.min(self.spec_matrix),
                    vmax=np.max(self.spec_matrix),
                )

            # Update telemetry stats
            rms = np.sqrt(np.mean(self.signal_buffer ** 2))
            peak = np.max(np.abs(self.signal_buffer))
            self.lbl_stat_rms.configure(
                text=f"RMS Voltage: {rms:.3f} V"
            )  # Added missing closing parenthesis
            self.lbl_stat_peak.configure(text=f"Peak Amplitude: {peak:.3f} V")

            # Redraw canvas efficiently
            self.canvas.draw()

        # Schedule next poll
        self.after(40, self._poll_data)

    def destroy(self):
        self.worker.stop()
        super().destroy()


if __name__ == "__main__":
    app = StreamPulseStudio()
    app.mainloop()
