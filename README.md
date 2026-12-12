# 🕊️ POMBIKU — Pombo Diário no Discord

Todo dia às 09:00 (Brasília) o GitHub roda o `pombo.py`, que:
1. busca uma notícia real sobre pombos (80% dos dias) ou inventa uma novidade (20%);
2. pede ao Groq o texto e o prompt da imagem;
3. gera a foto do pombo com Cloudflare FLUX.1-schnell;
4. posta tudo no seu canal do Discord.

Custo: R$ 0. Você não precisa editar nenhum código, só criar 4 chaves e colar no GitHub.

---

## Passo 1 — Webhook do Discord (2 min)
1. No Discord, clique na engrenagem do canal onde o pombo vai aparecer → **Integrações** → **Webhooks** → **Novo webhook**.
2. Dê o nome que quiser (ex.: CAPRI) → **Copiar URL do webhook**.
3. Guarde essa URL. Ela vai ser o `DISCORD_WEBHOOK_URL`.

## Passo 2 — Chave do Groq (2 min)
1. Entre em https://console.groq.com e crie uma conta (sem cartão).
2. Vá em **API Keys** → **Create API Key** e copie a chave. Ela vai ser o `GROQ_API_KEY`.

## Passo 3 — Cloudflare (5 min)
1. Crie a conta grátis em https://dash.cloudflare.com/sign-up (sem cartão).
2. **Account ID:** na tela inicial do painel, abra o menu de três pontos ao lado do nome da conta → **Copiar ID da conta**. Ele vai ser o `CF_ACCOUNT_ID`.
3. **Token:** acesse https://dash.cloudflare.com/profile/api-tokens → **Create Token** → use o modelo **Workers AI** (ou crie um token personalizado com a permissão *Workers AI: Read/Edit*) → copie o token. Ele vai ser o `CF_API_TOKEN`.

## Passo 4 — Subir o projeto no GitHub (5 min)
1. Crie um repositório novo no GitHub. **Público** é o ideal: no plano grátis, o GitHub Actions é ilimitado em repositório público. (As chaves ficam seguras em *Secrets*, nunca no código.)
2. Envie estes arquivos para ele, mantendo as pastas: `pombo.py`, `requirements.txt` e `.github/workflows/pombo.yml`.
   - Jeito mais fácil: no VS Code, abra esta pasta, vá em **Controle de Código-Fonte** → **Publicar no GitHub**.
   - Alternativa sem VS Code: no site do GitHub, **Add file → Upload files** (atenção: a pasta `.github` precisa ser enviada junto, por arrastar e soltar).

## Passo 5 — Colar as 4 chaves no GitHub (3 min)
No repositório: **Settings → Secrets and variables → Actions → New repository secret**. Crie exatamente estes nomes:

| Nome | Valor |
|---|---|
| `GROQ_API_KEY` | chave do Groq |
| `CF_ACCOUNT_ID` | ID da conta Cloudflare |
| `CF_API_TOKEN` | token da Cloudflare |
| `DISCORD_WEBHOOK_URL` | URL do webhook |

## Passo 6 — Testar
Aba **Actions** → **Pombo Diario** → **Run workflow**. Em ~30 segundos o pombo deve aparecer no Discord. Depois disso, é automático todo dia.

---

## Ajustes opcionais (no `pombo.py`, perto do topo)
- `CHANCE_INVENTAR = 0.2` → quão seguido a CAPRI inventa (0 = nunca, 1 = sempre).
- Horário: no arquivo `pombo.yml`, a linha `cron: "0 12 * * *"` (12:00 UTC = 09:00 em Brasília).

## Problemas comuns
- **Erro 401/403:** chave ou token copiado errado/incompleto.
- **Postou só texto:** a imagem falhou (cota diária da Cloudflare ou token sem permissão de Workers AI). O log da aba Actions mostra o motivo.
- **Sem execução automática por semanas:** o GitHub desativa agendamentos em repositórios sem atividade por 60 dias. Basta clicar em *Enable workflow* na aba Actions.
