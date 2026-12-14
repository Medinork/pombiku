# /pru — PRU-PRU no Discord

Worker da Cloudflare (grátis) que responde `PRU-PRU 🕊️💜` quando alguém usa `/pru`.
O Discord chama o Worker só quando o comando é usado; não precisa de nada ligado 24h.

Arquivo do Worker: `index.js` (copie e cole na Cloudflare).

## Segredos do Worker (tipo "Secret")
| Nome | Onde achar |
|---|---|
| `DISCORD_PUBLIC_KEY` | Developer Portal > General Information > Public Key |
| `DISCORD_APP_ID` | Developer Portal > General Information > Application ID |
| `DISCORD_BOT_TOKEN` | Developer Portal > Bot > Reset Token |
| `REGISTRO_CHAVE` | uma senha inventada por você |

## Registrar o comando (uma vez)
Abra no navegador: `https://SEU-WORKER.workers.dev/registrar?chave=SUA_SENHA`

## Adicionar em um servidor
`https://discord.com/oauth2/authorize?client_id=SEU_APP_ID&scope=applications.commands`
