# -*- coding: utf-8 -*-
"""Genera los íconos de la app (PNG) y el manifiesto en web/."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

WEB = Path(__file__).resolve().parent / "web"
AZUL = (0, 77, 255)


def fuente(tam):
    for nombre in ["RobotoCondensed-Bold.ttf", "Roboto Condensed Bold.ttf", "RobotoCondensed-VariableFont_wght.ttf", "arialbd.ttf", "arial.ttf"]:
        for carpeta in [Path("C:/Windows/Fonts"), Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]:
            p = carpeta / nombre
            if p.exists():
                try:
                    f = ImageFont.truetype(str(p), tam)
                    try:
                        f.set_variation_by_name("Bold")
                    except Exception:
                        pass
                    return f
                except Exception:
                    pass
    return ImageFont.load_default()


def icono(tam, nombre, radio=None):
    im = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = radio if radio is not None else int(tam * 0.22)
    d.rounded_rectangle([0, 0, tam - 1, tam - 1], radius=r, fill=AZUL)
    # termómetro: tubo + bulbo, blanco
    cx = int(tam * 0.36)
    top, bot = int(tam * 0.2), int(tam * 0.6)
    w = int(tam * 0.09)
    d.rounded_rectangle([cx - w, top, cx + w, bot], radius=w, fill=(255, 255, 255))
    d.ellipse([cx - int(tam * 0.15), bot - int(tam * 0.07), cx + int(tam * 0.15), bot + int(tam * 0.23)], fill=(255, 255, 255))
    d.rounded_rectangle([cx - int(w * 0.45), int(tam * 0.36), cx + int(w * 0.45), bot], radius=int(w * 0.45), fill=AZUL)
    d.ellipse([cx - int(tam * 0.09), bot - int(tam * 0.01), cx + int(tam * 0.09), bot + int(tam * 0.17)], fill=AZUL)
    # texto CBA
    f = fuente(int(tam * 0.26))
    txt = "CBA"
    bb = d.textbbox((0, 0), txt, font=f)
    tw = bb[2] - bb[0]
    d.text((int(tam * 0.56) - 0, int(tam * 0.5) - (bb[3] - bb[1]) / 2 - bb[1]), txt, font=f, fill=(255, 255, 255))
    im.save(WEB / nombre)


if __name__ == "__main__":
    icono(192, "icono-192.png")
    icono(512, "icono-512.png")
    icono(180, "apple-touch-icon.png", radio=0)
    icono(512, "icono-maskable.png", radio=0)
    (WEB / "manifest.webmanifest").write_text(json.dumps({
        "name": "Termómetro político Córdoba",
        "short_name": "Termómetro Cba",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": "#F2F2F2",
        "theme_color": "#004DFF",
        "lang": "es",
        "icons": [
            {"src": "icono-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icono-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "icono-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}
        ]
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("íconos y manifiesto listos")
