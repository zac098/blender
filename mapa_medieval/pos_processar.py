"""
Pos-processamento dos renders: reducao de ruido (OpenCV) e anotacoes do mapa (PIL).

Uso: python pos_processar.py <pasta_dos_renders> <pasta_saida>
Requer: opencv-python-headless, numpy, pillow
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

def denoise(path, strength):
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img.dtype == np.uint16:
        img = (img / 257.0).round().astype(np.uint8)
    if img.shape[2] == 4:
        img = img[:, :, :3]
    out = cv2.fastNlMeansDenoisingColored(img, None, strength, strength, 5, 17)
    # devolve um pouco de nitidez perdida no filtro
    blur = cv2.GaussianBlur(out, (0, 0), 1.2)
    out = cv2.addWeighted(out, 1.35, blur, -0.35, 0)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))

with open(os.path.join(src, "mapa_dados.json")) as f:
    data = json.load(f)

for shot, strength in (("hero", 5), ("street", 6), ("map", 4)):
    p = os.path.join(src, f"render_{shot}_final.png")
    if not os.path.exists(p):
        continue
    im = denoise(p, strength)
    names = {"hero": "panorama", "street": "vista_rua", "map": "mapa_topo"}
    if shot != "map":
        im.save(os.path.join(dst, f"{names[shot]}.png"))
        continue
    im.save(os.path.join(dst, "mapa_topo_limpo.png"))
    # ---- mapa anotado
    W, H = im.size
    cx, cy = data["map_center"]; scale = data["map_scale"]
    to_px = lambda x, y: ((x - cx) / scale * W + W / 2, H / 2 - (y - cy) / scale * H)
    d = ImageDraw.Draw(im, "RGBA")
    f_lbl = ImageFont.truetype(FONT, int(W * 0.022))
    f_title = ImageFont.truetype(FONT, int(W * 0.034))
    f_small = ImageFont.truetype(FONT, int(W * 0.016))
    acentos = {"Portao": "Portão", "Praca": "Praça"}
    abaixo = {"Ponte", "Igreja"}  # rotulos desenhados abaixo do ponto para nao colidir com vizinhos
    for name, x, y in data["labels"]:
        px, py = to_px(x, y)
        r = W * 0.005
        d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 236, 200, 255), outline=(20, 15, 10, 255), width=2)
        txt = " ".join(acentos.get(w, w) for w in name.split())
        below = name in abaixo
        d.text((px, py + r * 2.2) if below else (px, py - r * 2.2), txt, font=f_lbl, anchor="mt" if below else "ms",
               fill=(255, 244, 225, 255), stroke_width=max(2, W // 500), stroke_fill=(25, 18, 12, 230))
    # titulo
    d.rectangle((0, 0, W, H * 0.06), fill=(15, 12, 10, 150))
    d.text((W * 0.02, H * 0.03), "Cidade Murada de Inverno", font=f_title, anchor="lm", fill=(245, 236, 220, 255))
    # escala (50 m)
    bar = 50.0 / scale * W
    x0, y0 = W * 0.04, H * 0.95
    d.rectangle((x0 - 10, y0 - H * 0.035, x0 + bar + 10, y0 + H * 0.015), fill=(15, 12, 10, 150))
    for i in range(5):
        d.rectangle((x0 + bar * i / 5, y0 - 6, x0 + bar * (i + 1) / 5, y0 + 6),
                    fill=(240, 235, 225, 255) if i % 2 == 0 else (30, 25, 20, 255))
    d.text((x0 + bar / 2, y0 - 10), "50 m", font=f_small, anchor="ms", fill=(245, 236, 220, 255))
    # rosa dos ventos simples
    nx, ny, s = W * 0.93, H * 0.14, W * 0.035
    d.ellipse((nx - s * 1.3, ny - s * 1.3, nx + s * 1.3, ny + s * 1.3), fill=(15, 12, 10, 150))
    d.polygon([(nx, ny - s), (nx - s * 0.35, ny + s * 0.5), (nx, ny + s * 0.2)], fill=(200, 40, 35, 255))
    d.polygon([(nx, ny - s), (nx + s * 0.35, ny + s * 0.5), (nx, ny + s * 0.2)], fill=(140, 25, 22, 255))
    d.text((nx, ny - s * 1.05), "N", font=f_small, anchor="ms", fill=(245, 236, 220, 255))
    im.save(os.path.join(dst, "mapa_topo.png"))
print("pronto")
