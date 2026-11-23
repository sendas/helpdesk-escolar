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

O endereço continua a ser **`https://helpdesk.techpro.pt`**: não é preciso mexer no Microsoft Entra ID (o endereço de retorno
do login é o mesmo) nem avisar as pessoas de um endereço novo.

---

## 1. Antes de começar (no VPS)

1. **A porta 587 de saída tem de estar aberta**, senão o Helpdesk não envia emails:
   ```bash
   nc -vz smtp.office365.com 587
   ```
   Tem de dizer `succeeded` ou `open`. Se não responder, peça à PTisp (pedido de suporte) a abertura das portas **587 e 465 de saída**.
2. A leitura das respostas por email e a Caixa de entrada usam o Microsoft Graph (HTTPS, porta 443): não precisam de nada.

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

Confirme que `FRONTEND_URL=https://helpdesk.techpro.pt` e que `LDAP_ENABLED=false` (o servidor LDAP da escola é interno e
o VPS não o alcança; a entrada é pela conta Microsoft).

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
helpdesk.techpro.pt {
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

Teste a partir do seu computador, sem mexer no DNS (o `-k` aceita o certificado provisório):

```bash
curl -k --resolve helpdesk.techpro.pt:443:IP_DO_VPS https://helpdesk.techpro.pt/
```

Deve aparecer o HTML da página de entrada. O login completo só se testa depois do DNS (passo 6).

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
4. **Cloudflare (DNS de `techpro.pt`):**
   - em **Zero Trust → Networks → Tunnels**, no túnel do NAS, apague a rota pública de `helpdesk.techpro.pt`;
   - em **DNS → Records**, crie (ou altere) o registo **A** `helpdesk` com o **IP do VPS** e a **nuvem cinzenta** (DNS only).
   Em poucos minutos o Caddy obtém o certificado sozinho.
5. **Confirmar:** abra `https://helpdesk.techpro.pt`, entre com a conta Microsoft, abra um ticket, responda a um ticket por
   email e veja a resposta aparecer (até 2 minutos), e veja a versão no rodapé.

## 7. Depois

- **Atualizar** (sempre que eu publicar uma versão): `sh /opt/helpdesk/atualizar.sh`
- **Cópias de segurança:** o Helpdesk faz uma cópia a cada arranque (`data/snapshots`, as 5 últimas) e as cópias
  configuradas em **Configurações → Cópias de segurança** (OneDrive). No VPS não há o disco externo do NAS: confirme que a
  cópia para o OneDrive está ligada, e use a cópia para o NAS do guia do site (Parte 11.2) também para `/opt/helpdesk/data`.
- **Manter o NAS parado uma semana**, sem apagar nada.

**Voltar atrás** (se algo correr mal no VPS): no VPS `docker compose -f docker-compose.vps.yml down`; no NAS
`docker update --restart=unless-stopped helpdesk-backend-1 helpdesk-frontend-1 && docker start helpdesk-backend-1 helpdesk-frontend-1`;
no Cloudflare volte a pôr a rota do túnel em `helpdesk.techpro.pt` e apague o registo A. O NAS tem os dados como estavam na
hora da paragem (o que foi feito no VPS entretanto fica só no VPS).
