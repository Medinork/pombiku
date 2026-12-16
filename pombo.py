"""CAPRI - Pombo Diário.

Todo dia: busca uma notícia real sobre pombos (ou, de vez em quando, inventa uma
novidade), gera o texto com Groq, gera a imagem com Cloudflare FLUX e posta no
Discord via webhook, no formato "POMBO NOVIDADE DE HOJE".
"""
import base64
import html
import json
import os
import random
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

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

# Estilo fixo das imagens: o mascote coroado de óculos pixelados num cenário roxo.
ESTILO_IMAGEM = (
    "vibrant kawaii meme-poster illustration, magical purple twilight forest "
    "background with sparkles, bokeh and floating hearts, glowing purple "
    "outlines, glossy iridescent purple and teal feathers, the main pigeon "
    "wears a small golden crown and black pixelated deal-with-it sunglasses, "
    "cute, highly detailed, square composition, no text, no letters, no words. "
    "Scene: "
)

# Manchetes com esses assuntos são ignoradas (o canal é de pombo feliz).
EVITAR = (
    r"carne|abat|envenen|card[aá]pio|receita|churrasc|culin|restaurante|"
    r"mortos?\b|morte|matam|matou|mata\b|crueldade|maus-tratos|tiro|ca[cç]a\b"
)

# Limites de tamanho (o Discord aceita até 2000 caracteres por mensagem).
LIMITES = {"nivel": 40, "sabia": 230, "detalhe": 480, "extra": 260, "conclusao": 220}


# Histórico de tudo que já foi postado (o workflow salva este arquivo no repositório).
HISTORICO_ARQ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historico.json")
SIMILARIDADE_MAX = 0.5  # manchetes parecidas demais com uma já postada são puladas


def carregar_historico():
    try:
        with open(HISTORICO_ARQ, encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, list) else []
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        # Melhor parar do que ignorar o histórico e repetir posts.
        raise RuntimeError(f"historico.json está corrompido: {e}") from e


def salvar_historico(historico):
    with open(HISTORICO_ARQ, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _palavras(titulo):
    """Palavras 'comparáveis' da manchete (sem acento, sem o nome do veículo)."""
    titulo = re.sub(r"\s[-–|]\s[^-–|]+$", "", titulo)  # tira ' - Veículo' do final
    titulo = unicodedata.normalize("NFKD", titulo.lower())
    titulo = "".join(c for c in titulo if not unicodedata.combining(c))
    # tira o 's' final (chip/chips, pombo/pombos) para casar singular e plural
    return {p.rstrip("s") for p in re.findall(r"[a-z0-9]+", titulo) if len(p) > 2}


def ja_postada(titulo, link, historico):
    """True se o link, o título ou uma manchete muito parecida já foi postada."""
    novas = _palavras(titulo)
    for h in historico:
        if link and h.get("link") == link:
            return True
        antigas = _palavras(h.get("titulo", ""))
        if novas and antigas:
            if len(novas & antigas) / len(novas | antigas) >= SIMILARIDADE_MAX:
                return True
    return False


def filtrar_fatos_novos(candidatas, historico):
    """Pede ao Groq quais candidatas contam um FATO diferente de tudo que já foi postado.

    Comparar palavras não basta: jornais diferentes contam o mesmo fato com
    manchetes bem diferentes. Se a IA falhar, levanta erro (quem chama NÃO deve
    arriscar repetir: melhor inventar uma novidade do que reciclar uma notícia).
    """
    postados = [h["titulo"] for h in historico if h.get("titulo")][-100:]
    if not postados or not candidatas:
        return candidatas

    sistema = (
        "Você evita notícias repetidas num canal de pombos. Duas manchetes são "
        "REPETIDAS quando contam o mesmo fato ou acontecimento, mesmo com "
        "palavras diferentes ou de jornais diferentes. Exemplo: 'Empresa russa "
        "afirma ter criado pombos robôs guiados por chip' e 'Empresa russa "
        "implanta chips no cérebro de pombos e transforma aves em drones' são "
        "o MESMO fato. Na dúvida, considere repetida. Responda SOMENTE com um "
        'JSON válido: {"novas": [números das candidatas que NÃO repetem nenhum '
        "fato já postado]}. Se nenhuma serve, responda com a lista vazia."
    )
    usuario = (
        "JÁ POSTADAS:\n"
        + "\n".join(f"- {t}" for t in postados)
        + "\n\nCANDIDATAS:\n"
        + "\n".join(f"{i}: {c['titulo']}" for i, c in enumerate(candidatas))
    )
    r = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={
            "model": GROQ_MODEL,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": usuario},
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
        raise RuntimeError("A IA não devolveu JSON ao checar repetição.")
    novas = json.loads(m.group(0)).get("novas")
    if not isinstance(novas, list):
        raise RuntimeError("Resposta da checagem de repetição sem a lista 'novas'.")
    validos = {i for i in novas if isinstance(i, int) and 0 <= i < len(candidatas)}
    return [c for i, c in enumerate(candidatas) if i in validos]


def buscar_noticia(historico):
    """Devolve {'titulo', 'link'} de uma notícia real e inédita, ou None."""
    try:
        r = requests.get(RSS_URL, timeout=30)
        r.raise_for_status()
        itens = ET.fromstring(r.content).findall("./channel/item")
        candidatas = []
        for item in itens[:15]:
            titulo = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if (
                titulo
                and link
                and re.search(r"\bpombos?\b", titulo, re.I)
                and not re.search(EVITAR, titulo, re.I)
                and not ja_postada(titulo, link, historico)
            ):
                candidatas.append({"titulo": titulo, "link": link})
        # Segunda barreira, por significado: descarta quem repete um fato já postado.
        candidatas = filtrar_fatos_novos(candidatas, historico)
        return random.choice(candidatas) if candidatas else None
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: não consegui buscar/checar notícias ({e}). Vou inventar uma.")
        return None


def ler_artigo(link):
    """Tenta ler um trecho da matéria. Se não der, devolve '' (usa só a manchete)."""
    try:
        r = requests.get(
            link, timeout=15, headers={"User-Agent": "Mozilla/5.0 (CAPRI pombo bot)"}
        )
        if r.status_code != 200 or "news.google.com" in r.url:
            return ""
        paragrafos = re.findall(r"<p[^>]*>(.*?)</p>", r.text, re.S | re.I)
        texto = " ".join(
            html.unescape(re.sub(r"<[^>]+>", "", p)).strip() for p in paragrafos
        )
        texto = re.sub(r"\s+", " ", texto).strip()
        return texto[:3000] if len(texto) > 400 else ""
    except Exception:  # noqa: BLE001
        return ""


def gerar_post(noticia, historico):
    """Pede ao Groq os campos do post e a cena da imagem."""
    if noticia:
        trecho = ler_artigo(noticia["link"])
        base = (
            "Escreva o post com base APENAS nestas informações reais. Não "
            "invente nomes, datas, revistas, números ou detalhes que não "
            f"estejam aqui.\nManchete: {noticia['titulo']}"
        )
        if trecho:
            base += f"\nTrecho da matéria: {trecho}"
    else:
        base = (
            "Invente uma curiosidade ou novidade engraçada e inofensiva sobre "
            "pombos. Não cite estudos, revistas ou números reais."
        )
        recentes = [h["sabia"] for h in historico if h.get("sabia")][-40:]
        if recentes:
            base += (
                "\nJá postamos estes temas, escolha um assunto DIFERENTE de todos:\n- "
                + "\n- ".join(recentes)
            )

    sistema = (
        "Você é a CAPRI, uma IA divertida que adora pombos e posta a "
        '"Pombo Novidade de Hoje" num servidor de Discord. Responda SOMENTE '
        "com um JSON válido, sem markdown, em português do Brasil, com as "
        "chaves:\n"
        '"nivel": tema curto em MAIÚSCULAS, 2 a 3 palavras (ex.: '
        '"COMUNICAÇÃO TÁTICA", "ENGENHARIA URBANA");\n'
        '"sabia": a curiosidade principal em 1 frase empolgada, terminando '
        'com "!" (ex.: "Pombos conseguem avisar seus companheiros sobre um '
        'predador simplesmente olhando na direção dele!");\n'
        '"detalhe": 1 a 2 frases com o contexto (quem, onde, quando), só com '
        "fatos fornecidos;\n"
        '"extra": 1 frase começando com "E tem mais:" com um dado '
        "adicional, ou \"\" se não houver dado extra nos fatos fornecidos;\n"
        '"conclusao": 1 frase de humor, comparando o pombo a algo do '
        'cotidiano (ex.: "o pombo tem um grupo de WhatsApp, só que a '
        'comunicação é por olhares.");\n'
        '"prompt_imagem": em inglês, descreva só a CENA com pombos que '
        "ilustra a novidade (sem texto na imagem, sem pessoas reais)."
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
                "max_completion_tokens": 2000,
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
        except json.JSONDecodeError:
            continue
        obrigatorios = ("nivel", "sabia", "detalhe", "conclusao", "prompt_imagem")
        if all(str(dados.get(k, "")).strip() for k in obrigatorios):
            return {k: str(v).strip() for k, v in dados.items()}
    raise RuntimeError("O Groq não devolveu um JSON válido após 3 tentativas.")


def cortar(texto, limite):
    """Corta no limite, sem quebrar palavra no meio."""
    texto = " ".join(texto.split())
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def montar_mensagem(dados, noticia, hoje=None):
    """Monta o post no formato 'POMBO NOVIDADE DE HOJE'."""
    hoje = hoje or datetime.now(timezone(timedelta(hours=-3)))
    d = {k: cortar(dados.get(k, ""), LIMITES[k]) for k in LIMITES}

    linhas = [
        f"🚨🕊️ **POMBO NOVIDADE DE HOJE — {hoje.strftime('%d/%m')}!**",
        f"**POMBONÍVEL: {d['nivel'].upper()}**",
        "👀 **VOCÊ SABIA?**",
        "",
        d["sabia"],
        "",
        d["detalhe"],
    ]
    if d["extra"]:
        linhas += ["", d["extra"]]
    linhas += ["", f"**Conclusão:** {d['conclusao']} 😭"]
    if not noticia:
        linhas += ["", "_(novidade 100% inventada pela CAPRI 🕊️)_"]
    linhas += ["", "🕊️ **POMBO É UNIÃO. POMBO É VIDA.** 💜"]
    if noticia:
        titulo = cortar(noticia["titulo"], 200).replace("[", "(").replace("]", ")")
        linhas += ["", f"📰 Fonte: [{titulo}](<{noticia['link']}>)"]
    return "\n".join(linhas)[:1990]


def gerar_imagem(cena):
    """Gera a imagem com FLUX.1-schnell e devolve os bytes."""
    r = requests.post(
        FLUX_URL,
        headers={"Authorization": f"Bearer {CF_TOKEN}"},
        json={"prompt": ESTILO_IMAGEM + cena, "steps": 4},
        timeout=120,
    )
    r.raise_for_status()
    return base64.b64decode(r.json()["result"]["image"])


def postar(texto, imagem):
    """Envia texto (e imagem, se houver) ao canal via webhook."""
    payload = {"content": texto}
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
    historico = carregar_historico()

    # Trava: no máximo 1 post por dia (data de Brasília). Para forçar um teste,
    # use a opção "forcar" no botão Run workflow (define FORCAR=true).
    hoje = datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d")
    if os.environ.get("FORCAR", "").lower() != "true" and any(
        h.get("data") == hoje for h in historico
    ):
        print(f"Já saiu um pombo hoje ({hoje}). Nada a fazer. 🕊️")
        return

    noticia = None if random.random() < CHANCE_INVENTAR else buscar_noticia(historico)
    dados = gerar_post(noticia, historico)
    texto = montar_mensagem(dados, noticia)

    try:
        imagem = gerar_imagem(dados["prompt_imagem"])
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: imagem falhou ({e}). Postando só o texto.")
        imagem = None

    postar(texto, imagem)
    print("Pombo entregue! 🕊️")

    # Só registra depois de postar com sucesso.
    historico.append(
        {
            "data": datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d"),
            "tipo": "noticia" if noticia else "inventada",
            "titulo": noticia["titulo"] if noticia else "",
            "link": noticia["link"] if noticia else "",
            "sabia": dados["sabia"],
        }
    )
    salvar_historico(historico)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"Erro: {e}", file=sys.stderr)
        sys.exit(1)
