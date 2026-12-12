"""CAPRI - Pombo Diário.

Todo dia: busca uma notícia real sobre pombos (ou, de vez em quando, inventa uma
novidade), gera o texto com Groq, gera a imagem com Cloudflare FLUX e posta no
Discord via webhook.
"""
import base64
import json
import os
import random
import re
import sys
import xml.etree.ElementTree as ET

import requests

GROQ_KEY = os.environ["GROQ_API_KEY"]
CF_ACCOUNT = os.environ["CF_ACCOUNT_ID"]
CF_TOKEN = os.environ["CF_API_TOKEN"]
WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]

# Chance de a CAPRI inventar a novidade em vez de usar uma notícia real (0.2 = 20%)
CHANCE_INVENTAR = 0.2

RSS_URL = (
    "https://news.google.com/rss/search"
    "?q=pombo+OR+pombos&hl=pt-BR&gl=BR&ceid=BR:pt-419"
)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-120b"
FLUX_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}"
    "/ai/run/@cf/black-forest-labs/flux-1-schnell"
)


def buscar_noticia():
    """Devolve {'titulo', 'link'} de uma notícia real sobre pombos, ou None."""
    try:
        r = requests.get(RSS_URL, timeout=30)
        r.raise_for_status()
        itens = ET.fromstring(r.content).findall("./channel/item")
        candidatas = []
        for item in itens[:15]:
            titulo = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if titulo and link and re.search(r"\bpombos?\b", titulo, re.I):
                candidatas.append({"titulo": titulo, "link": link})
        return random.choice(candidatas) if candidatas else None
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: não consegui buscar notícias ({e}). Vou inventar uma.")
        return None


def gerar_post(noticia):
    """Pede ao Groq o texto do post e o prompt da imagem."""
    if noticia:
        base = (
            "Escreva o post com base APENAS nesta manchete real, sem inventar "
            f"detalhes além dela: {noticia['titulo']}"
        )
    else:
        base = (
            "Invente uma curiosidade ou novidade engraçada e inofensiva sobre "
            "pombos. No final do texto, acrescente: (novidade 100% inventada "
            "pela CAPRI 🕊️)"
        )

    sistema = (
        "Você é a CAPRI, uma IA que adora pombos e posta uma novidade diária "
        "num servidor de Discord. Responda SOMENTE com um JSON válido, sem "
        "markdown, com as chaves: "
        '"texto" (português do Brasil, 2 a 4 frases, humor leve, no máximo '
        '600 caracteres, começando com um emoji de pombo) e '
        '"prompt_imagem" (em inglês, descreva uma foto realista e simpática '
        "de um pombo relacionada à novidade, sem texto na imagem)."
    )

    for _ in range(3):
        r = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": [
                    {"role": "system", "content": sistema},
                    {"role": "user", "content": base},
                ],
                "reasoning_effort": "low",
                "max_completion_tokens": 1500,
            },
            timeout=60,
        )
        r.raise_for_status()
        conteudo = r.json()["choices"][0]["message"]["content"] or ""
        m = re.search(r"\{.*\}", conteudo, re.S)
        if not m:
            continue
        try:
            dados = json.loads(m.group(0))
            if dados.get("texto") and dados.get("prompt_imagem"):
                return dados["texto"].strip(), dados["prompt_imagem"].strip()
        except json.JSONDecodeError:
            continue
    raise RuntimeError("O Groq não devolveu um JSON válido após 3 tentativas.")


def gerar_imagem(prompt):
    """Gera a imagem com FLUX.1-schnell e devolve os bytes."""
    r = requests.post(
        FLUX_URL,
        headers={"Authorization": f"Bearer {CF_TOKEN}"},
        json={"prompt": prompt, "steps": 4},
        timeout=120,
    )
    r.raise_for_status()
    return base64.b64decode(r.json()["result"]["image"])


def postar(texto, imagem):
    """Envia texto (e imagem, se houver) ao canal via webhook."""
    payload = {"content": texto[:1900]}
    if imagem:
        r = requests.post(
            WEBHOOK,
            data={"payload_json": json.dumps(payload)},
            files={"file": ("pombo.jpg", imagem, "image/jpeg")},
            timeout=60,
        )
    else:
        r = requests.post(WEBHOOK, json=payload, timeout=60)
    r.raise_for_status()


def main():
    noticia = None if random.random() < CHANCE_INVENTAR else buscar_noticia()
    texto, prompt_imagem = gerar_post(noticia)
    if noticia:
        texto += f"\n\n📰 Fonte: {noticia['titulo']}\n<{noticia['link']}>"

    try:
        imagem = gerar_imagem(prompt_imagem)
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: imagem falhou ({e}). Postando só o texto.")
        imagem = None

    postar(texto, imagem)
    print("Pombo entregue! 🕊️")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"Erro: {e}", file=sys.stderr)
        sys.exit(1)
