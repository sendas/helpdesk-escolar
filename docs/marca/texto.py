"""Texto → caminho SVG com a Fredoka 600 (woff2), sem kerning: uso  texto.py FONTE TEXTO X_INICIO BASELINE ALTURA_MAIUSCULA"""
import sys
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

def caminho(fonte, texto, x0, base, cap, track=0.0):
    f = TTFont(fonte)
    cmap = f.getBestCmap(); gs = f.getGlyphSet(); hmtx = f["hmtx"]
    capu = getattr(f["OS/2"], "sCapHeight", 0) or 700
    k = cap / capu
    pen = SVGPathPen(gs)
    x = x0
    kern = {}
    for i, ch in enumerate(texto):
        g = cmap[ord(ch)]
        tp = TransformPen(pen, (k, 0, 0, -k, x, base))
        gs[g].draw(tp)
        x += hmtx[g][0] * k + track
    return pen.getCommands(), x

if __name__ == "__main__":
    d, fim = caminho(sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]) if len(sys.argv) > 6 else 0.0)
    print(d); print(fim, file=sys.stderr)
