"""Gera a marca Eça Ajuda na família Eça (TIC, Apps, Joga, Avalia): ícone 200x200, cartão 64x64 e versão com nome."""
import math, re, sys
sys.path.insert(0, ".")
from texto import caminho

LOGOS = sys.argv[3] if len(sys.argv) > 3 else "../tic-techpro/public/logos"   # a família Eça vive no repositório tic-techpro
FREDOKA = sys.argv[1]
OUT = sys.argv[2]
NAVY, CREME = "#1b1b3a", "#fff8ec"
LARANJA, LARANJA_TXT = "#f28c28", "#c2570c"
ST = f'stroke="{NAVY}" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"'

tic = open(f"{LOGOS}/eca-tic.svg").read()
cedilha = re.search(r'<path d="(M101\.47[^"]*)"', tic).group(1)          # o «ç» da família (o mesmo do Eça TIC)
eca = re.search(r'<path d="(M221\.636[^"]*)" fill="#1b1b3a"', open(f"{LOGOS}/eca-apps-nome.svg").read()).group(1)  # «Eça»

cx, cy = 100, 106
R_IN, R_OUT = 31, 70                           # boia: anel entre estes raios, centrado no «ç»
r = (R_IN + R_OUT) / 2
w = R_OUT - R_IN
circ = 2 * math.pi * r
banda = circ / 8

def arco(raio, a0, a1):
    x0, y0 = cx + raio * math.cos(math.radians(a0)), cy + raio * math.sin(math.radians(a0))
    x1, y1 = cx + raio * math.cos(math.radians(a1)), cy + raio * math.sin(math.radians(a1))
    return f"M{x0:.1f} {y0:.1f}A{raio} {raio} 0 0 1 {x1:.1f} {y1:.1f}"

arte = "".join([
    # boia: anel branco com quatro bandas laranja (norte, sul, este, oeste) e contornos
    f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ffffff" stroke-width="{w}"/>',
    f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LARANJA}" stroke-width="{w}" stroke-dasharray="{banda:.2f} {banda:.2f}" stroke-dashoffset="{banda/2:.2f}"/>',
    f'<circle cx="{cx}" cy="{cy}" r="{R_IN}" fill="{LARANJA}" {ST}/>',
    f'<circle cx="{cx}" cy="{cy}" r="{R_OUT}" fill="none" {ST}/>',
    # a corda: um laço sobre cada banda branca, por fora do anel
    "".join(f'<path d="{arco(R_OUT + 1, a - 14, a + 14)}" fill="none" stroke="{NAVY}" stroke-width="9" stroke-linecap="round"/>'
            f'<path d="{arco(R_OUT + 1, a - 14, a + 14)}" fill="none" stroke="#ffd23f" stroke-width="3" stroke-linecap="round"/>'
            for a in (45, 135, 225, 315)),
    # o «ç», branco com contorno, ao centro
    f'<path d="{cedilha}" fill="#ffffff" stroke="{NAVY}" stroke-width="4.4" stroke-linejoin="round" paint-order="stroke" transform="translate({cx} {cy}) scale(.92) translate(-100 -106)"/>',
    # confettis da família: estrela amarela, ponto verde, triângulo roxo, quadrado azul
    f'<path {ST} d="M100 4l7 14 16 2-12 11 3 16-14-8-14 8 3-16-12-11 16-2z" fill="#ffd23f" transform="translate(62 -2)"/>',
    f'<circle {ST} cx="24" cy="40" r="12" fill="#3ddc97"/>',
    f'<path {ST} d="M10 156l26 6-18 20z" fill="#7c4dff"/>',
    f'<rect {ST} x="168" y="152" width="24" height="24" rx="7" fill="#1fa2ff" transform="rotate(12 180 164)"/>',
])

def escrever(nome, svg):
    open(f"{OUT}/{nome}", "w").write(svg)

escrever("eca-ajuda.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><title>Eça Ajuda</title>{arte}</svg>')
escrever("eca-ajuda-icone.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Eça Ajuda</title>'
         f'<rect x="1.5" y="1.5" width="61" height="61" rx="14" fill="{CREME}" stroke="{NAVY}" stroke-width="3"/>'
         f'<g transform="translate(5 5) scale(.27)">{arte}</g></svg>')
ajuda, fim = caminho(FREDOKA, "Ajuda", 218, 166, 35, 3.8)
largura = max(416, round(fim + 34))
escrever("eca-ajuda-nome.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} 200"><title>Eça Ajuda</title>'
         f'<rect x="2.5" y="2.5" width="{largura-5}" height="195" rx="30" fill="{CREME}" stroke="{NAVY}" stroke-width="5"/>'
         f'<g transform="translate(6 6) scale(.94)">{arte}</g>'
         f'<path d="{eca}" fill="{NAVY}"/><path d="{ajuda}" fill="{LARANJA_TXT}"/></svg>')
print("ok, largura", largura)
