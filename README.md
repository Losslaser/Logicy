# Logicy

A beginner-friendly logic circuit sandbox written in Python.

## Features
- 5 save spots, dark and light mode, Engineering or Casual gate looks
- Logic gates, buttons, switches, levers, LEDs and a display
- Code and block-based microcontrollers
- Beginner Mode (follow the arrows) and Engineer Mode (close the loop)

## Execution on Linux
To execute logicy on linux, you need to run the source code over python in the console. Go into the fodler where the source code is located. Run: "python main.py"
[Download Python](https://www.python.org/downloads/)
[Sourcecode](main.py)

## Controls
Pick a part and click the canvas. Click an output dot, then an input dot.
Right-click deletes. Double-click a microcontroller to program it.

## Modding
Put `.py` files in a `mods` folder next to the program. Example:

```python
MODIFIES_SAVES = False

def register(api):
    themes = api["themes"]
    themes["matrix"] = dict(themes["dark"], accent="#00aa44", fg="#66ff99")
```

Then pick the theme in Settings. Mods are full Python programs, so only
load mods you trust. Saves are copied to `backups` before mods load.

## License
Source-available under the [Logicy License](LICENSE.txt). This is not an
open source license: you may make mods, but not change the source code.
