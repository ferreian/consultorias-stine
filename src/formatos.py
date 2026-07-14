# -*- coding: utf-8 -*-
"""
src/formatos.py — Pré-formatação de entradas antes de gravar no Sheets.

Princípio do projeto: a planilha nunca recebe dado bruto de digitação.
- telefone: (DD) 99999-9999, múltiplos separados por ";"
- texto: strip + espaços internos colapsados
- valores de domínio: minúsculos, sem acento (exibição bonita é papel do app)
- datas: ISO AAAA-MM-DD (garantido pelos widgets de data)
- números: gravados crus (RAW), sem interpretação de locale
"""

import re
import unicodedata


def texto(v) -> str:
    """Strip + colapsa espaços internos."""
    return re.sub(r"\s+", " ", str(v or "").strip())


def sem_acento(v: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", str(v))
        if unicodedata.category(c) != "Mn"
    )


def dominio(v) -> str:
    """Valor de domínio: minúsculo, sem acento, espaços viram _."""
    return re.sub(r"\s+", "_", sem_acento(texto(v)).lower())


def slugify(v) -> str:
    """Slug canônico: minúsculo, sem acento, tudo que não é [a-z0-9] vira _."""
    return re.sub(r"[^a-z0-9]+", "_", sem_acento(texto(v)).lower()).strip("_")


def multivalor(valores) -> str:
    """Lista -> string separada por ';' (padrão multivalor do projeto)."""
    return ";".join(dominio(v) for v in valores if texto(v))


def telefone(v) -> tuple[str, str]:
    """Padroniza telefone(s). Retorna (telefones_formatados, problemas).

    Aceita célula com múltiplos números (separados por / ; ou 'ou'),
    DDD com zero à esquerda (061) e código do país (55).
    Números não reconhecidos voltam em `problemas` para o formulário avisar.
    """
    v = texto(v)
    if not v or v.lower() == "nan":
        return "", ""

    def um(digitos: str) -> str | None:
        if digitos.startswith("55") and len(digitos) in (12, 13):
            digitos = digitos[2:]
        if digitos.startswith("0") and len(digitos) in (11, 12):
            digitos = digitos[1:]  # DDD grafado 061 -> 61
        if len(digitos) == 11:
            return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
        if len(digitos) == 10:
            return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
        return None

    fones, problemas = [], []
    for parte in re.split(r"[/;]| ou ", v):
        parte = parte.strip()
        if not parte:
            continue
        f = um(re.sub(r"\D", "", parte))
        (fones if f else problemas).append(f or parte)
    return ";".join(fones), " | ".join(problemas)


# rótulos bonitos para exibição (a base guarda o valor cru)
ROTULOS = {
    "alta": "Alta", "media_alta": "Média-Alta", "media": "Média",
    "tecnico": "Técnico", "comercial": "Comercial",
    "dtc": "DTC", "kam": "KAM",
    "sim": "Sim", "nao": "Não",
    "consultor": "Consultor", "influenciador": "Influenciador",
    "pesquisador": "Pesquisador",
    "soja": "Soja", "milho": "Milho", "feijao": "Feijão",
    "algodao": "Algodão", "centro": "Centro",
    "milho_safrinha": "Milho Safrinha", "milho_verao": "Milho Verão",
    "cotando": "Cotando", "planejado": "Planejado", "plantado": "Plantado",
    "semeado": "Semeado", "colhido": "Colhido", "pendente": "Pendente",
    "pago": "Pago", "nao_pago": "Não pago", "gratuito": "Gratuito",
    "parcial": "Parcial",
    "posicionamento_regional": "Posicionamento regional",
    "lancamento_de_material": "Lançamento de material",
    "vitrine_tecnologica": "Vitrine tecnológica",
    "densidade_populacao": "Densidade / população",
    "epoca_semeadura": "Época de semeadura",
    "comparativo_concorrencia": "Comparativo com concorrência",
    "manejo_defensivos": "Manejo de defensivos",
    "geracao_de_dados": "Geração de dados",
    "dia_de_campo": "Dia de campo",
    "relacionamento": "Relacionamento",
}


def rotulo(v) -> str:
    """Valor cru -> exibição bonita ('media_alta' -> 'Média-Alta')."""
    return ROTULOS.get(str(v).strip().lower(), str(v))


def rotulo_multi(v) -> str:
    """Multivalor cru -> exibição ('dtc;comercial' -> 'DTC; Comercial')."""
    return "; ".join(rotulo(p) for p in str(v or "").split(";") if p.strip())
