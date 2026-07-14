# -*- coding: utf-8 -*-
"""
views/consultorias.py — Informações Consultorias.

Fase 1: tabela com busca + aviso de pendências (flags) + cadastro de novas
consultorias com pré-formatação total (src/formatos), municípios oficiais
do IBGE (src/ibge), tags multivalor e detector de duplicata contra a base.
Ao cadastrar, o vínculo com o DTC entra automaticamente na atuação.
Fase 2 (próxima): painel de edição ao selecionar uma linha.
"""

from datetime import datetime
from difflib import SequenceMatcher

import pandas as pd
import streamlit as st

from src.auth import requer_login, usuario_atual, eh_admin
from src.sheets import ler_aba, append_registro, atualizar_registro, excluir_linha
from src.formatos import (
    texto, dominio, slugify, multivalor, rotulo, rotulo_multi,
)
from src.ibge import UFS, municipios
from src.estilo import (
    aplicar_estilo_formularios, secao, botao_info, estilizar_popover_info,
)

requer_login()
aplicar_estilo_formularios()
u = usuario_atual()

COLS_CONSULTORIA = [
    "consultoria_slug", "consultoria", "municipio_sede", "uf",
    "ha_soja", "ha_milho", "n_clientes", "segmentacao", "foco",
    "quem_acessa", "tags", "flag", "obs",
    "created_at", "updated_at", "updated_by",
]
COLS_ATUACAO = [
    "consultoria_slug", "consultoria", "dtc_responsavel",
    "municipio", "uf", "flag", "obs_atuacao",
]

TAGS_SUGERIDAS = [
    # natureza da organização
    "fundacao", "cooperativa", "instituto_pesquisa",
    "consultoria_privada", "consultor_individual",
    # serviços prestados
    "conduz_ensaios", "dia_de_campo", "pesquisa_contratada",
    "assistencia_tecnica", "gestao_agricola",
    # relacionamento com a Stine
    "parceiro_historico", "novo_relacionamento", "porta_aberta_concorrencia",
    # abrangência
    "regional", "multi_uf", "nacional",
]


_MD_NOVA_TAG = """
**Antes de criar, procure na lista** — o valor das tags está em serem
compartilhadas: `fundacao` usada por todos filtra tudo; `fundacao`,
`fundacoes` e `fund` espalhadas não filtram nada.

Quando nenhuma existente servir:

- Escreva **curto e genérico** (a tag classifica um grupo, não descreve
  um caso): `multiplicadora` em vez de `multiplica sementes da stine
  desde 2020` — detalhe de caso é papel das Observações.
- **Um conceito por tag.** Precisa de dois? Crie duas, separadas por `;`:
  `multiplicadora;irrigado`.
- Não se preocupe com formato: o app converte sozinho — "Multiplicadora
  de Sementes" vira `multiplicadora_de_sementes` (minúsculas, sem acento,
  `_` no lugar de espaço).

Depois de criada, a tag entra na lista para todo mundo reutilizar.
"""

_MD_TAGS = """
As tags ajudam a **classificar a consultoria** em dimensões que os campos
fixos não cobrem — e depois viram filtros na tabela e insumo para o
score de priorização.

Quatro grupos sugeridos:

**Natureza** — o que a organização é: `fundacao`, `cooperativa`,
`instituto_pesquisa`, `consultoria_privada`, `consultor_individual`

**Serviços** — o que ela faz: `conduz_ensaios`, `dia_de_campo`,
`pesquisa_contratada`, `assistencia_tecnica`, `gestao_agricola`

**Relacionamento** — como está com a Stine: `parceiro_historico`,
`novo_relacionamento`, `porta_aberta_concorrencia`

**Abrangência** — onde atua: `regional`, `multi_uf`, `nacional`

Boas práticas: **reutilize antes de criar** (procure na lista primeiro);
tags novas nascem em minúsculas, sem acento, com `_` no lugar de espaço —
o app formata sozinho. Uma consultoria pode ter quantas tags precisar.
"""


st.title("Informações Consultorias")
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-0.6rem 0 1rem;'>"
    "Base de consultorias — cadastro e consulta</p>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------- dados

try:
    df = ler_aba("consultoria")
except Exception as e:
    st.error("Não foi possível ler a aba `consultoria`.")
    st.exception(e)
    st.stop()

if df.empty:
    st.info("Nenhuma consultoria cadastrada ainda.")
    df = pd.DataFrame(columns=COLS_CONSULTORIA)

for c in COLS_CONSULTORIA:
    if c not in df.columns:
        df[c] = ""
df = df.fillna("")

tags_existentes = sorted({
    t for linha in df["tags"].astype(str)
    for t in linha.split(";") if t.strip()
} | set(TAGS_SUGERIDAS))

try:
    df_atu = ler_aba("consultoria_atuacao").fillna("")
except Exception:
    df_atu = pd.DataFrame(columns=COLS_ATUACAO)

_resp = (
    df_atu[df_atu["dtc_responsavel"].astype(str).str.strip() != ""]
    .groupby(df_atu["consultoria_slug"].astype(str).str.strip())
    ["dtc_responsavel"]
    .apply(lambda s: "; ".join(sorted(set(v.strip() for v in s.astype(str)))))
    .to_dict()
)
df["responsavel"] = df["consultoria_slug"].astype(str).str.strip().map(_resp).fillna("")

try:
    df_inv = ler_aba("investimento").fillna("")
except Exception:
    df_inv = pd.DataFrame()

_mats_por_slug, _obj_por_slug = {}, {}
if not df_inv.empty:
    for _, _r in df_inv.iterrows():
        _s = str(_r.get("consultoria_slug", "")).strip()
        if not _s:
            continue
        _mats_por_slug.setdefault(_s, [])
        for _m in str(_r.get("cultivares", "")).split(";"):
            _m = _m.strip()
            if _m and _m not in _mats_por_slug[_s]:
                _mats_por_slug[_s].append(_m)
        _o = str(_r.get("objetivo", "")).strip()
        if _o:
            _obj_por_slug.setdefault(_s, [])
            if _o not in _obj_por_slug[_s]:
                _obj_por_slug[_s].append(_o)

_slug_col = df["consultoria_slug"].astype(str).str.strip()
df["materiais_inv"] = _slug_col.map(
    lambda s: "; ".join(sorted(_mats_por_slug.get(s, []))))
df["n_materiais"] = _slug_col.map(
    lambda s: len(_mats_por_slug.get(s, [])) or None)
df["objetivos"] = _slug_col.map(
    lambda s: "; ".join(_obj_por_slug.get(s, [])))

# ------------------------------------------------------------ pendências

pendencias = (df["flag"].astype(str).str.strip() != "").sum()
so_pendencias = False
if pendencias:
    c_av, c_tg = st.columns([4, 1.4])
    with c_av:
        st.warning(f"{pendencias} consultoria(s) com pendências para resolver.")
    with c_tg:
        st.write("")
        so_pendencias = st.toggle("Só pendências", key="tg_pend")

# --------------------------------------------------------- busca + cadastro

c_busca, c_uf, c_mun, c_dtc, c_add = st.columns([2.2, 0.6, 1.2, 1.4, 1.1])
with c_busca:
    busca = st.text_input(
        "Buscar", placeholder="Buscar por nome, tag...",
        label_visibility="collapsed",
    )
with c_uf:
    ufs_base = sorted(v for v in df["uf"].astype(str).str.strip().unique() if v)
    f_uf = st.selectbox("UF", ["UF"] + ufs_base, key="f_uf",
                        label_visibility="collapsed")
with c_mun:
    base_mun = df if f_uf == "UF" else df[df["uf"].astype(str).str.strip() == f_uf]
    muns_base = sorted(
        v for v in base_mun["municipio_sede"].astype(str).str.strip().unique() if v
    )
    f_mun = st.selectbox("Município", ["Município"] + muns_base, key="f_mun",
                         label_visibility="collapsed")
with c_dtc:
    dtcs_base = sorted({
        d.strip() for linha in df["responsavel"].astype(str)
        for d in linha.split(";") if d.strip()
    })
    f_dtc = st.selectbox("DTC", ["DTC responsável"] + dtcs_base, key="f_dtc",
                         label_visibility="collapsed")
with c_add:
    if st.button("Adicionar", key="bt_add_cons", type="primary",
                 use_container_width=True):
        st.session_state["abrir_cadastro"] = True

# ------------------------------------------------------------- formulário

@st.dialog("Cadastrar Nova Consultoria", width="large")
def _dialog_cadastro() -> None:
    st.markdown(
        "<p style='font-size:12px;color:#6B7280;margin:-6px 0 10px;'>"
        "Preencha os dados da nova consultoria</p>",
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        secao("Informações Principais")
        c1, c2, c3 = st.columns([2, 0.7, 1.4])
        with c1:
            nome_novo = st.text_input("Consultoria", key="fc_nome",
                                      placeholder="Nome da consultoria")
        with c2:
            uf_nova = st.selectbox("UF (sede)", [""] + UFS, key="fc_uf")
        with c3:
            lista_mun = municipios(uf_nova) if uf_nova else []
            if lista_mun:
                municipio_novo = st.selectbox(
                    "Município (sede)", [""] + lista_mun, key="fc_mun"
                )
            else:
                municipio_novo = st.text_input(
                    "Município (sede)", key="fc_mun_txt",
                    help="Selecione a UF para carregar a lista oficial do IBGE."
                    if not uf_nova else
                    "Lista do IBGE indisponível agora — digite o nome oficial.",
                )

    with st.container(border=True):
        secao("Classificação",
              "Segmentação, foco e times que acessam pela concorrência")
        c4, c5, c6 = st.columns(3)
        with c4:
            seg_nova = st.selectbox(
                "Segmentação", ["", "alta", "media_alta", "media"],
                format_func=lambda v: rotulo(v) if v else "—",
                key="fc_seg",
            )
        with c5:
            foco_novo = st.selectbox(
                "Foco", ["", "tecnico", "comercial"],
                format_func=lambda v: rotulo(v) if v else "—",
                key="fc_foco",
            )
        with c6:
            acessa_novo = st.multiselect(
                "Quem acessa", ["dtc", "comercial", "kam"],
                format_func=rotulo, key="fc_acessa",
                help="Times que acessam esta consultoria pela concorrência.",
                placeholder="Selecione os times",
            )

        c10, c10b, c11, c11b = st.columns([2, 0.18, 1, 0.18])
        with c10:
            tags_sel = st.multiselect(
                "Tags", tags_existentes, format_func=rotulo, key="fc_tags",
                placeholder="Selecione uma ou mais tags",
            )
        with c10b:
            st.write("")
            st.write("")
            estilizar_popover_info("ct_pop_tags_cons", tamanho=34)
            with st.container(key="ct_pop_tags_cons"):
                with st.popover("info", help="Para que servem as tags"):
                    st.markdown(_MD_TAGS)
        with c11:
            tag_nova = st.text_input(
                "Nova tag (opcional)", key="fc_tag_nova",
                placeholder="Ex.: multiplicadora",
            )
        with c11b:
            st.write("")
            st.write("")
            estilizar_popover_info("ct_pop_nova_tag_cons", tamanho=34)
            with st.container(key="ct_pop_nova_tag_cons"):
                with st.popover("info", help="Como criar uma nova tag"):
                    st.markdown(_MD_NOVA_TAG)

    with st.container(border=True):
        secao("Área de Influência", "Área (ha) influenciados")
        c7, c8, c9 = st.columns(3)
        with c7:
            ha_soja_n = st.number_input(
                "Soja", min_value=0, step=1000,
                value=None, key="fc_hasoja",
            )
        with c8:
            ha_milho_n = st.number_input(
                "Milho", min_value=0, step=1000,
                value=None, key="fc_hamilho",
            )
        with c9:
            n_cli = st.number_input(
                "Nº clientes acessados", min_value=0, step=1,
                value=None, key="fc_ncli",
            )

    with st.container(border=True):
        secao("Vínculo e Observações")
        # vínculo com DTC: automático para perfil dtc; seleção para admin/gr
        vinculo = ""
        if u["perfil"] == "dtc" and u.get("dtc_nome"):
            vinculo = u["dtc_nome"]
            st.caption(f"Vínculo de atuação: você ({vinculo}).")
        else:
            try:
                usuarios = ler_aba("usuarios")
                dtcs = sorted(
                    usuarios[
                        (usuarios["perfil"].astype(str).str.strip() == "dtc")
                        & (usuarios["dtc_nome"].astype(str).str.strip() != "")
                    ]["dtc_nome"].astype(str).str.strip().unique()
                )
            except Exception:
                dtcs = []
            vinculo = st.selectbox(
                "DTC responsável pelo vínculo",
                ["— definir depois —"] + dtcs, key="fc_dtc",
            )
            if vinculo == "— definir depois —":
                vinculo = ""

        obs_nova = st.text_area("Observações", height=70, key="fc_obs")

        cadastrar = st.button("Cadastrar consultoria", type="primary",
                              key="fc_btn")

        if cadastrar:
            nome_limpo = texto(nome_novo)
            if len(nome_limpo) < 2:
                st.error("Informe o nome da consultoria.")
            else:
                slug = slugify(nome_limpo)
                slugs = set(df["consultoria_slug"].astype(str))
                nomes = list(df["consultoria"].astype(str))

                similares = []
                if slug in slugs:
                    similares = [df[df["consultoria_slug"] == slug]
                                 ["consultoria"].iloc[0]]
                else:
                    for n in nomes:
                        r = SequenceMatcher(
                            None, dominio(nome_limpo), dominio(n)
                        ).ratio()
                        if r >= 0.82:
                            similares.append(n)

                confirmou = st.session_state.get("fc_confirma_dup", False)
                if similares and not confirmou:
                    st.session_state["fc_dup_pendente"] = similares
                    st.warning(
                        "Já existe algo parecido na base: "
                        + ", ".join(f"**{s}**" for s in similares)
                        + ". Se for a mesma consultoria, use a existente."
                    )
                elif slug in slugs and confirmou:
                    st.error(
                        "O identificador desta consultoria já existe — "
                        "ajuste o nome para diferenciá-la."
                    )
                else:
                    mun_final = texto(municipio_novo)
                    flag_nova = ("completar municipio/uf"
                                 if not (mun_final and uf_nova) else "")
                    todas_tags = list(tags_sel)
                    for t in texto(tag_nova).split(";"):
                        if texto(t):
                            todas_tags.append(t)

                    registro = {
                        "consultoria_slug": slug,
                        "consultoria": nome_limpo,
                        "municipio_sede": mun_final,
                        "uf": uf_nova,
                        "ha_soja": int(ha_soja_n) if ha_soja_n else "",
                        "ha_milho": int(ha_milho_n) if ha_milho_n else "",
                        "n_clientes": int(n_cli) if n_cli else "",
                        "segmentacao": seg_nova,
                        "foco": foco_novo,
                        "quem_acessa": multivalor(acessa_novo),
                        "tags": multivalor(todas_tags),
                        "flag": flag_nova,
                        "obs": texto(obs_nova),
                        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "updated_by": u["email"],
                    }
                    try:
                        append_registro(
                            "consultoria", COLS_CONSULTORIA, registro
                        )
                        if vinculo:
                            append_registro("consultoria_atuacao", COLS_ATUACAO, {
                                "consultoria_slug": slug,
                                "consultoria": nome_limpo,
                                "dtc_responsavel": vinculo,
                                "municipio": mun_final,
                                "uf": uf_nova,
                                "flag": "",
                                "obs_atuacao": "",
                            })
                        for k in list(st.session_state.keys()):
                            if k.startswith("fc_"):
                                st.session_state.pop(k)
                        st.session_state["msg_cons_criada"] = nome_limpo
                        st.rerun()
                    except Exception as e:
                        st.error("Falha ao gravar na planilha.")
                        st.exception(e)

        if st.session_state.get("fc_dup_pendente"):
            st.checkbox(
                "Confirmo que NÃO é a mesma consultoria — cadastrar assim mesmo",
                key="fc_confirma_dup",
            )

if st.session_state.pop("abrir_cadastro", False):
    _dialog_cadastro()

if st.session_state.get("msg_cons_criada"):
    st.success(
        f"Consultoria {st.session_state.pop('msg_cons_criada')} cadastrada."
    )

# ------------------------------------------------------------------- tabela

df_vis = df.copy()
if so_pendencias:
    df_vis = df_vis[df_vis["flag"].astype(str).str.strip() != ""]
if f_uf != "UF":
    df_vis = df_vis[df_vis["uf"].astype(str).str.strip() == f_uf]
if f_mun != "Município":
    df_vis = df_vis[df_vis["municipio_sede"].astype(str).str.strip() == f_mun]
if f_dtc != "DTC responsável":
    df_vis = df_vis[df_vis["responsavel"].astype(str)
                    .str.contains(f_dtc, regex=False, na=False)]
if busca.strip():
    q = busca.strip().lower()
    mascara = pd.Series(False, index=df_vis.index)
    for col in df_vis.columns:
        mascara |= df_vis[col].astype(str).str.lower().str.contains(q, na=False)
    df_vis = df_vis[mascara]

colunas_tab = ["consultoria", "municipio_sede", "uf", "responsavel",
               "segmentacao", "foco", "quem_acessa", "tags",
               "materiais_inv", "n_materiais", "objetivos", "flag"]
tab = df_vis[colunas_tab].copy()
tab["segmentacao"] = tab["segmentacao"].map(rotulo)
tab["foco"] = tab["foco"].map(rotulo)
tab["quem_acessa"] = tab["quem_acessa"].map(rotulo_multi)
tab["tags"] = tab["tags"].map(rotulo_multi)
tab["objetivos"] = tab["objetivos"].map(rotulo_multi)


def _cor_seg(v):
    """Escala sequencial de azul: intensidade = grau, sem semáforo."""
    cores = {"Alta": ("#93C5FD", "#1E3A8A"),
             "Média-Alta": ("#BFDBFE", "#1E40AF"),
             "Média": ("#DBEAFE", "#2563EB")}
    fundo, cor = cores.get(str(v), ("", ""))
    return f"background-color: {fundo}; color: {cor};" if fundo else ""


def _cor_flag(v):
    return ("background-color: #FEF3C7; color: #92400E;"
            if str(v).strip() else "")


_e = tab.style
_ap = _e.map if hasattr(_e, "map") else _e.applymap
estilizado = _ap(_cor_seg, subset=["segmentacao"])
estilizado = (estilizado.map if hasattr(estilizado, "map")
              else estilizado.applymap)(_cor_flag, subset=["flag"])

evento = st.dataframe(
    estilizado,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="tbl_consultorias",
    column_config={
        "consultoria": "Consultoria",
        "municipio_sede": "Município (sede)",
        "uf": "UF",
        "responsavel": "DTC responsável",
        "segmentacao": "Segmentação",
        "foco": "Foco",
        "quem_acessa": "Quem acessa",
        "tags": "Tags",
        "materiais_inv": st.column_config.TextColumn(
            "Materiais (ensaios)",
            help="Materiais presentes nos investimentos desta consultoria"),
        "n_materiais": st.column_config.NumberColumn(
            "Nº materiais", format="%d"),
        "objetivos": st.column_config.TextColumn(
            "Objetivo(s)", help="Objetivos dos ensaios registrados"),
        "flag": "Pendência",
    },
)
st.caption(
    f"{len(df_vis)} de {len(df)} consultorias. "
    "Selecione uma linha para ver e editar."
)

# --------------------------------------------------------- painel de edição

linhas_sel = evento.selection.rows if evento and evento.selection else []

if linhas_sel and linhas_sel[0] < len(df_vis):
    slug_sel = str(df_vis.iloc[linhas_sel[0]]["consultoria_slug"]).strip()
    dados = df[df["consultoria_slug"] == slug_sel].iloc[0]

    # vínculos e permissão (atuação já carregada no topo da página)
    vinc = df_atu[
        df_atu["consultoria_slug"].astype(str).str.strip() == slug_sel
    ]
    dtcs_vinculados = sorted(
        d for d in vinc["dtc_responsavel"].astype(str).str.strip().unique() if d
    )

    pode_editar = eh_admin() or (
        u["perfil"] == "dtc" and u.get("dtc_nome", "") in dtcs_vinculados
    )

    with st.container(border=True):
        _criado = str(dados.get("created_at", "")).strip()
        _editado = str(dados.get("updated_at", "")).strip()
        _por = str(dados.get("updated_by", "")).strip()
        _auditoria = " · ".join(x for x in [
            f"Criado em {_criado}" if _criado else "",
            f"Atualizado em {_editado}" + (f" por {_por}" if _por else "")
            if _editado else "",
        ] if x)
        secao(
            f"Gerenciar — {dados['consultoria']}",
            f"Vínculos: {', '.join(dtcs_vinculados) or 'nenhum DTC vinculado'}"
            + (f" | {_auditoria}" if _auditoria else ""),
        )

        flag_atual = str(dados.get("flag", "")).strip()
        if flag_atual:
            c_fl, c_bt = st.columns([4, 1.2])
            with c_fl:
                st.warning(f"Pendência: {flag_atual}")
            with c_bt:
                st.write("")
                if pode_editar and st.button(
                    "Marcar resolvida", key=f"bt_flag_{slug_sel}",
                    use_container_width=True,
                ):
                    atualizar_registro(
                        "consultoria", "consultoria_slug", slug_sel,
                        {"flag": "",
                         "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                         "updated_by": u["email"]},
                    )
                    st.rerun()

        if not pode_editar:
            st.info(
                "Somente leitura: a edição é dos DTCs vinculados a esta "
                "consultoria e dos administradores."
            )
        else:
            c1, c2, c3 = st.columns([2, 0.7, 1.4])
            with c1:
                nome_ed = st.text_input(
                    "Consultoria", value=dados["consultoria"],
                    key=f"ed_nome_{slug_sel}",
                )
            with c2:
                uf_atual = str(dados["uf"]).strip()
                uf_ed = st.selectbox(
                    "UF (sede)", [""] + UFS,
                    index=([""] + UFS).index(uf_atual)
                    if uf_atual in UFS else 0,
                    key=f"ed_uf_{slug_sel}",
                )
            with c3:
                lista_mun = municipios(uf_ed) if uf_ed else []
                mun_atual = str(dados["municipio_sede"]).strip()
                if lista_mun:
                    opcoes_m = [""] + lista_mun
                    mun_ed = st.selectbox(
                        "Município (sede)", opcoes_m,
                        index=opcoes_m.index(mun_atual)
                        if mun_atual in opcoes_m else 0,
                        key=f"ed_mun_{slug_sel}",
                    )
                else:
                    mun_ed = st.text_input(
                        "Município (sede)", value=mun_atual,
                        key=f"ed_mun_txt_{slug_sel}",
                    )

            c4, c5, c6 = st.columns(3)
            ops_seg = ["", "alta", "media_alta", "media"]
            ops_foco = ["", "tecnico", "comercial"]
            with c4:
                seg_ed = st.selectbox(
                    "Segmentação", ops_seg,
                    index=ops_seg.index(dominio(dados["segmentacao"]))
                    if dominio(dados["segmentacao"]) in ops_seg else 0,
                    format_func=lambda v: rotulo(v) if v else "—",
                    key=f"ed_seg_{slug_sel}",
                )
            with c5:
                foco_ed = st.selectbox(
                    "Foco", ops_foco,
                    index=ops_foco.index(dominio(dados["foco"]))
                    if dominio(dados["foco"]) in ops_foco else 0,
                    format_func=lambda v: rotulo(v) if v else "—",
                    key=f"ed_foco_{slug_sel}",
                )
            with c6:
                acessa_atual = [
                    p for p in str(dados["quem_acessa"]).split(";") if p.strip()
                ]
                acessa_ed = st.multiselect(
                    "Quem acessa", ["dtc", "comercial", "kam"],
                    default=[p for p in acessa_atual
                             if p in ("dtc", "comercial", "kam")],
                    format_func=rotulo, key=f"ed_acessa_{slug_sel}",
                )

            def _num(v):
                try:
                    return int(float(v))
                except (TypeError, ValueError):
                    return None

            c7, c8, c9 = st.columns(3)
            with c7:
                ha_soja_ed = st.number_input(
                    "Soja (ha)", min_value=0, step=1000,
                    value=_num(dados["ha_soja"]), key=f"ed_hasoja_{slug_sel}",
                )
            with c8:
                ha_milho_ed = st.number_input(
                    "Milho (ha)", min_value=0, step=1000,
                    value=_num(dados["ha_milho"]), key=f"ed_hamilho_{slug_sel}",
                )
            with c9:
                ncli_ed = st.number_input(
                    "Nº clientes", min_value=0, step=1,
                    value=_num(dados["n_clientes"]), key=f"ed_ncli_{slug_sel}",
                )

            tags_atuais = [t for t in str(dados["tags"]).split(";") if t.strip()]
            opcoes_tags = sorted(set(tags_existentes) | set(tags_atuais))
            tags_ed = st.multiselect(
                "Tags", opcoes_tags, default=tags_atuais,
                format_func=rotulo, key=f"ed_tags_{slug_sel}",
                placeholder="Selecione uma ou mais tags",
            )
            obs_ed = st.text_area(
                "Observações", value=str(dados["obs"]),
                height=70, key=f"ed_obs_{slug_sel}",
            )

            if st.button("Salvar alterações", type="primary",
                         key=f"ed_salvar_{slug_sel}"):
                registro = {
                    "consultoria": texto(nome_ed) or dados["consultoria"],
                    "municipio_sede": texto(mun_ed),
                    "uf": uf_ed,
                    "ha_soja": int(ha_soja_ed) if ha_soja_ed else "",
                    "ha_milho": int(ha_milho_ed) if ha_milho_ed else "",
                    "n_clientes": int(ncli_ed) if ncli_ed else "",
                    "segmentacao": seg_ed,
                    "foco": foco_ed,
                    "quem_acessa": multivalor(acessa_ed),
                    "tags": multivalor(tags_ed),
                    "obs": texto(obs_ed),
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "updated_by": u["email"],
                }
                atualizar_registro("consultoria", "consultoria_slug",
                                   slug_sel, registro)
                if texto(nome_ed) and texto(nome_ed) != dados["consultoria"]:
                    atualizar_registro(
                        "consultoria_atuacao", "consultoria_slug", slug_sel,
                        {"consultoria": texto(nome_ed)}, todas=True,
                    )
                st.success("Alterações salvas.")
                st.rerun()

            # ------------------------------------------------ vínculos (DTCs)
            st.markdown("---")
            secao("Vínculos de atuação")
            for dtc_v in dtcs_vinculados:
                c_v1, c_v2 = st.columns([4, 1.2])
                with c_v1:
                    st.markdown(
                        f"<p style='margin:6px 0 0;'>{dtc_v}</p>",
                        unsafe_allow_html=True,
                    )
                with c_v2:
                    if st.button("Desvincular", key=f"bt_desv_{slug_sel}_{dtc_v}",
                                 use_container_width=True):
                        excluir_linha("consultoria_atuacao", {
                            "consultoria_slug": slug_sel,
                            "dtc_responsavel": dtc_v,
                        })
                        st.rerun()

            try:
                usuarios = ler_aba("usuarios")
                todos_dtcs = sorted(
                    usuarios[
                        (usuarios["perfil"].astype(str).str.strip() == "dtc")
                        & (usuarios["dtc_nome"].astype(str).str.strip() != "")
                    ]["dtc_nome"].astype(str).str.strip().unique()
                )
            except Exception:
                todos_dtcs = []
            disponiveis = [d for d in todos_dtcs if d not in dtcs_vinculados]
            if disponiveis:
                c_a1, c_a2 = st.columns([3, 1.2])
                with c_a1:
                    novo_dtc = st.selectbox(
                        "Vincular DTC", disponiveis,
                        key=f"sel_vinc_{slug_sel}",
                        label_visibility="collapsed",
                    )
                with c_a2:
                    if st.button("Vincular", key=f"bt_vinc_{slug_sel}",
                                 use_container_width=True):
                        append_registro("consultoria_atuacao", COLS_ATUACAO, {
                            "consultoria_slug": slug_sel,
                            "consultoria": dados["consultoria"],
                            "dtc_responsavel": novo_dtc,
                            "municipio": str(dados["municipio_sede"]),
                            "uf": str(dados["uf"]),
                            "flag": "",
                            "obs_atuacao": "",
                        })
                        st.rerun()

        # -------------------------------------------- investimentos (leitura)
        if not df_inv.empty:
            meus_inv = df_inv[
                df_inv["consultoria_slug"].astype(str).str.strip() == slug_sel
            ]
            if not meus_inv.empty:
                with st.expander(f"Investimentos ({len(meus_inv)})"):
                    cols_i = [c for c in
                              ["id_registro", "safra", "variante_ensaio",
                               "cultura", "cultivares", "objetivo",
                               "valor_ensaio_brl", "valor_evento_brl",
                               "status"]
                              if c in meus_inv.columns]
                    st.dataframe(
                        meus_inv[cols_i], use_container_width=True,
                        hide_index=True,
                        column_config={
                            "id_registro": "ID", "safra": "Safra",
                            "variante_ensaio": "Variante",
                            "cultura": "Cultura",
                            "cultivares": "Materiais",
                            "objetivo": "Objetivo",
                            "valor_ensaio_brl": "Ensaio (R$)",
                            "valor_evento_brl": "Evento (R$)",
                            "status": "Status",
                        },
                    )

        # ------------------------------------------------- contatos (leitura)
        try:
            contatos = ler_aba("consultoria_contato").fillna("")
            meus = contatos[
                contatos["consultoria_slug"].astype(str).str.strip() == slug_sel
            ]
            if not meus.empty:
                with st.expander(f"Contatos ({len(meus)})"):
                    st.dataframe(
                        meus[["nome", "cargo", "telefone", "email"]],
                        use_container_width=True, hide_index=True,
                    )
        except Exception:
            pass
