from PIL import Image, ImageDraw, ImageFilter
S = 1024
pad = 56
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

# background plate
plate = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(plate)
d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=210, fill=(8, 10, 18, 255))
# subtle top sheen
sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ds = ImageDraw.Draw(sheen)
ds.ellipse([pad, pad - 320, S - pad, 520], fill=(90, 120, 220, 40))
sheen = sheen.filter(ImageFilter.GaussianBlur(90))
plate.alpha_composite(sheen)

# keys layer
keys = Image.new("RGBA", (S, S), (0, 0, 0, 0))
dk = ImageDraw.Draw(keys)

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

c1, c2, c3 = (0, 229, 255), (122, 92, 255), (255, 45, 154)
def grad(t):
    return lerp(c1, c2, t * 2) if t < 0.5 else lerp(c2, c3, (t - 0.5) * 2)

left, right = 170, 854
cols = 5
gap = 26
kw = (right - left - gap * (cols - 1)) / cols
kh = 92
top = 330
rows = [
    [1, 1, 1, 1, 1],
    [1, 1, 1, 1, 1],
    [1.25, 1.25, 2.1, 1.25, 1.25],
]
for ri, row in enumerate(rows):
    x = left
    for ci, wmult in enumerate(row):
        w = kw * (wmult / 1.25) if ri == 2 else kw
        if ri == 2:
            w = (right - left - gap * (len(row) - 1)) * (wmult / sum(row))
        t = (x + w / 2 - left) / (right - left)
        col = grad(max(0.0, min(1.0, t)))
        y = top + ri * (kh + gap)
        dk.rounded_rectangle([x, y, x + w, y + kh], radius=22, fill=col + (255,))
        x += w + gap

# glow behind keys
glow = keys.filter(ImageFilter.GaussianBlur(46))
glow2 = keys.filter(ImageFilter.GaussianBlur(110))

out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
out.alpha_composite(plate)
# clip glow inside the plate by using plate alpha mask later
tmp = Image.new("RGBA", (S, S), (0, 0, 0, 0))
tmp.alpha_composite(glow2)
tmp.alpha_composite(glow2)
tmp.alpha_composite(glow)
tmp.alpha_composite(keys)

# mask everything to plate rounded rect
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([pad, pad, S - pad, S - pad], radius=210, fill=255)
out.alpha_composite(Image.composite(tmp, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))

# rim light
rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(rim).rounded_rectangle([pad + 3, pad + 3, S - pad - 3, S - pad - 3], radius=206, outline=(255, 255, 255, 34), width=6)
out.alpha_composite(rim)

out.save("icon_1024.png")
sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
out.resize((256, 256), Image.LANCZOS).save("icon.ico", format="ICO", sizes=sizes)
print("icon.ico written")
