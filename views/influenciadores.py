# -*- coding: utf-8 -*-
"""
views/influenciadores.py — Influenciadores.

Mesmo padrão da página de consultorias: filtros + tabela + cadastro em
modal + painel de edição com pendências (flags) e trilha de auditoria.
Permissão: dtc e admin editam; gr visualiza.
Vínculo opcional com consultoria da base via consultoria_slug.
"""

from datetime import datetime

import pandas as pd
import streamlit as st

from src.auth import requer_login, usuario_atual, eh_admin
from src.sheets import ler_aba, append_registro, atualizar_registro
from src.formatos import (
    texto, dominio, rotulo, rotulo_multi, multivalor,
    telefone as fmt_telefone,
)
from src.ibge import UFS, municipios
from src.estilo import (
    aplicar_estilo_formularios, secao, botao_info, estilizar_popover_info,
)

requer_login()
aplicar_estilo_formularios()
u = usuario_atual()

PODE_EDITAR = u["perfil"] in ("dtc", "admin")

COLS_INFLUENCIADOR = [
    "nome", "atuacao", "especialidade", "bu", "area_atuacao",
    "instituicao", "consultoria_slug", "municipio", "uf",
    "telefone", "email", "camisa", "culturas_potencial", "n_clientes",
    "tags", "flag", "obs",
    "created_at", "updated_at", "updated_by",
]
ATUACOES = ["consultor", "influenciador", "pesquisador"]
CAMISAS = ["", "PP", "P", "M", "G", "GG", "XGG", "P FEM", "M FEM", "G FEM"]
CULTURAS = ["soja", "milho", "feijao", "algodao"]
_MD_TAGS = """
As tags classificam o **tipo de influência** da pessoa — o que os campos
fixos não capturam — e viram filtros na tabela e insumo para priorização
em lançamentos.

Três grupos sugeridos:

**Perfil de influência** — como a pessoa influencia: `formador_opiniao`,
`palestrante`, `midias_sociais`, `referencia_regional`

**Atividades** — o que ela faz: `conduz_ensaios`, `dia_de_campo`,
`publica_artigos`

**Relacionamento** — como está com a Stine: `parceiro_historico`,
`novo_relacionamento`, `embaixador_potencial`

Boas práticas: **reutilize antes de criar**; tags novas nascem curtas e
genéricas (`youtuber`, não `canal de soja com 50 mil inscritos` — detalhe
é papel das Observações); um conceito por tag — precisa de dois, crie
duas separadas por `;`. O formato o app resolve: "Mídias Sociais" vira
`midias_sociais`.
"""


@st.dialog("Para que servem as tags")
def _modal_tags() -> None:
    st.markdown(_MD_TAGS)


TAGS_SUGERIDAS = [
    # perfil de influência
    "formador_opiniao", "palestrante", "midias_sociais", "referencia_regional",
    # atividades
    "conduz_ensaios", "dia_de_campo", "publica_artigos",
    # relacionamento com a Stine
    "parceiro_historico", "novo_relacionamento", "embaixador_potencial",
]


def _parse_culturas(v: str) -> dict:
    """'soja:15000;milho:1000' -> {'soja': 15000, 'milho': 1000}."""
    out = {}
    for par in str(v or "").split(";"):
        if not par.strip():
            continue
        cultura, _, ha = par.partition(":")
        try:
            out[dominio(cultura)] = int(float(ha))
        except (TypeError, ValueError):
            out[dominio(cultura)] = None
    return out


def _monta_culturas(valores: dict) -> str:
    """{'soja': 15000, ...} -> 'soja:15000;...' (ignora vazios)."""
    pares = []
    for c in CULTURAS:
        ha = valores.get(c)
        if ha:
            pares.append(f"{c}:{int(ha)}")
    return ";".join(pares)


def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


st.title("Influenciadores")
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-0.6rem 0 1rem;'>"
    "Consultores, influenciadores e pesquisadores — cadastro e consulta</p>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------- dados

try:
    df = ler_aba("influenciador")
except Exception as e:
    st.error("Não foi possível ler a aba `influenciador`.")
    st.exception(e)
    st.stop()

if df.empty:
    df = pd.DataFrame(columns=COLS_INFLUENCIADOR)
for c in COLS_INFLUENCIADOR:
    if c not in df.columns:
        df[c] = ""
df = df.fillna("")

tags_existentes = sorted({
    t for linha in df["tags"].astype(str)
    for t in linha.split(";") if t.strip()
} | set(TAGS_SUGERIDAS))

try:
    df_cons = ler_aba("consultoria").fillna("")
    consultorias_base = dict(
        zip(df_cons["consultoria"], df_cons["consultoria_slug"])
    )
except Exception:
    consultorias_base = {}

# ------------------------------------------------------------ pendências

ESSENCIAIS = {
    # todos os campos preenchíveis contam para o protótipo;
    # se gerar ruído, enxugue esta lista
    "especialidade": "especialidade",
    "instituicao": "instituição",
    "municipio": "município",
    "uf": "UF",
    "telefone": "telefone",
    "email": "e-mail",
    "camisa": "camisa",
    "culturas_potencial": "potencial por cultura",
    "n_clientes": "nº clientes",
    "tags": "tags",
}


def _completude(r) -> str:
    faltam = [nome for campo, nome in ESSENCIAIS.items()
              if not str(r.get(campo, "")).strip()]
    return ("completar: " + ", ".join(faltam)) if faltam else ""


df["pend_completude"] = df.apply(_completude, axis=1)
df["pend_total"] = df.apply(
    lambda r: "; ".join(x for x in [str(r["flag"]).strip(),
                                    r["pend_completude"]] if x),
    axis=1,
)

pendencias = (df["pend_total"].astype(str).str.strip() != "").sum()
so_pendencias = False
if pendencias:
    c_av, c_tg = st.columns([4, 1.4])
    with c_av:
        st.warning(f"{pendencias} influenciador(es) com pendências para resolver.")
    with c_tg:
        st.write("")
        so_pendencias = st.toggle("Só pendências", key="tg_pend_inf")

# ------------------------------------------------------------------ modal

@st.dialog("Cadastrar Novo Influenciador", width="large")
def _dialog_cadastro() -> None:
    st.markdown(
        "<p style='font-size:12px;color:#6B7280;margin:-6px 0 10px;'>"
        "Preencha os dados do novo influenciador</p>",
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        secao("Informações Principais")
        c1, c2 = st.columns([2, 1])
        with c1:
            nome_n = st.text_input("Nome", key="fi_nome",
                                   placeholder="Nome completo")
        with c2:
            atuacao_n = st.selectbox("Atuação", ATUACOES,
                                     format_func=rotulo, key="fi_atuacao")
        c3, c4, c5 = st.columns([2, 0.7, 1.4])
        with c3:
            espec_n = st.text_input("Especialidade", key="fi_espec",
                                    placeholder="Ex.: fitopatologia")
        with c4:
            uf_n = st.selectbox("UF", [""] + UFS, key="fi_uf")
        with c5:
            lista_mun = municipios(uf_n) if uf_n else []
            if lista_mun:
                mun_n = st.selectbox("Município", [""] + lista_mun,
                                     key="fi_mun")
            else:
                mun_n = st.text_input("Município", key="fi_mun_txt")

    with st.container(border=True):
        secao("Instituição",
              "Se for consultoria da base, selecione para vincular")
        c6, c7 = st.columns(2)
        with c6:
            cons_sel = st.selectbox(
                "Consultoria da base (opcional)",
                ["— não é da base —"] + sorted(consultorias_base),
                key="fi_cons",
            )
        with c7:
            inst_livre = st.text_input(
                "Instituição / empresa (se não for da base)",
                key="fi_inst", disabled=cons_sel != "— não é da base —",
            )

    with st.container(border=True):
        secao("Contato")
        c8, c9, c10 = st.columns([1.4, 1.6, 0.8])
        with c8:
            tel_n = st.text_input("Telefone", key="fi_tel",
                                  placeholder="(DD) 99999-9999")
        with c9:
            email_n = st.text_input("E-mail", key="fi_email")
        with c10:
            camisa_n = st.selectbox("Camisa", CAMISAS, key="fi_camisa")

    with st.container(border=True):
        secao("Potencial", "Área (ha) de influência por cultura e clientes")
        cols = st.columns(len(CULTURAS) + 1)
        pot = {}
        for col, cult in zip(cols, CULTURAS):
            with col:
                pot[cult] = st.number_input(
                    rotulo(cult), min_value=0, step=1000, value=None,
                    key=f"fi_pot_{cult}",
                )
        with cols[-1]:
            ncli_n = st.number_input(
                "Nº clientes", min_value=0, step=1, value=None,
                key="fi_ncli",
            )

    c_t1, c_t1b, c_t2 = st.columns([2, 0.25, 1])
    with c_t1:
        tags_n = st.multiselect(
            "Tags", tags_existentes, format_func=rotulo, key="fi_tags",
            placeholder="Selecione uma ou mais tags",
        )
    with c_t1b:
        st.write("")
        st.write("")
        estilizar_popover_info("ct_pop_tags_inf", tamanho=34)
        with st.container(key="ct_pop_tags_inf"):
            with st.popover("info", help="Para que servem as tags"):
                st.markdown(_MD_TAGS)
    with c_t2:
        tag_nova_n = st.text_input(
            "Nova tag (opcional)", key="fi_tag_nova",
            placeholder="Ex.: youtuber",
            help="Múltiplas novas: separe por ';'.",
        )

    obs_n = st.text_area("Observações", height=70, key="fi_obs")

    if st.button("Cadastrar influenciador", type="primary", key="fi_btn"):
        nome_limpo = texto(nome_n)
        if len(nome_limpo) < 2:
            st.error("Informe o nome.")
            return
        ja_existe = (
            df["nome"].astype(str).str.strip().str.lower()
            == nome_limpo.lower()
        ).any()
        if ja_existe and not st.session_state.get("fi_confirma_dup"):
            st.warning(
                f"Já existe **{nome_limpo}** na base. Se for outra pessoa, "
                "confirme abaixo."
            )
            st.checkbox("Confirmo que é outra pessoa", key="fi_confirma_dup")
            return

        tel_fmt, tel_prob = fmt_telefone(tel_n)
        if tel_prob:
            st.error(f"Telefone não reconhecido: {tel_prob}. "
                     "Use (DD) 99999-9999.")
            return

        if cons_sel != "— não é da base —":
            instituicao, slug = cons_sel, consultorias_base[cons_sel]
        else:
            instituicao, slug = texto(inst_livre), ""

        registro = {
            "nome": nome_limpo.title(),
            "atuacao": atuacao_n,
            "especialidade": dominio(espec_n).replace("_", " "),
            "bu": "",
            "area_atuacao": uf_n.lower() if uf_n else "",
            "instituicao": instituicao,
            "consultoria_slug": slug,
            "municipio": texto(mun_n),
            "uf": uf_n,
            "telefone": tel_fmt,
            "email": texto(email_n).lower(),
            "camisa": camisa_n,
            "culturas_potencial": _monta_culturas(pot),
            "n_clientes": int(ncli_n) if ncli_n else "",
            "tags": multivalor(
                list(tags_n) + [t for t in texto(tag_nova_n).split(";")
                                if texto(t)]
            ),
            "flag": "",
            "obs": texto(obs_n),
            "created_at": _agora(),
            "updated_at": _agora(),
            "updated_by": u["email"],
        }
        try:
            append_registro("influenciador", COLS_INFLUENCIADOR, registro)
            for k in list(st.session_state.keys()):
                if k.startswith("fi_"):
                    st.session_state.pop(k)
            st.session_state["msg_inf_criado"] = nome_limpo.title()
            st.rerun()
        except Exception as e:
            st.error("Falha ao gravar na planilha.")
            st.exception(e)


# ------------------------------------------------------------------ filtros

c_busca, c_atu, c_uf, c_add = st.columns([2.4, 1.2, 0.7, 1.1])
with c_busca:
    busca = st.text_input(
        "Buscar", placeholder="Buscar por nome, instituição...",
        label_visibility="collapsed", key="f_busca_inf",
    )
with c_atu:
    f_atu = st.selectbox("Atuação", ["Atuação"] + ATUACOES,
                         format_func=lambda v: rotulo(v) if v != "Atuação" else v,
                         key="f_atu_inf", label_visibility="collapsed")
with c_uf:
    ufs_base = sorted(v for v in df["uf"].astype(str).str.strip().unique() if v)
    f_uf = st.selectbox("UF", ["UF"] + ufs_base, key="f_uf_inf",
                        label_visibility="collapsed")
with c_add:
    if PODE_EDITAR and st.button("Adicionar", key="bt_add_inf",
                                 type="primary", use_container_width=True):
        st.session_state["abrir_cad_inf"] = True

if st.session_state.pop("abrir_cad_inf", False):
    _dialog_cadastro()

if st.session_state.get("msg_inf_criado"):
    st.success(f"Influenciador {st.session_state.pop('msg_inf_criado')} cadastrado.")

# ------------------------------------------------------------------- tabela

df_vis = df.copy()
if so_pendencias:
    df_vis = df_vis[df_vis["pend_total"].astype(str).str.strip() != ""]
if f_atu != "Atuação":
    df_vis = df_vis[df_vis["atuacao"].astype(str).str.strip() == f_atu]
if f_uf != "UF":
    df_vis = df_vis[df_vis["uf"].astype(str).str.strip() == f_uf]
if busca.strip():
    q = busca.strip().lower()
    mascara = pd.Series(False, index=df_vis.index)
    for col in df_vis.columns:
        mascara |= df_vis[col].astype(str).str.lower().str.contains(q, na=False)
    df_vis = df_vis[mascara]

def _potencial_total(v) -> int:
    return sum(ha for ha in _parse_culturas(v).values() if ha)


def _potencial_cultura(v, cultura) -> int | None:
    return _parse_culturas(v).get(cultura) or None


df_vis = df_vis.assign(
    potencial_soja=df_vis["culturas_potencial"].map(
        lambda v: _potencial_cultura(v, "soja")),
    potencial_milho=df_vis["culturas_potencial"].map(
        lambda v: _potencial_cultura(v, "milho")),
    potencial_ha=df_vis["culturas_potencial"].map(_potencial_total),
)

colunas_tab = ["nome", "atuacao", "especialidade", "instituicao",
               "municipio", "uf", "potencial_soja", "potencial_milho",
               "potencial_ha", "n_clientes", "tags", "telefone", "flag"]
tab = df_vis[colunas_tab].copy()
tab["flag"] = df_vis["pend_total"]
tab["atuacao"] = tab["atuacao"].map(rotulo)
tab["tags"] = tab["tags"].map(rotulo_multi)


def _cor_flag(v):
    return ("background-color: #FEF3C7; color: #92400E;"
            if str(v).strip() else "")


_e = tab.style
_ap = _e.map if hasattr(_e, "map") else _e.applymap
estilizado = _ap(_cor_flag, subset=["flag"])

evento = st.dataframe(
    estilizado,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="tbl_influenciadores",
    column_config={
        "nome": "Nome", "atuacao": "Atuação",
        "especialidade": "Especialidade", "instituicao": "Instituição",
        "municipio": "Município", "uf": "UF",
        "potencial_soja": st.column_config.NumberColumn(
            "Soja (ha)", format="localized",
            help="Área de influência em soja",
        ),
        "potencial_milho": st.column_config.NumberColumn(
            "Milho (ha)", format="localized",
            help="Área de influência em milho",
        ),
        "potencial_ha": st.column_config.NumberColumn(
            "Total (ha)", format="localized",
            help="Soma de todas as culturas (inclui feijão/algodão)",
        ),
        "n_clientes": st.column_config.NumberColumn(
            "Nº clientes", format="localized",
            help="Clientes acessados pelo influenciador",
        ),
        "tags": "Tags", "telefone": "Telefone", "flag": "Pendência",
    },
)
st.caption(f"{len(df_vis)} de {len(df)} influenciadores. "
           "Selecione uma linha para ver e editar.")

# --------------------------------------------------------- painel de edição

linhas_sel = evento.selection.rows if evento and evento.selection else []

if linhas_sel and linhas_sel[0] < len(df_vis):
    nome_sel = str(df_vis.iloc[linhas_sel[0]]["nome"]).strip()
    dados = df[df["nome"].astype(str).str.strip() == nome_sel].iloc[0]

    with st.container(border=True):
        _criado = str(dados.get("created_at", "")).strip()
        _editado = str(dados.get("updated_at", "")).strip()
        _por = str(dados.get("updated_by", "")).strip()
        _aud = " · ".join(x for x in [
            f"Criado em {_criado}" if _criado else "",
            f"Atualizado em {_editado}" + (f" por {_por}" if _por else "")
            if _editado else "",
        ] if x)
        secao(f"Gerenciar — {nome_sel}",
              (dados["instituicao"] or "Independente")
              + (f" | {_aud}" if _aud else ""))

        completude_atual = str(dados.get("pend_completude", "")).strip()
        if completude_atual:
            st.info(
                f"Campos a {completude_atual} — preencha abaixo e salve; "
                "esta pendência se resolve sozinha."
            )

        flag_atual = str(dados.get("flag", "")).strip()
        if flag_atual:
            c_fl, c_bt = st.columns([4, 1.2])
            with c_fl:
                st.warning(f"Pendência: {flag_atual}")
            with c_bt:
                st.write("")
                if PODE_EDITAR and st.button(
                    "Marcar resolvida", key=f"bt_flag_inf_{nome_sel}",
                    use_container_width=True,
                ):
                    atualizar_registro(
                        "influenciador", "nome", nome_sel,
                        {"flag": "", "updated_at": _agora(),
                         "updated_by": u["email"]},
                    )
                    st.rerun()

        if not PODE_EDITAR:
            st.info("Somente leitura para o seu perfil.")
        else:
            c1, c2 = st.columns([2, 1])
            with c1:
                nome_ed = st.text_input("Nome", value=dados["nome"],
                                        key=f"ei_nome_{nome_sel}")
            with c2:
                atu_atual = dominio(dados["atuacao"])
                atu_ed = st.selectbox(
                    "Atuação", ATUACOES,
                    index=ATUACOES.index(atu_atual)
                    if atu_atual in ATUACOES else 0,
                    format_func=rotulo, key=f"ei_atu_{nome_sel}",
                )

            c3, c4, c5 = st.columns([2, 0.7, 1.4])
            with c3:
                espec_ed = st.text_input(
                    "Especialidade", value=dados["especialidade"],
                    key=f"ei_espec_{nome_sel}",
                )
            with c4:
                uf_atual = str(dados["uf"]).strip()
                uf_ed = st.selectbox(
                    "UF", [""] + UFS,
                    index=([""] + UFS).index(uf_atual)
                    if uf_atual in UFS else 0,
                    key=f"ei_uf_{nome_sel}",
                )
            with c5:
                lista_mun = municipios(uf_ed) if uf_ed else []
                mun_atual = str(dados["municipio"]).strip()
                if lista_mun:
                    ops_m = [""] + lista_mun
                    mun_ed = st.selectbox(
                        "Município", ops_m,
                        index=ops_m.index(mun_atual)
                        if mun_atual in ops_m else 0,
                        key=f"ei_mun_{nome_sel}",
                    )
                else:
                    mun_ed = st.text_input("Município", value=mun_atual,
                                           key=f"ei_mun_txt_{nome_sel}")

            ops_cons = ["— não é da base —"] + sorted(consultorias_base)
            cons_atual = next(
                (n for n, s in consultorias_base.items()
                 if s == str(dados["consultoria_slug"]).strip()),
                "— não é da base —",
            )
            c6, c7 = st.columns(2)
            with c6:
                cons_ed = st.selectbox(
                    "Consultoria da base", ops_cons,
                    index=ops_cons.index(cons_atual),
                    key=f"ei_cons_{nome_sel}",
                )
            with c7:
                inst_ed = st.text_input(
                    "Instituição (se não for da base)",
                    value=dados["instituicao"]
                    if cons_atual == "— não é da base —" else "",
                    disabled=cons_ed != "— não é da base —",
                    key=f"ei_inst_{nome_sel}",
                )

            c8, c9, c10 = st.columns([1.4, 1.6, 0.8])
            with c8:
                tel_ed = st.text_input("Telefone", value=dados["telefone"],
                                       key=f"ei_tel_{nome_sel}")
            with c9:
                email_ed = st.text_input("E-mail", value=dados["email"],
                                         key=f"ei_email_{nome_sel}")
            with c10:
                cam_atual = str(dados["camisa"]).strip().upper()
                camisa_ed = st.selectbox(
                    "Camisa", CAMISAS,
                    index=CAMISAS.index(cam_atual)
                    if cam_atual in CAMISAS else 0,
                    key=f"ei_camisa_{nome_sel}",
                )

            pot_atual = _parse_culturas(dados["culturas_potencial"])
            secao("Potencial", "Área (ha) por cultura e clientes")
            cols = st.columns(len(CULTURAS) + 1)
            pot_ed = {}
            for col, cult in zip(cols, CULTURAS):
                with col:
                    pot_ed[cult] = st.number_input(
                        rotulo(cult), min_value=0, step=1000,
                        value=pot_atual.get(cult),
                        key=f"ei_pot_{cult}_{nome_sel}",
                    )
            with cols[-1]:
                def _num(v):
                    try:
                        return int(float(v))
                    except (TypeError, ValueError):
                        return None
                ncli_ed = st.number_input(
                    "Nº clientes", min_value=0, step=1,
                    value=_num(dados["n_clientes"]),
                    key=f"ei_ncli_{nome_sel}",
                )

            tags_atuais = [t for t in str(dados["tags"]).split(";")
                           if t.strip()]
            c_te1, c_te2 = st.columns([4, 0.25])
            with c_te1:
                tags_ed = st.multiselect(
                    "Tags", sorted(set(tags_existentes) | set(tags_atuais)),
                    default=tags_atuais, format_func=rotulo,
                    key=f"ei_tags_{nome_sel}",
                    placeholder="Selecione uma ou mais tags",
                )
            with c_te2:
                st.write("")
                st.write("")
                if botao_info("bt_info_tags_inf",
                              "Para que servem as tags", tamanho=34):
                    _modal_tags()

            obs_ed = st.text_area("Observações", value=str(dados["obs"]),
                                  height=70, key=f"ei_obs_{nome_sel}")

            if st.button("Salvar alterações", type="primary",
                         key=f"ei_salvar_{nome_sel}"):
                tel_fmt, tel_prob = fmt_telefone(tel_ed)
                if tel_prob:
                    st.error(f"Telefone não reconhecido: {tel_prob}.")
                else:
                    if cons_ed != "— não é da base —":
                        inst_final = cons_ed
                        slug_final = consultorias_base[cons_ed]
                    else:
                        inst_final, slug_final = texto(inst_ed), ""
                    atualizar_registro("influenciador", "nome", nome_sel, {
                        "nome": texto(nome_ed) or dados["nome"],
                        "atuacao": atu_ed,
                        "especialidade": dominio(espec_ed).replace("_", " "),
                        "instituicao": inst_final,
                        "consultoria_slug": slug_final,
                        "municipio": texto(mun_ed),
                        "uf": uf_ed,
                        "telefone": tel_fmt,
                        "email": texto(email_ed).lower(),
                        "camisa": camisa_ed,
                        "culturas_potencial": _monta_culturas(pot_ed),
                        "n_clientes": int(ncli_ed) if ncli_ed else "",
                        "tags": multivalor(tags_ed),
                        "obs": texto(obs_ed),
                        "updated_at": _agora(),
                        "updated_by": u["email"],
                    })
                    st.success("Alterações salvas.")
                    st.rerun()
