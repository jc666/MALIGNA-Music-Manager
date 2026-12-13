<p align="center">
  <img src="icon.png" width="180" alt="MALIGNA Music Manager">
</p>

<h1 align="center">MALIGNA Music Manager</h1>

<p align="center">Browse, preview, sort, tag, rename and convert your music, all in one window.</p>

---

## Features

- **File Explorer-style browser**: folder tree on the left, tracks on the right
- **Sort** by name, length, type, size, bitrate, artist or album
- **Filter** by file type (WAV, MP3, FLAC, AIFF, M4A, OGG, OPUS) and **search** by name, artist or album
- **Built-in player** to preview tracks without leaving the app
- **Tick tracks** to move, copy, convert, tag or delete them in one go
- **Drag and drop** between the app's folders, to Windows folders and the desktop, and from Windows into the app
- **Tag editor** for one track or a whole album: title, album, album artist, artist, year, genre, disc, track numbers and cover art
- **Cover art search** on MusicBrainz / Cover Art Archive
- **Rename folders from their tags**: `((O)) (2015)` becomes `Artist - Album (2015)`
- **Convert to MP3 320** from WAV, FLAC, AIFF and more, with tags and cover art carried over
- **Undo** (Ctrl+Z) for moves and folder renames
- **Dark and light themes**

Supported formats: MP3, WAV, FLAC, AIFF, OGG, OPUS, M4A.

## Download

Get **MALIGNA Music Manager.exe** from the **Actions** tab: open the latest **Build Windows exe** run and download **MALIGNA-Music-Manager-exe** under **Artifacts**. It's a single file, no installation needed.

If Windows says *"Windows protected your PC"*, click **More info** › **Run anyway**.

## Getting started

1. Open **MALIGNA Music Manager.exe**.
2. Click a folder on the left. Its tracks appear on the right.
   - The arrow keys move through the folder tree and open each folder as you go.
   - Folders only show an arrow when they have subfolders.
3. The app remembers the last folder, the theme, the volume and the window size.

## Browsing and sorting

- Click a column header to sort by it. Click again to reverse the order.
- **Filter by type** (bottom left) shows only one kind of file. **All** shows everything.
- **Search this folder** (top right) finds tracks by file name, title, artist or album.
- Type a path in the address bar and press Enter to jump to it.
- Back, Up and Refresh are next to the address bar.

## Previewing

- Click the round button next to a track, double-click the track, or press **Space**.
- The player at the bottom has play/pause, previous/next, a progress bar (click anywhere to jump) and volume.
- **Ctrl+Left / Ctrl+Right** jump 10 seconds.

## Ticking tracks

- Tick the box next to each track, or tick **All** above the list.
- **Ctrl+Space** ticks the highlighted rows.
- Buttons and right-click options act on the ticked tracks. If nothing is ticked, they act on the highlighted rows.

## Moving and copying

- **Move to new folder…** creates a folder and moves the tracks into it. The name is filled in from the tags (`Artist - Album (Year)`), and you can change it.
- Right-click › **Move to…** or **Copy to…** to pick any folder.
- If a file with the same name is already there: **Keep both**, **Replace** or **Skip those**.

## Drag and drop

- Drag ticked tracks onto a folder on the left to move them there.
- Drag tracks onto a Windows folder or the desktop: same drive **moves**, another drive **copies**, like Explorer.
- Drag files or whole folders from Windows onto the track list (they go into the open folder) or onto a folder on the left.
- Hold **Ctrl** when you drop to copy, or **Shift** to move.
- Dragging into Ableton or a browser always copies.
- The bar at the bottom says *Move to…* or *Copy to…* before you let go.

## Deleting

- **Delete** (or the Del key) sends tracks to the Recycle Bin.
- To delete a folder: right-click it on the left › **Delete folder…**, or select it and press Del. You see what's inside before confirming. It also goes to the Recycle Bin.

## Convert to MP3

**Convert to MP3…** (Ctrl+E) turns WAV, FLAC, AIFF, M4A, OGG and OPUS files into **MP3 320 kbps**. MP3s are skipped.

- Tags and cover art are copied to the new MP3s.
- *If an MP3 with the same name exists*: **Keep both**, **Skip that file** or **Overwrite it**.
- **Convert and save to new folder in parent folder**: the MP3s go to a new folder next to the original, named `<folder> [mp3]`.
- **Delete original file after converting**: only files that converted successfully are sent to the Recycle Bin.
- Files above 48 kHz come out at 48 kHz (the MP3 maximum). Surround files are mixed down to stereo.

## Editing tags

**Edit tags…** (Ctrl+T) opens the tag editor for the ticked tracks.

- **Title**: editable for one track. With several tracks it's greyed out; edit each title in the list at the bottom.
- **Album, Album Artist, Artist, Year, Genre, Disc #**.
- Fields that differ between tracks show `<multiple values>` and stay as they are unless you type something.
- Clearing a field removes that tag from every track.
- **Auto-number** numbers the tracks 1, 2, 3… in the order shown.
- **Titles from filenames** turns `03 - Wire Saint.mp3` into the title *Wire Saint*.
- **Rename folder after saving** renames the folder from the tags as soon as you save.
- WAV files get a warning: their tags are saved, but some players, older Serato and some CDJs don't read WAV tags.

**Cover art**

- Drop an image on the art box, paste one with Ctrl+V, or click **Browse…**.
- **Search MusicBrainz** looks up the album and shows the covers it finds. Double-click one, or select it and click **Use this cover**.
- **Remove art** removes the cover from the tracks.
- **Embed in files** saves the cover inside each track. **Save cover.jpg in folder** also saves it as `cover.jpg` (off by default).

## Renaming folders from tags

Right-click a folder on the left:

- **Rename from tags…** renames that folder.
- **Rename subfolders from tags…** renames every album folder inside it at once.

You see every change before it happens:

- The pattern is `%albumartist% - %album% (%year%)`. You can edit it; it goes back to the default next time.
- Double-click a new name to change it by hand.
- Each folder shows its status: *Ready*, *Various Artists*, *No tags*, *Name exists* or *Already named*.
- **Edit tags of selected…** fixes a folder's tags without leaving the window.
- **Look up on MusicBrainz** suggests a name for folders without tags. Suggestions start unticked, so you check them first.

## Other folder options

Right-click a folder on the left: **New folder…**, **Rename…**, **Edit tags of all tracks…**, **Show in Explorer**, **Delete folder…**

## Undo and theme

- **Ctrl+Z** (Edit › Undo) undoes the last move or folder rename. Deleted files are in the Recycle Bin.
- **Edit › Theme › Dark / Light** changes the look right away.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| Space | Play / pause the highlighted track |
| Enter / double-click | Play the highlighted track |
| Ctrl+Left / Ctrl+Right | Jump 10 seconds |
| Ctrl+Space | Tick the highlighted rows |
| Ctrl+T | Edit tags |
| Ctrl+E | Convert to MP3 320 |
| Ctrl+Shift+N | Move to new folder |
| Ctrl+M | Move to… |
| Delete | Send to Recycle Bin (tracks, or the selected folder in the tree) |
| Ctrl+Z | Undo the last move or rename |
| Ctrl+F | Search |
| Ctrl+O | Open folder |
| Backspace / Alt+Left | Back |
| Alt+Up | Up one folder |
| F5 | Refresh (also picks up folders changed outside the app) |

## Building the .exe

- **GitHub**: every upload to this repository builds the .exe automatically (Actions tab › latest run › Artifacts).
- **On your PC**: double-click `Build exe.bat`. It installs Python if needed and builds `MALIGNA Music Manager.exe` in the same folder (about 5 minutes the first time).
- **Without building**: double-click `Run without building.bat`.

---

<p align="center">vibe coded by jc<br><a href="http://maligna.net">maligna.net</a></p>
