from __future__ import annotations

import os
import queue
import tempfile
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pymupdf as fitz


@dataclass(frozen=True)
class CompressionProfile:
    dpi_threshold: int
    dpi_target: int
    quality: int


PROFILES = {
    "Light (best quality)": CompressionProfile(240, 200, 85),
    "Balanced (recommended)": CompressionProfile(180, 150, 75),
    "Strong (smaller file)": CompressionProfile(150, 110, 60),
}


@dataclass(frozen=True)
class CompressionResult:
    input_size: int
    output_size: int

    @property
    def saved_percent(self) -> float:
        if self.input_size == 0:
            return 0.0
        return (self.input_size - self.output_size) * 100 / self.input_size


def compress_pdf(source: Path, destination: Path, profile: CompressionProfile) -> CompressionResult:
    source = source.expanduser().resolve()
    destination = destination.expanduser().resolve()

    if source == destination:
        raise ValueError("Choose a different output file so the original PDF stays untouched.")
    if not source.is_file():
        raise FileNotFoundError(f"PDF not found: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError("The selected input file must have a .pdf extension.")
    if destination.suffix.lower() != ".pdf":
        raise ValueError("The output file must have a .pdf extension.")
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"Output folder not found: {destination.parent}")

    input_size = source.stat().st_size
    temp_path: Path | None = None
    try:
        with fitz.open(source) as document:
            if document.needs_pass:
                raise ValueError("This PDF is password-protected. Unlock it before compressing.")

            document.rewrite_images(
                dpi_threshold=profile.dpi_threshold,
                dpi_target=profile.dpi_target,
                quality=profile.quality,
            )

            file_descriptor, temp_name = tempfile.mkstemp(
                prefix=".pdf-compressor-",
                suffix=".pdf",
                dir=destination.parent,
            )
            os.close(file_descriptor)
            temp_path = Path(temp_name)
            document.save(
                temp_path,
                garbage=4,
                deflate=True,
                deflate_images=True,
                deflate_fonts=True,
                clean=True,
            )

        output_size = temp_path.stat().st_size
        os.replace(temp_path, destination)
        temp_path = None
        return CompressionResult(input_size, output_size)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


class PdfCompressorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Offline PDF Compressor")
        self.root.minsize(480, 310)
        self.root.resizable(False, False)

        self.source_path: Path | None = None
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.profile_name = tk.StringVar(value="Balanced (recommended)")
        self.file_label = tk.StringVar(value="No PDF selected")
        self.status_label = tk.StringVar(value="Your files stay on this computer.")

        self._build_ui()
        self.root.after(100, self._check_worker)

    def _build_ui(self) -> None:
        frame = ttk.Frame(self.root, padding=24)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Compress a PDF", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="Reduce PDF size locally. Your documents are never uploaded.",
            wraplength=420,
        ).pack(anchor="w", pady=(5, 20))

        file_row = ttk.Frame(frame)
        file_row.pack(fill="x")
        self.choose_button = ttk.Button(file_row, text="Choose PDF", command=self._choose_pdf)
        self.choose_button.pack(side="left")
        ttk.Label(file_row, textvariable=self.file_label, wraplength=300).pack(
            side="left", padx=(12, 0)
        )

        ttk.Label(frame, text="Compression level").pack(anchor="w", pady=(20, 6))
        self.profile_box = ttk.Combobox(
            frame,
            textvariable=self.profile_name,
            values=list(PROFILES),
            state="readonly",
        )
        self.profile_box.pack(fill="x")

        self.compress_button = ttk.Button(
            frame,
            text="Compress PDF",
            command=self._start_compression,
            state="disabled",
        )
        self.compress_button.pack(anchor="w", pady=(18, 12))

        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 10))
        ttk.Label(frame, textvariable=self.status_label, wraplength=420).pack(anchor="w")

    def _choose_pdf(self) -> None:
        selected = filedialog.askopenfilename(
            title="Choose a PDF",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if selected:
            self.source_path = Path(selected)
            self.file_label.set(self.source_path.name)
            self.compress_button.configure(state="normal")
            self.status_label.set("Choose a compression level, then compress.")

    def _start_compression(self) -> None:
        if self.source_path is None:
            return

        destination_name = f"{self.source_path.stem}_compressed.pdf"
        selected = filedialog.asksaveasfilename(
            title="Save compressed PDF",
            initialdir=self.source_path.parent,
            initialfile=destination_name,
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not selected:
            return

        source = self.source_path
        destination = Path(selected)
        profile = PROFILES[self.profile_name.get()]
        self._set_busy(True)
        self.status_label.set("Compressing…")
        threading.Thread(
            target=self._compress_in_background,
            args=(source, destination, profile),
            daemon=True,
        ).start()

    def _compress_in_background(
        self,
        source: Path,
        destination: Path,
        profile: CompressionProfile,
    ) -> None:
        try:
            result = compress_pdf(source, destination, profile)
        except Exception as error:
            self.result_queue.put(("error", error))
        else:
            self.result_queue.put(("success", (destination, result)))

    def _check_worker(self) -> None:
        try:
            outcome, value = self.result_queue.get_nowait()
        except queue.Empty:
            self.root.after(100, self._check_worker)
            return

        self._set_busy(False)
        if outcome == "error":
            messagebox.showerror("Could not compress PDF", str(value), parent=self.root)
            self.status_label.set("Compression failed. Your original PDF was not changed.")
        else:
            destination, result = value
            reduction = result.saved_percent
            if reduction > 0:
                summary = (
                    f"Saved {reduction:.1f}% "
                    f"({self._format_size(result.input_size)} → "
                    f"{self._format_size(result.output_size)})."
                )
            elif reduction < 0:
                summary = (
                    f"The PDF is {abs(reduction):.1f}% larger after optimization "
                    f"({self._format_size(result.input_size)} → "
                    f"{self._format_size(result.output_size)})."
                )
            else:
                summary = "The PDF size did not change."
            self.status_label.set(f"Done: {destination.name} — {summary}")
            messagebox.showinfo("Compression complete", self.status_label.get(), parent=self.root)

        self.root.after(100, self._check_worker)

    def _set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else ("normal" if self.source_path else "disabled")
        self.choose_button.configure(state=state)
        self.compress_button.configure(state=state)
        self.profile_box.configure(state="disabled" if busy else "readonly")
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    @staticmethod
    def _format_size(size: int) -> str:
        value = float(size)
        for unit in ("B", "KB", "MB", "GB"):
            if value < 1024 or unit == "GB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} GB"


def main() -> None:
    root = tk.Tk()
    PdfCompressorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
