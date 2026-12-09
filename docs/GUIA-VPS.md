# Passar o Helpdesk do NAS para o VPS

> **Feito a 06/12/2026.** O Eça Ajuda corre no VPS, em `https://ajuda.queiroz.pt`, e atualiza-se sozinho a partir da
> `main` (`scripts/vps/atualizar.sh` do repositório do site, de 5 em 5 minutos). Este guia fica como registo de como foi feito
> e para o caso de ser preciso repetir a mudança para outro servidor.

Este guia continua o do site do agrupamento (`site-agrupamento/docs/PRODUCAO.md`). Faça primeiro as **Partes 1 a 11**
desse guia (ou o script `migrar-para-vps.sh`): no fim tem o VPS com o seu utilizador (`pedro`), firewall, Docker e Caddy,
e o site a funcionar. Aqui fica o resto, só para o Helpdesk.

**Tempo:** 1 hora para o ensaio + 20 minutos no dia da mudança. **Paragem do Helpdesk:** uns 10 minutos.

| | NAS (hoje) | VPS (depois) |
|---|---|---|
| Pasta | `/mnt/cache/appdata/helpdesk` | `/opt/helpdesk` |
| Ficheiro do Docker | `docker-compose.unraid.yml` | `docker-compose.vps.yml` |
| Entrada | túnel do Cloudflare | Caddy (HTTPS) → `127.0.0.1:8085` |
| Atualizar | `sh /mnt/cache/appdata/helpdesk/atualizar.sh` | `sh /opt/helpdesk/atualizar.sh` |
| Endereço | **`https://ajuda.queiroz.pt`** (já em uso) | **`https://ajuda.queiroz.pt`** (o mesmo; só muda para onde aponta) |

**O endereço já é `ajuda.queiroz.pt`** e hoje leva ao Eça Ajuda do NAS. Por isso o ensaio no VPS faz-se num endereço
de teste, **`ajuda-teste.queiroz.pt`**, sem tocar no que as pessoas usam. No dia da mudança só muda o registo `ajuda` do DNS
(passa a apontar para o VPS) e o `app.env` do VPS passa do endereço de teste para o verdadeiro. O antigo
`helpdesk.techpro.pt` passa a reencaminhar para `ajuda.queiroz.pt`: os links dos emails antigos continuam a funcionar.

---

## 1. Antes de começar (no VPS)

1. **A porta 587 de saída tem de estar aberta**, senão o Helpdesk não envia emails:
   ```bash
   nc -vz smtp.office365.com 587
   ```
   Tem de dizer `succeeded` ou `open`. Se não responder, peça à PTisp (pedido de suporte) a abertura das portas **587 e 465 de saída**.
2. A leitura das respostas por email e a Caixa de entrada usam o Microsoft Graph (HTTPS, porta 443): não precisam de nada.
3. **Microsoft Entra ID — acrescentar o endereço de retorno do ensaio** (sem apagar os outros):
   entra.microsoft.com → **Registos de aplicações** → a aplicação do Helpdesk → **Autenticação** → em *Web*,
   **Adicionar URI**: `https://ajuda-teste.queiroz.pt/api/v1/auth/azure-callback` → **Guardar**. Confirme que
   `https://ajuda.queiroz.pt/api/v1/auth/azure-callback` também lá está (é o que se usa hoje e depois da mudança).
4. **DNS de `queiroz.pt`** (no painel onde o domínio está registado, o mesmo da Parte 9.3 do guia do site): criar um
   registo **A**, nome **`ajuda-teste`**, valor **IP do VPS**. **Não mexa no registo `ajuda`** (é o que as pessoas usam
   hoje) **nem nos registos MX, TXT ou CNAME** do email da escola. **Anote como está hoje o registo `ajuda`** (tipo e valor):
   é o que repõe se tiver de voltar atrás.

## 2. Código (no VPS)

O repositório do Helpdesk é público: não precisa de chave nem de token.

```bash
sudo mkdir -p /opt/helpdesk && sudo chown pedro:pedro /opt/helpdesk
git clone https://github.com/sendas/helpdesk-escolar.git /opt/helpdesk
```

## 3. Configuração (`app.env`), do NAS para o VPS

No **NAS** (copia pela ligação cifrada; a configuração tem palavras-passe e nunca deve ir por email ou conversa):

```bash
scp /mnt/cache/appdata/helpdesk/app.env pedro@IP_DO_VPS:/opt/helpdesk/app.env
```

No **VPS**:

```bash
chmod 600 /opt/helpdesk/app.env
nano /opt/helpdesk/app.env
```

Para o **ensaio**, enquanto o NAS continua a ser o Helpdesk a sério, mude só estas duas linhas (para o VPS não ler a
caixa de correio nem enviar emails ao mesmo tempo que o NAS):

```
MAIL_REPLY_ENABLED=false
MAIL_SUPPRESS_SEND=true
```

E mude o endereço (estas duas ficam assim para sempre):

```
FRONTEND_URL=https://ajuda-teste.queiroz.pt                      # no dia da mudança: https://ajuda.queiroz.pt
AZURE_REDIRECT_URI=https://ajuda-teste.queiroz.pt/api/v1/auth/azure-callback   # no dia: https://ajuda.queiroz.pt/...
```

Confirme também que `LDAP_ENABLED=false` (o servidor LDAP da escola é interno e o VPS não o alcança; a entrada é pela
conta Microsoft).

## 4. Dados — ensaio (NAS → VPS)

No **NAS**, como root (para o contentor uns segundos, para a cópia ficar certa, e volta a arrancá-lo):

```bash
cd /mnt/user/appdata/site-agrupamento
./scripts/migracao/enviar-pasta.sh helpdesk /mnt/cache/appdata/helpdesk/data pedro@IP_DO_VPS --contentor helpdesk-backend-1
```

No **VPS**:

```bash
cd /opt/site-agrupamento
sudo ./scripts/migracao/restaurar-pasta.sh helpdesk /opt/helpdesk/data --de /home/pedro/migracao
```

Vão a base de dados, os anexos, as definições e as chaves (`.secret_key`, `vapid_keys.json`): sem elas as sessões e as
notificações no telemóvel deixavam de funcionar. As cópias antigas `*.bak-*` ficam de fora.

## 5. Arrancar e testar (no VPS)

```bash
cd /opt/helpdesk
docker compose -f docker-compose.vps.yml up -d --build      # a primeira vez demora uns minutos
curl -s http://127.0.0.1:8089/health                        # deve dizer {"status":"ok"}
```

Acrescente o Helpdesk ao Caddy (`sudo nano /etc/caddy/Caddyfile`), **sem apagar** o bloco do site:

```
ajuda-teste.queiroz.pt, ajuda.queiroz.pt {
    encode gzip zstd
    request_body {
        max_size 25MB
    }
    reverse_proxy 127.0.0.1:8085
}
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy
```

Com o registo `ajuda-teste` criado (passo 1.4), em poucos minutos o Caddy obtém o certificado desse endereço (o de
`ajuda.queiroz.pt` só chega no dia da mudança, quando o DNS apontar para o VPS; até lá o Caddy vai tentando, sem problema).
Abra **`https://ajuda-teste.queiroz.pt`** e teste a sério: entrar com a conta Microsoft, ver os tickets (são os do NAS na hora da
cópia), abrir um ticket de teste. Os emails não saem (`MAIL_SUPPRESS_SEND=true`), de propósito.

Terminado o ensaio, **pare o Helpdesk do VPS** até ao dia da mudança (`docker compose -f docker-compose.vps.yml down`):
com os dados copiados, os lembretes e as tarefas automáticas também correm lá, e podiam mandar notificações no telemóvel
ou mensagens no Teams repetidas.

## 6. Dia da mudança

Escolha uma hora calma (fim de tarde). **Nunca podem estar os dois Helpdesks ligados ao mesmo tempo com o email ativo:**
ambos leriam a mesma caixa de correio e enviariam os mesmos avisos.

1. **NAS — parar o Helpdesk** (fica parado, não apagado, para poder voltar atrás):
   ```bash
   cd /mnt/cache/appdata/helpdesk
   docker compose -f docker-compose.unraid.yml exec -T backend python -m app.snapshot
   docker stop helpdesk-backend-1 helpdesk-frontend-1
   docker update --restart=no helpdesk-backend-1 helpdesk-frontend-1
   ```
2. **NAS — enviar os dados finais** (os de hoje):
   ```bash
   cd /mnt/user/appdata/site-agrupamento
   ./scripts/migracao/enviar-pasta.sh helpdesk /mnt/cache/appdata/helpdesk/data pedro@IP_DO_VPS
   ```
3. **VPS — trocar os dados do ensaio pelos de hoje e ligar o email:**
   ```bash
   cd /opt/helpdesk && docker compose -f docker-compose.vps.yml down
   cd /opt/site-agrupamento && sudo ./scripts/migracao/restaurar-pasta.sh helpdesk /opt/helpdesk/data --de /home/pedro/migracao --substituir
   nano /opt/helpdesk/app.env        # MAIL_REPLY_ENABLED=true, MAIL_SUPPRESS_SEND=false,
                                     # FRONTEND_URL e AZURE_REDIRECT_URI com https://ajuda.queiroz.pt
   cd /opt/helpdesk && docker compose -f docker-compose.vps.yml up -d
   ```
   **DNS de `queiroz.pt`:** o registo **`ajuda`** passa a **A** com o **IP do VPS** (se hoje for um CNAME ou outro tipo,
   apague-o e crie o A com o mesmo nome). Não toque nos registos do email. Em poucos minutos o Caddy obtém o certificado.
4. **O endereço antigo passa a reencaminhar para o novo.** No VPS, acrescente ao Caddy (`sudo nano /etc/caddy/Caddyfile`):
   ```
   helpdesk.techpro.pt {
       redir https://ajuda.queiroz.pt{uri} permanent
   }
   ```
   `sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy`

   E no **Cloudflare (DNS de `techpro.pt`)**:
   - em **Zero Trust → Networks → Tunnels**, no túnel do NAS, apague a rota pública de `helpdesk.techpro.pt`;
   - em **DNS → Records**, crie (ou altere) o registo **A** `helpdesk` com o **IP do VPS** e a **nuvem cinzenta** (DNS only).
5. **Confirmar** (se o seu computador ainda for ao NAS, espere uns minutos ou experimente no telemóvel com os dados móveis):
   abra `https://ajuda.queiroz.pt`, entre com a conta Microsoft, abra um ticket, responda a um ticket por
   email e veja a resposta aparecer (até 2 minutos), e veja a versão no rodapé. Abra também `https://helpdesk.techpro.pt`:
   deve ir parar a `ajuda.queiroz.pt`.
6. **Avisar as pessoas** (uma linha basta): o endereço continua a ser `https://ajuda.queiroz.pt`, mas pode ser preciso
   **voltar a entrar uma vez** e voltar a ligar as **notificações no telemóvel/browser**.
7. Uma semana depois, apague o registo `ajuda-teste` e o endereço de retorno `ajuda-teste` no Entra ID.

## 7. Depois

- **Atualizar** (sempre que eu publicar uma versão): `sh /opt/helpdesk/atualizar.sh`
- **Cópias de segurança:** o Helpdesk faz uma cópia a cada arranque (`data/snapshots`, as 5 últimas) e as cópias
  configuradas em **Configurações → Cópias de segurança** (OneDrive). No VPS não há o disco externo do NAS: confirme que a
  cópia para o OneDrive está ligada, e use a cópia para o NAS do guia do site (Parte 11.2) também para `/opt/helpdesk/data`.
- **Manter o NAS parado uma semana**, sem apagar nada.

**Voltar atrás** (se algo correr mal no VPS): no VPS `docker compose -f docker-compose.vps.yml down`; no NAS
`docker update --restart=unless-stopped helpdesk-backend-1 helpdesk-frontend-1 && docker start helpdesk-backend-1 helpdesk-frontend-1`;
no DNS de `queiroz.pt` reponha o registo `ajuda` como estava (anotou-o no passo 1.4); no Cloudflare volte a pôr a rota do
túnel em `helpdesk.techpro.pt` e apague o registo A `helpdesk`. O NAS tem os dados como estavam na hora da paragem (o que foi
feito no VPS entretanto fica só no VPS).
