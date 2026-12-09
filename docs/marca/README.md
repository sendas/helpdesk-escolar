# Marca Eça Ajuda

O Eça Ajuda é da família de marcas digitais do agrupamento: **Eça TIC**, **Eça Apps**, **Eça Joga e Aprende** e
**Eça Avalia** (ficheiros originais em `tic-techpro/public/logos`). As regras da família, que esta marca segue:

- cartão de cantos redondos, fundo creme `#fff8ec`, contornos azul-marinho `#1b1b3a`;
- um objeto ao centro com o **«ç»** branco de contorno azul-marinho (o mesmo desenho em todas as marcas);
- confettis: estrela amarela `#ffd23f`, ponto verde `#3ddc97`, triângulo roxo `#7c4dff`, quadrado azul `#1fa2ff`;
- «Eça» em azul-marinho e o nome do serviço na cor da marca, em Fredoka 700.

| Marca | Objeto | Cor |
|---|---|---|
| Eça TIC | portátil | azul `#1fa2ff` / texto `#1673c4` |
| Eça Apps | telemóvel | vermelho `#e5383b` / texto `#c62828` |
| Eça Joga e Aprende | comando de jogos | roxo `#7c4dff` / texto `#5b35c9` |
| Eça Avalia | prancheta | verde `#2f6b53` |
| **Eça Ajuda** | **boia de salvação** | **laranja `#f28c28` / texto `#c2570c`** (a cor do logótipo do agrupamento) |

## Ficheiros (em `frontend/public`)

- `marca/eca-ajuda.svg`: só o desenho (200×200)
- `marca/eca-ajuda-icone.svg`: o cartão pequeno (64×64); também `favicon.svg`
- `marca/eca-ajuda-nome.svg`: o cartão com «Eça Ajuda» (416×200)
- `marca/eca-ajuda-app.svg`: quadrado cheio, para os ícones da aplicação instalada
- `favicon-32.png`, `apple-touch-icon.png`, `icons/icon-*.png`

## Refazer

```bash
npm pack @fontsource/fredoka && tar xzf fontsource-fredoka-*.tgz       # Fredoka (licença OFL)
pip install fonttools brotli
python marca.py package/files/fredoka-latin-700-normal.woff2 SAIDA ../tic-techpro/public/logos
node png.cjs SAIDA/eca-ajuda-icone.svg favicon-32.png 32                # precisa do Playwright/Chromium
```

O «ç» e a palavra «Eça» são copiados tal e qual dos logótipos do Eça TIC e do Eça Apps; «Ajuda» é gerada com a Fredoka 700.

## Cores da app

Desde a v2.21.0 a app usa as cores da marca (`frontend/src/css/app.scss` e `quasar.config`):
laranja `#C2570C` como cor principal (`#F6A04D` no modo escuro), laranja da boia `#F28C28` como cor de destaque,
azul-escuro `#1B1B3A` no texto e no painel inicial, fundo creme `#F8F5EF`.
As cores dos estados e das prioridades dos tickets não mudaram.

## Banner

`frontend/public/marca/eca-ajuda-banner.png` (1600 × 600, como os da família) faz-se de `banner.html`
(precisa de `lexend-latin.woff2` e `eca-ajuda.svg` na mesma pasta) com o Chromium, por exemplo com o Playwright.
