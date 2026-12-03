import re
from pathlib import Path

p = Path("website/palette.css")
css = p.read_text(encoding="utf-8")
css = re.sub(r"font-size:\s*([\d.]+)px",
             lambda m: f"font-size: {max(float(m.group(1)), 12) / 16:g}rem", css)
p.write_text(css, encoding="utf-8")