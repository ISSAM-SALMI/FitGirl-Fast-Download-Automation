import os
import sys
import time
import csv
from typing import Callable, Dict, List, Optional, Tuple

# Nous allons réutiliser les fonctions de download_files.py sans en changer la logique.
# Pour garantir la compatibilité, on importera dynamiquement le module et on invoquera
# les fonctions publiques existantes comme des opérations atomiques.

import importlib.util

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_SCRIPT = os.path.join(PROJECT_ROOT, 'download_files.py')


class DownloadResult:
    def __init__(self, url: str, success: bool, filename: Optional[str], error: Optional[str] = None, elapsed: float = 0.0, size_mb: Optional[float] = None):
        self.url = url
        self.success = success
        self.filename = filename
        self.error = error
        self.elapsed = elapsed
        self.size_mb = size_mb


class Downloader:
    """
    Wrapper autour des fonctions existantes dans download_files.py sans modifier leur logique.

    Méthodes publiques:
      - download(link) -> DownloadResult
      - download_many(links, callbacks) -> generator de DownloadResult

    callbacks (optionnels):
      - on_progress(url, status, info_dict)
      - on_log(message)
    """

    def __init__(self) -> None:
        self._module = self._load_module()
        # détecter les fonctions nécessaires
        self._download_file_simple = getattr(self._module, 'download_file_simple')
        self._get_file_size = getattr(self._module, 'get_file_size')
        self._check_download_directory = getattr(self._module, 'check_download_directory')

    def _load_module(self):
        spec = importlib.util.spec_from_file_location('download_files_module', DOWNLOAD_SCRIPT)
        if spec is None or spec.loader is None:
            raise ImportError(f"Impossible de charger: {DOWNLOAD_SCRIPT}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def download(self, link: str, on_log: Optional[Callable[[str], None]] = None) -> DownloadResult:
        start = time.time()
        try:
            if on_log:
                on_log(f"Starting download: {link}")
            success, filename = self._download_file_simple(link)
            elapsed = time.time() - start
            if success:
                size_mb = None
                try:
                    download_dir = self._check_download_directory()
                    if filename:
                        size_mb = float(self._get_file_size(download_dir, filename))
                except Exception:
                    size_mb = None
                if on_log:
                    size_txt = f" ({size_mb:.2f} MB)" if size_mb is not None else ""
                    on_log(f"SUCCESS {link} -> {filename}{size_txt} in {elapsed:.1f}s")
                return DownloadResult(link, True, filename, None, elapsed, size_mb)
            else:
                if on_log:
                    on_log(f"FAILED {link} in {elapsed:.1f}s")
                return DownloadResult(link, False, filename, "Download failed", elapsed)
        except Exception as e:
            elapsed = time.time() - start
            if on_log:
                on_log(f"ERROR {link}: {e}")
            return DownloadResult(link, False, None, str(e), elapsed)

    def download_many(self, links: List[str], retry: int = 0, on_progress: Optional[Callable[[str, str, Dict], None]] = None, on_log: Optional[Callable[[str], None]] = None):
        """
        Télécharge une séquence de liens. Génère un DownloadResult par lien.
        - retry: nombre de tentatives supplémentaires en cas d'échec
        - on_progress(url, status, info): callback pour état ('queued'|'downloading'|'done'|'failed')
        - on_log(msg): messages texte bruts
        """
        if on_log:
            on_log(f"Queue size: {len(links)}")
        for url in links:
            if on_progress:
                on_progress(url, 'downloading', {'attempt': 1})
            res = self.download(url, on_log=on_log)
            attempt = 1
            while not res.success and attempt <= retry:
                attempt += 1
                if on_log:
                    on_log(f"Retry {attempt-1}/{retry} for {url}")
                if on_progress:
                    on_progress(url, 'downloading', {'attempt': attempt})
                res = self.download(url, on_log=on_log)
            if res.success:
                if on_progress:
                    info = {'elapsed': res.elapsed, 'filename': res.filename}
                    if res.size_mb is not None:
                        info['size_mb'] = res.size_mb
                    on_progress(url, 'done', info)
            else:
                if on_progress:
                    on_progress(url, 'failed', {'elapsed': res.elapsed, 'error': res.error})
            yield res
