// CAPRI - comando /pru
// Cloudflare Worker que recebe as interações do Discord e responde "PRU-PRU".
// Não precisa ficar ligado 24h: o Discord chama este endereço só quando alguém usa /pru.
//
// Segredos (Settings > Variables and Secrets, tipo "Secret"):
//   DISCORD_PUBLIC_KEY  - General Information > Public Key
//   DISCORD_APP_ID      - General Information > Application ID
//   DISCORD_BOT_TOKEN   - Bot > Reset Token (só usado para registrar o comando)
//   REGISTRO_CHAVE      - uma senha qualquer inventada por você (protege /registrar)

const RESPOSTA = "PRU-PRU 🕊️💜";

const COMANDOS = [
  {
    name: "pru",
    type: 1, // comando de barra
    description: "Pru? Pru-pru! 🕊️",
  },
];

function hexParaBytes(hex) {
  if (!/^([0-9a-fA-F]{2})+$/.test(hex || "")) return null;
  const bytes = new Uint8Array(hex.length / 2);
  for (let i = 0; i < bytes.length; i++) {
    bytes[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

async function importarChave(chaveHex) {
  const raw = hexParaBytes(chaveHex);
  if (!raw) throw new Error("DISCORD_PUBLIC_KEY inválida");
  try {
    return await crypto.subtle.importKey("raw", raw, "Ed25519", false, ["verify"]);
  } catch {
    // Nome antigo usado pelo Cloudflare Workers
    return await crypto.subtle.importKey(
      "raw",
      raw,
      { name: "NODE-ED25519", namedCurve: "NODE-ED25519" },
      false,
      ["verify"],
    );
  }
}

// Confere se o pedido veio mesmo do Discord (assinatura Ed25519).
export async function assinaturaValida(chavePublicaHex, assinaturaHex, timestamp, corpo) {
  try {
    const assinatura = hexParaBytes(assinaturaHex);
    if (!assinatura || !timestamp) return false;
    const chave = await importarChave(chavePublicaHex);
    const dados = new TextEncoder().encode(timestamp + corpo);
    const algoritmo = chave.algorithm.name === "Ed25519" ? "Ed25519" : "NODE-ED25519";
    return await crypto.subtle.verify(algoritmo, chave, assinatura, dados);
  } catch {
    return false;
  }
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function registrarComandos(env) {
  const r = await fetch(
    `https://discord.com/api/v10/applications/${env.DISCORD_APP_ID}/commands`,
    {
      method: "PUT",
      headers: {
        Authorization: `Bot ${env.DISCORD_BOT_TOKEN}`,
        "Content-Type": "application/json",
        "User-Agent": "CAPRI-pru (cloudflare worker)",
      },
      body: JSON.stringify(COMANDOS),
    },
  );
  const texto = await r.text();
  return new Response(
    r.ok
      ? "Comando /pru registrado com sucesso! Pode levar alguns minutos para aparecer."
      : `Erro ${r.status} ao registrar: ${texto}`,
    { status: r.ok ? 200 : 500 },
  );
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Registro do comando: abra /registrar?chave=SUA_SENHA no navegador, uma vez.
    if (request.method === "GET" && url.pathname === "/registrar") {
      if (!env.REGISTRO_CHAVE || url.searchParams.get("chave") !== env.REGISTRO_CHAVE) {
        return new Response("Chave inválida.", { status: 401 });
      }
      if (!env.DISCORD_APP_ID || !env.DISCORD_BOT_TOKEN) {
        return new Response("Faltam DISCORD_APP_ID ou DISCORD_BOT_TOKEN nos segredos.", {
          status: 500,
        });
      }
      return registrarComandos(env);
    }

    if (request.method !== "POST") {
      return new Response("CAPRI /pru está no ar 🕊️", { status: 200 });
    }

    // O corpo precisa ser lido como texto: a assinatura é calculada sobre ele.
    const corpo = await request.text();
    const ok = await assinaturaValida(
      env.DISCORD_PUBLIC_KEY,
      request.headers.get("x-signature-ed25519"),
      request.headers.get("x-signature-timestamp"),
      corpo,
    );
    if (!ok) return new Response("Assinatura inválida.", { status: 401 });

    let interacao;
    try {
      interacao = JSON.parse(corpo);
    } catch {
      return new Response("JSON inválido.", { status: 400 });
    }

    if (interacao.type === 1) return json({ type: 1 }); // PING do Discord

    if (interacao.type === 2 && interacao.data?.name === "pru") {
      return json({ type: 4, data: { content: RESPOSTA } });
    }

    return json({ type: 4, data: { content: "Pru?", flags: 64 } });
  },
};
