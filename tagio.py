"""Reading and writing tags for the formats MALIGNA Music Manager handles.

Fields used everywhere: title, artist, albumartist, album, year, genre, track, disc.
"""
import base64
import os
import re
from collections import Counter

from mutagen import File as MutagenFile
from mutagen.aiff import AIFF
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, TALB, TCON, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.wave import WAVE

AUDIO_EXTS = {
    ".mp3": "MP3", ".wav": "WAV", ".flac": "FLAC", ".aif": "AIFF", ".aiff": "AIFF",
    ".ogg": "OGG", ".oga": "OGG", ".opus": "OPUS", ".m4a": "M4A", ".mp4": "M4A",
}
FIELDS = ["title", "artist", "albumartist", "album", "year", "genre", "track", "disc"]

ID3_FRAMES = {"title": TIT2, "artist": TPE1, "albumartist": TPE2, "album": TALB,
              "year": TDRC, "genre": TCON, "track": TRCK, "disc": TPOS}
VORBIS_KEYS = {"title": "title", "artist": "artist", "albumartist": "albumartist", "album": "album",
               "year": "date", "genre": "genre", "track": "tracknumber", "disc": "discnumber"}
MP4_KEYS = {"title": "\xa9nam", "artist": "\xa9ART", "albumartist": "aART", "album": "\xa9alb",
            "year": "\xa9day", "genre": "\xa9gen", "track": "trkn", "disc": "disk"}

DEFAULT_PATTERN = "%albumartist% - %album% (%year%)"


def file_type(path):
    return AUDIO_EXTS.get(os.path.splitext(path)[1].lower())


def _open(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        return "id3", MP3(path)
    if ext == ".wav":
        return "id3", WAVE(path)
    if ext in (".aif", ".aiff"):
        return "id3", AIFF(path)
    if ext == ".flac":
        return "flac", FLAC(path)
    if ext in (".m4a", ".mp4"):
        return "mp4", MP4(path)
    f = MutagenFile(path)  # OggVorbis / OggOpus / OggFLAC
    if f is None:
        raise ValueError("Unsupported file")
    return "ogg", f


def _pair_to_str(v):
    try:
        n, total = v[0]
    except Exception:
        return ""
    if not n:
        return ""
    return f"{n}/{total}" if total else str(n)


def _read_fields(kind, f):
    out = {k: "" for k in FIELDS}
    tags = f.tags
    if tags is None:
        return out
    if kind == "id3":
        for field, cls in ID3_FRAMES.items():
            fr = tags.get(cls.__name__)
            if fr is not None and fr.text:
                out[field] = str(fr.text[0]).strip()
        if not out["year"]:
            fr = tags.get("TYER")
            if fr is not None and fr.text:
                out["year"] = str(fr.text[0])
    elif kind in ("flac", "ogg"):
        for field, key in VORBIS_KEYS.items():
            v = tags.get(key)
            if not v and field == "albumartist":
                v = tags.get("album artist")
            if not v and field == "year":
                v = tags.get("year")
            if v:
                out[field] = str(v[0]).strip()
    elif kind == "mp4":
        for field, key in MP4_KEYS.items():
            v = tags.get(key)
            if not v:
                continue
            out[field] = _pair_to_str(v) if field in ("track", "disc") else str(v[0]).strip()
    return out


def _has_art(kind, f):
    tags = f.tags
    if kind == "flac":
        return bool(f.pictures)
    if tags is None:
        return False
    if kind == "id3":
        return bool(tags.getall("APIC"))
    if kind == "ogg":
        return bool(tags.get("metadata_block_picture"))
    if kind == "mp4":
        return bool(tags.get("covr"))
    return False


def read_info(path):
    """Duration, bitrate and tags of one file. Never raises."""
    info = {"duration": None, "bitrate": None, "sample_rate": None, "channels": None, "has_art": False, **{k: "" for k in FIELDS}, "error": None}
    try:
        kind, f = _open(path)
        info["duration"] = float(getattr(f.info, "length", 0) or 0)
        br = getattr(f.info, "bitrate", 0) or 0
        info["bitrate"] = int(round(br / 1000)) if br else None
        info["sample_rate"] = getattr(f.info, "sample_rate", None)
        info["channels"] = getattr(f.info, "channels", None)
        info.update(_read_fields(kind, f))
        info["has_art"] = _has_art(kind, f)
    except Exception as e:  # unreadable / corrupt file
        info["error"] = str(e) or e.__class__.__name__
    return info


def read_art(path):
    """First embedded picture as bytes, or None."""
    try:
        kind, f = _open(path)
        if kind == "flac":
            return f.pictures[0].data if f.pictures else None
        tags = f.tags
        if tags is None:
            return None
        if kind == "id3":
            pics = tags.getall("APIC")
            front = [p for p in pics if p.type == 3]
            return (front or pics)[0].data if pics else None
        if kind == "ogg":
            v = tags.get("metadata_block_picture")
            return Picture(base64.b64decode(v[0])).data if v else None
        if kind == "mp4":
            v = tags.get("covr")
            return bytes(v[0]) if v else None
    except Exception:
        return None
    return None


def image_mime(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return "image/jpeg"


def _parse_pair(s):
    m = re.match(r"\s*(\d+)\s*(?:/\s*(\d+))?", s or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 0)


REMOVE_ART = object()


def write_tags(path, changes, art=None):
    """changes: field -> value ('' deletes the field). art: None (keep), bytes (set) or REMOVE_ART."""
    kind, f = _open(path)
    if f.tags is None:
        f.add_tags()
    tags = f.tags
    for field, value in changes.items():
        value = (value or "").strip()
        if kind == "id3":
            cls = ID3_FRAMES[field]
            tags.delall(cls.__name__)
            if field == "year":
                tags.delall("TYER")
            if value:
                tags.add(cls(encoding=3, text=[value]))
        elif kind in ("flac", "ogg"):
            key = VORBIS_KEYS[field]
            for k in [key] + (["album artist"] if field == "albumartist" else []) + (["year"] if field == "year" else []):
                if k in tags:
                    del tags[k]
            if value:
                tags[key] = [value]
        elif kind == "mp4":
            key = MP4_KEYS[field]
            if key in tags:
                del tags[key]
            if value:
                if field in ("track", "disc"):
                    pair = _parse_pair(value)
                    if pair:
                        tags[key] = [pair]
                else:
                    tags[key] = [value]

    if art is not None:
        data = None if art is REMOVE_ART else art
        mime = image_mime(data) if data else None
        if kind == "id3":
            tags.delall("APIC")
            if data:
                tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=data))
        elif kind == "flac":
            f.clear_pictures()
            if data:
                pic = Picture()
                pic.type, pic.mime, pic.data, pic.desc = 3, mime, data, "Cover"
                f.add_picture(pic)
        elif kind == "ogg":
            for k in ("metadata_block_picture", "coverart", "coverartmime"):
                if k in tags:
                    del tags[k]
            if data:
                pic = Picture()
                pic.type, pic.mime, pic.data, pic.desc = 3, mime, data, "Cover"
                tags["metadata_block_picture"] = [base64.b64encode(pic.write()).decode("ascii")]
        elif kind == "mp4":
            if "covr" in tags:
                del tags["covr"]
            if data:
                fmt = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
                tags["covr"] = [MP4Cover(data, imageformat=fmt)]

    if kind == "id3":
        f.save(v2_version=3)  # ID3v2.3 is read by the most players and DJ software
    else:
        f.save()


# ---------- folder naming ----------

_BAD = '<>"/\\|?*'
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_name(s):
    s = s.replace(":", " -")
    for ch in _BAD:
        s = s.replace(ch, "-" if ch in "/\\" else "")
    s = "".join(ch for ch in s if ord(ch) >= 32)
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    if s.upper() in _RESERVED:
        s += "_"
    return s[:150].rstrip(". ")


def year_of(s):
    m = re.search(r"(1[89]\d\d|20\d\d)", s or "")
    return m.group(1) if m else ""


def majority(values):
    vals = [v.strip() for v in values if v and v.strip()]
    if not vals:
        return ""
    return Counter(vals).most_common(1)[0][0]


def summarize(infos):
    """infos: list of read_info dicts for one album folder -> dict with albumartist, album, year, various."""
    aa = majority(i.get("albumartist", "") for i in infos)
    various = False
    if not aa:
        artists = {i["artist"].strip().lower() for i in infos if i.get("artist", "").strip()}
        if len(artists) > 1:
            aa, various = "Various Artists", True
        else:
            aa = majority(i.get("artist", "") for i in infos)
    elif aa.lower() in ("various artists", "various", "va"):
        various = True
    return {"albumartist": aa, "album": majority(i.get("album", "") for i in infos),
            "year": majority(year_of(i.get("year", "")) for i in infos), "various": various}


def build_name(summary, pattern=DEFAULT_PATTERN):
    vals = {"albumartist": summary.get("albumartist", ""), "artist": summary.get("albumartist", ""),
            "album": summary.get("album", ""), "year": summary.get("year", "")}
    out = pattern
    for k, v in vals.items():
        out = out.replace(f"%{k}%", v)
    out = re.sub(r"\(\s*\)|\[\s*\]", "", out)
    out = re.sub(r"\s+-\s*$|^\s*-\s+", "", out.strip())
    return safe_name(out)
