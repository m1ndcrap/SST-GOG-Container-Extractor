# SST GOG Container Extractor

## What it Does
In Sega Superstars Tennis, the `.gog` container primarily houses textures/models used in the game. This tool allows the user to open `.gog` container files from their Sega Superstars Tennis directory and extract (so far) all DDS textures into a folder of their choice. Supports batch extraction from multiple `.gog` files into a single output folder.

## How to Use
1. Download the latest release from the releases tab and run the program
2. Click "+ ADD FILES" to select one or more `.gog` files from the game's resource folder/container
2. Click "BROWSE" to choose where textures should be saved
3. Click "EXTRACT ALL TEXTURES"
4. Watch the log; extracted files are named `<stem>_texture_000.dds`, `001.dds`, etc.

## How to Build
1. Clone the main branch
2. Install Python 3.8+ from https://python.org  
3. Run `build_exe_windows.bat`
4. Wait until the .exe appears in a new `dist\` folder

## How to Run Directly with Python
```
python gog_extractor.py
```

## Output naming
Each texture file is named after its source `.gog` file plus a padded index:

```
TENNIS_CHARS.gog  →  TENNIS_CHARS_texture_000.dds
                      TENNIS_CHARS_texture_001.dds
                      ...
```

Multiple `.gog` files can safely be extracted into the same folder without conflicts.
