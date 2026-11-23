# Passar o Helpdesk do NAS para o VPS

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
| Endereço | `https://helpdesk.techpro.pt` | **`https://ajuda.queiroz.pt`** (o antigo passa a reencaminhar para o novo) |

**Endereço novo: `ajuda.queiroz.pt`.** Vantagem: como é um nome que hoje não existe, pode pô-lo a apontar para o VPS logo no
ensaio e testar tudo — incluindo a entrada com a conta Microsoft — sem tocar no Helpdesk do NAS, que continua em
`helpdesk.techpro.pt`. No dia da mudança, `helpdesk.techpro.pt` passa a reencaminhar para `ajuda.queiroz.pt`: os links dos
emails antigos e os atalhos no telemóvel continuam a funcionar.

---

## 1. Antes de começar (no VPS)

1. **A porta 587 de saída tem de estar aberta**, senão o Helpdesk não envia emails:
   ```bash
   nc -vz smtp.office365.com 587
   ```
   Tem de dizer `succeeded` ou `open`. Se não responder, peça à PTisp (pedido de suporte) a abertura das portas **587 e 465 de saída**.
2. A leitura das respostas por email e a Caixa de entrada usam o Microsoft Graph (HTTPS, porta 443): não precisam de nada.
3. **Microsoft Entra ID — acrescentar o endereço de retorno novo** (sem apagar o antigo, que o NAS ainda usa):
   entra.microsoft.com → **Registos de aplicações** → a aplicação do Helpdesk → **Autenticação** → em *Web*,
   **Adicionar URI**: `https://ajuda.queiroz.pt/api/v1/auth/azure-callback` → **Guardar**.
4. **DNS de `queiroz.pt`** (no painel onde o domínio está registado, o mesmo da Parte 9.3 do guia do site): criar um
   registo **A**, nome **`ajuda`**, valor **IP do VPS**. **Não altere nem apague** os registos MX, TXT ou CNAME: são do email
   da escola. Pode fazê-lo já: `ajuda.queiroz.pt` ainda não é usado por nada.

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
FRONTEND_URL=https://ajuda.queiroz.pt
AZURE_REDIRECT_URI=https://ajuda.queiroz.pt/api/v1/auth/azure-callback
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
ajuda.queiroz.pt {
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

Com o registo `ajuda` já criado (passo 1.4), em poucos minutos o Caddy obtém o certificado. Abra
**`https://ajuda.queiroz.pt`** e teste a sério: entrar com a conta Microsoft, ver os tickets (são os do NAS na hora da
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
   nano /opt/helpdesk/app.env        # MAIL_REPLY_ENABLED=true  e  MAIL_SUPPRESS_SEND=false
   cd /opt/helpdesk && docker compose -f docker-compose.vps.yml up -d
   ```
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
5. **Confirmar:** abra `https://ajuda.queiroz.pt`, entre com a conta Microsoft, abra um ticket, responda a um ticket por
   email e veja a resposta aparecer (até 2 minutos), e veja a versão no rodapé. Abra também `https://helpdesk.techpro.pt`:
   deve ir parar a `ajuda.queiroz.pt`.
6. **Avisar as pessoas** (uma linha basta): o Helpdesk passa a ser `https://ajuda.queiroz.pt`; o endereço antigo continua a
   funcionar; **é preciso voltar a entrar uma vez**, e quem tinha as **notificações no telemóvel/browser** ligadas tem de as
   voltar a ligar (o browser associa-as ao endereço). No telemóvel, quem tinha o atalho no ecrã principal pode recriá-lo.

## 7. Depois

- **Atualizar** (sempre que eu publicar uma versão): `sh /opt/helpdesk/atualizar.sh`
- **Cópias de segurança:** o Helpdesk faz uma cópia a cada arranque (`data/snapshots`, as 5 últimas) e as cópias
  configuradas em **Configurações → Cópias de segurança** (OneDrive). No VPS não há o disco externo do NAS: confirme que a
  cópia para o OneDrive está ligada, e use a cópia para o NAS do guia do site (Parte 11.2) também para `/opt/helpdesk/data`.
- **Manter o NAS parado uma semana**, sem apagar nada.

**Voltar atrás** (se algo correr mal no VPS): no VPS `docker compose -f docker-compose.vps.yml down`; no NAS
`docker update --restart=unless-stopped helpdesk-backend-1 helpdesk-frontend-1 && docker start helpdesk-backend-1 helpdesk-frontend-1`;
no Cloudflare volte a pôr a rota do túnel em `helpdesk.techpro.pt` e apague o registo A `helpdesk`. O NAS tem os dados como
estavam na hora da paragem (o que foi feito no VPS entretanto fica só no VPS). `ajuda.queiroz.pt` pode ficar apontado para o
VPS (com o Helpdesk de lá parado) até tentar outra vez.
