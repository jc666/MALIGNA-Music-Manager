"""Converting tracks to MP3 320 kbps with ffmpeg, keeping tags and cover art."""
import os
import shutil
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, Signal

import tagio


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def unique_path(dest):
    if not os.path.exists(dest):
        return dest
    base, ext = os.path.splitext(dest)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


NEW_FOLDER_SUFFIX = " [mp3]"


def output_folder(src_folder):
    """Album -> sibling folder "Album [mp3]" in the same parent folder."""
    src_folder = os.path.normpath(src_folder)
    name = os.path.basename(src_folder)
    if not name:  # a drive root has no parent folder
        return os.path.join(src_folder, NEW_FOLDER_SUFFIX.strip())
    return os.path.join(os.path.dirname(src_folder), name + NEW_FOLDER_SUFFIX)


def plan(paths, existing="both", to_new_folder=False):
    """-> list of (src, dst or None, note). existing: 'both' | 'skip' | 'overwrite'."""
    out, taken = [], set()
    for src in paths:
        stem = os.path.splitext(os.path.basename(src))[0]
        folder = output_folder(os.path.dirname(src)) if to_new_folder else os.path.dirname(src)
        dst = os.path.join(folder, stem + ".mp3")
        if os.path.exists(dst) or os.path.normcase(dst) in taken:
            if existing == "skip":
                out.append((src, None, "MP3 already exists"))
                continue
            if existing == "both":
                base, n = os.path.splitext(dst)[0], 2
                while os.path.exists(f"{base} ({n}).mp3") or os.path.normcase(f"{base} ({n}).mp3") in taken:
                    n += 1
                dst = f"{base} ({n}).mp3"
        taken.add(os.path.normcase(dst))
        out.append((src, dst, ""))
    return out


class Converter(QObject):
    progress = Signal(int, str)        # index of the file starting, its name
    finished = Signal(list, bool)      # results [(src, dst, error or "")], cancelled?

    def __init__(self, jobs, bitrate="320k"):
        super().__init__()
        self.jobs = jobs
        self.bitrate = bitrate
        self.cancelled = False
        self._proc = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self):
        self.cancelled = True
        p = self._proc
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass

    def _run(self):
        exe = ffmpeg_exe()
        results = []
        for k, (src, dst) in enumerate(self.jobs):
            if self.cancelled:
                break
            self.progress.emit(k, os.path.basename(src))
            if not exe:
                results.append((src, dst, "ffmpeg wasn't found"))
                continue
            results.append((src, dst, self._convert(exe, src, dst)))
        self.finished.emit(results, self.cancelled)

    def _convert(self, exe, src, dst):
        info = tagio.read_info(src)
        folder = os.path.dirname(dst)
        tmp = os.path.join(folder, "." + os.path.splitext(os.path.basename(dst))[0] + ".converting.mp3")
        cmd = [exe, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", src,
               "-map", "0:a:0", "-map_metadata", "-1", "-vn", "-c:a", "libmp3lame", "-b:a", self.bitrate]
        sr = info.get("sample_rate") or 0
        if sr > 48000:  # MP3 tops out at 48 kHz
            cmd += ["-ar", "44100" if sr % 44100 == 0 else "48000"]
        if (info.get("channels") or 2) > 2:
            cmd += ["-ac", "2"]
        cmd += ["-id3v2_version", "3", tmp]
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=flags)
            _, err = self._proc.communicate()
            code = self._proc.returncode
        except Exception as e:
            return str(e)
        finally:
            self._proc = None
        if self.cancelled or code != 0:
            try:
                os.remove(tmp)
            except OSError:
                pass
            if self.cancelled:
                return "cancelled"
            msg = (err or b"").decode("utf-8", "replace").strip().splitlines()
            return msg[-1] if msg else f"ffmpeg exited with code {code}"
        try:  # carry tags and cover art over
            changes = {f: info[f] for f in tagio.FIELDS if info.get(f)}
            art = tagio.read_art(src)
            if changes or art:
                tagio.write_tags(tmp, changes, art)
        except Exception:
            pass  # the audio is fine even if tags couldn't be copied
        try:
            os.replace(tmp, dst)
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return str(e)
        return ""
