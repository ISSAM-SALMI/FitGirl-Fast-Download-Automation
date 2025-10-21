import os
import queue
import threading
import time
from typing import List, Dict, Optional
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from link_extractor_wrapper import LinkExtractor
from downloader_wrapper import Downloader, DownloadResult

APP_LOG = os.path.join(os.path.dirname(__file__), 'app.log')

class ThreadSafeLogger:
    def __init__(self, text_widget: tk.Text):
        self.text = text_widget
        self.lock = threading.Lock()

    def log(self, msg: str):
        ts = time.strftime('%Y-%m-%d %H:%M:%S')
        line = f"[{ts}] {msg}\n"
        with self.lock:
            self.text.insert(tk.END, line)
            self.text.see(tk.END)
        try:
            with open(APP_LOG, 'a', encoding='utf-8') as f:
                f.write(line)
        except Exception:
            pass

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('FitGirl Fast Download - GUI')
        self.geometry('1000x700')
        self.minsize(900, 600)

        self.extractor = LinkExtractor()
        self.downloader = Downloader()

        self.links: List[str] = []
        self.queue_links: List[str] = []
        # thread holder
        self.download_thread = None  # type: Optional[threading.Thread]
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()  # when set => paused

        self._build_ui()

    def _build_ui(self):
        # Top frame: input + buttons
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(top, text='Source URL or File Path:').pack(side=tk.LEFT)
        self.entry_source = ttk.Entry(top)
        self.entry_source.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)

        btn_browse = ttk.Button(top, text='Browse', command=self._browse_file)
        btn_browse.pack(side=tk.LEFT)

        btn_extract = ttk.Button(top, text='Start Extraction', command=self._start_extraction)
        btn_extract.pack(side=tk.LEFT, padx=5)

        btn_export = ttk.Button(top, text='Export Links', command=self._export_links)
        btn_export.pack(side=tk.LEFT)

        # Middle: treeview of links
        columns = ('url', 'status', 'progress', 'size', 'elapsed')
        self.tree = ttk.Treeview(self, columns=columns, show='headings', height=15)
        self.tree.heading('url', text='URL')
        self.tree.heading('status', text='Status')
        self.tree.heading('progress', text='Progress')
        self.tree.heading('size', text='Size (MB)')
        self.tree.heading('elapsed', text='Elapsed (s)')
        self.tree.column('url', width=550)
        self.tree.column('status', width=100)
        self.tree.column('progress', width=100)
        self.tree.column('size', width=100, anchor=tk.E)
        self.tree.column('elapsed', width=100, anchor=tk.E)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10)

        # Progress bar
        bottom_top = ttk.Frame(self)
        bottom_top.pack(fill=tk.X, padx=10, pady=(5, 0))
        self.progress = ttk.Progressbar(bottom_top, mode='determinate')
        self.progress.pack(fill=tk.X, expand=True)

        # Controls
        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=10, pady=5)
        self.btn_start_download = ttk.Button(ctrl, text='Start Download', command=self._start_download)
        self.btn_start_download.pack(side=tk.LEFT)

        self.btn_pause = ttk.Button(ctrl, text='Pause', command=self._pause_download, state=tk.DISABLED)
        self.btn_pause.pack(side=tk.LEFT, padx=5)

        self.btn_resume = ttk.Button(ctrl, text='Resume', command=self._resume_download, state=tk.DISABLED)
        self.btn_resume.pack(side=tk.LEFT, padx=5)

        self.btn_cancel = ttk.Button(ctrl, text='Cancel', command=self._cancel_download, state=tk.DISABLED)
        self.btn_cancel.pack(side=tk.LEFT, padx=5)

        # Logs
        log_frame = ttk.LabelFrame(self, text='Logs')
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.txt_logs = tk.Text(log_frame, height=10)
        self.txt_logs.pack(fill=tk.BOTH, expand=True)
        self.logger = ThreadSafeLogger(self.txt_logs)

        self._refresh_ui_state()

    def _refresh_ui_state(self):
        downloading = self.download_thread is not None and self.download_thread.is_alive()
        if downloading:
            self.btn_start_download['state'] = tk.DISABLED
            self.btn_pause['state'] = tk.NORMAL if not self.pause_event.is_set() else tk.DISABLED
            self.btn_resume['state'] = tk.NORMAL if self.pause_event.is_set() else tk.DISABLED
            self.btn_cancel['state'] = tk.NORMAL
        else:
            self.btn_start_download['state'] = tk.NORMAL if self.links else tk.DISABLED
            self.btn_pause['state'] = tk.DISABLED
            self.btn_resume['state'] = tk.DISABLED
            self.btn_cancel['state'] = tk.DISABLED

    def _browse_file(self):
        path = filedialog.askopenfilename()
        if path:
            self.entry_source.delete(0, tk.END)
            self.entry_source.insert(0, path)

    def _start_extraction(self):
        src = self.entry_source.get().strip()
        if not src:
            messagebox.showwarning('Input required', 'Please provide a URL or a file path.')
            return

        def run():
            try:
                self.logger.log(f'Starting extraction for: {src}')
                links = self.extractor.extract(src)
                self.links = links
                self.queue_links = list(links)
                self._populate_tree()
                self.logger.log(f'Extraction done. {len(links)} links found.')
            except Exception as e:
                self.logger.log(f'Extraction error: {e}')
            finally:
                self.after(0, self._refresh_ui_state)

        threading.Thread(target=run, daemon=True).start()

    def _populate_tree(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for url in self.links:
            self.tree.insert('', tk.END, iid=url, values=(url, 'queued', '0%', '-', '-'))
        self.progress['value'] = 0
        self.progress['maximum'] = max(1, len(self.links))

    def _on_progress(self, url: str, status: str, info: Dict):
        # UI updates must happen in main thread via after()
        def update():
            if not self.tree.exists(url):
                return
            vals = list(self.tree.item(url, 'values'))
            # url, status, progress, size, elapsed
            vals[1] = status
            if status == 'downloading':
                vals[2] = info.get('progress', '...')
            if status in ('done', 'failed'):
                self.progress['value'] = self.progress['value'] + 1
                if status == 'done':
                    vals[2] = '100%'
                    if 'size_mb' in info and info['size_mb'] is not None:
                        vals[3] = f"{info['size_mb']:.2f}"
                else:
                    vals[2] = '0%'
                vals[4] = f"{info.get('elapsed', 0):.1f}"
            self.tree.item(url, values=vals)
        self.after(0, update)

    def _start_download(self):
        if not self.links:
            messagebox.showinfo('No links', 'Please extract links first.')
            return
        if self.download_thread and self.download_thread.is_alive():
            return
        self.stop_event.clear()
        self.pause_event.clear()
        self.download_thread = threading.Thread(target=self._run_downloads, daemon=True)
        self.download_thread.start()
        self._refresh_ui_state()

    def _run_downloads(self):
        self.logger.log('Starting downloads...')
        start_time = time.time()
        completed = 0
        total = len(self.queue_links)

        for res in self.downloader.download_many(
            self.queue_links,
            retry=3,
            on_progress=self._on_progress,
            on_log=self.logger.log,
        ):
            # cooperative pause/cancel
            while self.pause_event.is_set() and not self.stop_event.is_set():
                time.sleep(0.2)
            if self.stop_event.is_set():
                self.logger.log('Download canceled by user.')
                break
            completed += 1

        self.logger.log(f'Download session finished. {completed}/{total} processed in {time.time()-start_time:.1f}s')
        self.after(0, self._refresh_ui_state)

    def _pause_download(self):
        self.pause_event.set()
        self._refresh_ui_state()
        self.logger.log('Paused')

    def _resume_download(self):
        self.pause_event.clear()
        self._refresh_ui_state()
        self.logger.log('Resumed')

    def _cancel_download(self):
        self.stop_event.set()
        self._refresh_ui_state()
        self.logger.log('Cancel requested')

    def _export_links(self):
        if not self.links:
            messagebox.showinfo('No links', 'No links to export. Extract first.')
            return
        out_path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('CSV', '*.csv'), ('JSON', '*.json')])
        if not out_path:
            return
        try:
            self.extractor.export_links(self.links, out_path)
            self.logger.log(f'Links exported to {out_path}')
        except Exception as e:
            self.logger.log(f'Export error: {e}')


if __name__ == '__main__':
    app = App()
    app.mainloop()
