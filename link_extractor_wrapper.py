import os
import re
import sys
import time
import tempfile
import subprocess
import shutil
import csv
from typing import List, Optional

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
EXTRACT_SCRIPT = os.path.join(PROJECT_ROOT, 'extract_links.py')
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')
CSV_PATH = os.path.join(DATA_DIR, 'extracted_links.csv')


class LinkExtractor:
    """
    Wrapper autour du script extract_links.py sans modifier sa logique interne.

    - extract(url_or_path) -> list[str]
      • Si url_or_path est une URL (http/https), exécute un script temporaire
        basé sur extract_links.py avec l'URL injectée, puis lit le CSV produit.
      • Si url_or_path est un chemin de fichier local, lit le contenu et extrait
        les URLs par regex (adaptateur minimal, sans toucher au script existant).
    """

    URL_PATTERN = re.compile(r'(https?://[^\s]+|magnet:\?[^\s]+|ftp://[^\s]+)')

    def __init__(self, work_dir: Optional[str] = None) -> None:
        self.project_root = PROJECT_ROOT
        self.data_dir = DATA_DIR
        self.csv_path = CSV_PATH
        if work_dir:
            self.project_root = work_dir
            self.data_dir = os.path.join(work_dir, 'data')
            self.csv_path = os.path.join(self.data_dir, 'extracted_links.csv')
        os.makedirs(self.data_dir, exist_ok=True)

    def _run_extract_script_with_url(self, url: str, timeout: int = 120) -> None:
        """Crée une copie temporaire du script avec l'URL injectée et l'exécute."""
        if not os.path.exists(EXTRACT_SCRIPT):
            raise FileNotFoundError(f"Script d'extraction introuvable: {EXTRACT_SCRIPT}")

        with open(EXTRACT_SCRIPT, 'r', encoding='utf-8') as f:
            content = f.read()

        # Remplacer uniquement la ligne driver.get("...") sans changer la logique
        # On cherche un pattern comme: driver.get("<quelque chose>")
        new_content = re.sub(
            r'driver\.get\(\".*?\"\)',
            f'driver.get("{url}")',
            content,
            count=1,
            flags=re.DOTALL
        )

        # Écrire un fichier temporaire dans le même dossier pour conserver les chemins relatifs
        temp_script = os.path.join(self.project_root, f"_temp_extract_{int(time.time())}.py")
        with open(temp_script, 'w', encoding='utf-8') as f:
            f.write(new_content)

        try:
            # Exécuter le script temporaire
            proc = subprocess.run(
                [sys.executable, temp_script],
                cwd=self.project_root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Echec extraction (code {proc.returncode})\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
                )
        finally:
            # Nettoyer le fichier temporaire
            try:
                os.remove(temp_script)
            except Exception:
                pass

    def _read_links_from_csv(self) -> List[str]:
        links: List[str] = []
        if not os.path.exists(self.csv_path):
            return links
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader, None)
            for row in reader:
                if row and row[0].strip():
                    links.append(row[0].strip())
        return links

    def _extract_from_file(self, path: str) -> List[str]:
        # Adaptateur minimal: extraire des URLs via regex depuis un fichier local
        links: List[str] = []
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            text = f.read()
        for match in self.URL_PATTERN.findall(text):
            link = match.strip()
            if link and link not in links:
                links.append(link)
        # Sauvegarder aussi dans le CSV pour uniformiser le flux
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(['Link'])
            for link in links:
                writer.writerow([link])
        return links

    def extract(self, url_or_path: str, timeout: int = 180) -> List[str]:
        """
        Extrait et retourne la liste des liens.
        - URL: exécute le script d'origine (copie temporaire avec URL injectée)
        - Chemin de fichier: extraction par regex (adaptateur)
        """
        if url_or_path.startswith('http://') or url_or_path.startswith('https://'):
            self._run_extract_script_with_url(url_or_path, timeout=timeout)
            return self._read_links_from_csv()
        if os.path.isfile(url_or_path):
            return self._extract_from_file(url_or_path)
        raise ValueError("L'entrée doit être une URL (http/https) ou un chemin de fichier existant.")

    def export_links(self, links: List[str], out_path: str) -> None:
        os.makedirs(os.path.dirname(out_path) or '.', exist_ok=True)
        if out_path.lower().endswith('.json'):
            import json
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(links, f, ensure_ascii=False, indent=2)
        else:
            with open(out_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['Link'])
                for link in links:
                    writer.writerow([link])
