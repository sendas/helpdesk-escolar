// node png.cjs SVG SAIDA.png TAMANHO   (fundo transparente)
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
(async () => {
  const [svg, out, size] = process.argv.slice(2);
  const b = await chromium.launch({ executablePath: '/opt/pw-browsers/chromium' });
  const p = await b.newPage({ viewport: { width: +size, height: +size } });
  await p.setContent(`<html><body style="margin:0;background:transparent"><img src="file://${svg}" style="width:${size}px;height:${size}px;display:block"></body></html>`);
  await p.waitForTimeout(150);
  await p.screenshot({ path: out, omitBackground: true });
  await b.close();
})();
