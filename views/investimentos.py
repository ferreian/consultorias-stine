# -*- coding: utf-8 -*-
"""
views/investimentos.py — Investimentos.

Carteira de ensaios/eventos por consultoria e safra: filtros + totais +
tabela + lançamento em modal + painel de edição.
Permissão: DTC edita os registros dele; admin edita tudo; GR visualiza.
Registro operacional atualizável com trilha de auditoria (created/updated).
"""

from datetime import datetime

import pandas as pd
import streamlit as st

from src.auth import requer_login, usuario_atual, eh_admin
from src.sheets import ler_aba, append_registro, atualizar_registro
from src.formatos import texto, dominio, rotulo, rotulo_multi, multivalor
from src.ibge import UFS, municipios
from src.estilo import (
    aplicar_estilo_formularios, secao, estilizar_popover_info,
)

requer_login()
aplicar_estilo_formularios()
u = usuario_atual()

COLS_INVESTIMENTO = [
    "id_registro", "origem", "safra", "consultoria_slug", "consultoria",
    "variante_ensaio", "dtc_responsavel", "gr", "municipio", "uf",
    "cultura", "cultivares", "objetivo", "valor_ensaio_brl", "valor_evento_brl",
    "status", "contrato", "pagamento", "resultado_entregue",
    "flag", "obs", "created_at", "updated_at", "updated_by",
]
STATUS = ["cotando", "planejado", "plantado", "semeado", "colhido", "pendente"]
PAGAMENTOS = ["", "pago", "parcial", "nao_pago", "gratuito", "pendente"]
SIM_NAO = ["", "sim", "nao", "parcial"]
CULTURAS = ["soja", "milho_safrinha", "milho_verao"]
OBJETIVOS_SUGERIDOS = [
    "posicionamento_regional", "lancamento_de_material",
    "vitrine_tecnologica", "densidade_populacao", "epoca_semeadura",
    "comparativo_concorrencia", "manejo_defensivos", "geracao_de_dados",
    "dia_de_campo", "relacionamento",
]
_MD_OBJETIVOS = """
O objetivo classifica **para que o ensaio existe** — e depois vira filtro
e insumo do retorno (um ensaio de posicionamento se avalia diferente de
um dia de campo).

**Reutilize antes de criar**: objetivos compartilhados filtram; variações
soltas não. Precisa de um novo? Escreva curto e genérico no campo ao lado
(`tolerancia_seca`, não `ver se aguenta o veranico de janeiro` — detalhe
de caso é papel das Observações). Vários novos: separe por `;`.
O formato o app resolve (minúsculas, sem acento, `_`).
"""


def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _brl(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    return ("R$ " + f"{f:,.0f}").replace(",", ".")


st.title("Investimentos")
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-0.6rem 0 1rem;'>"
    "Ensaios e eventos por consultoria e safra</p>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------- dados

try:
    df = ler_aba("investimento")
except Exception as e:
    st.error("Não foi possível ler a aba `investimento`.")
    st.exception(e)
    st.stop()

if df.empty:
    df = pd.DataFrame(columns=COLS_INVESTIMENTO)
for c in COLS_INVESTIMENTO:
    if c not in df.columns:
        df[c] = ""
df = df.fillna("")

try:
    df_cons = ler_aba("consultoria").fillna("")
    consultorias_base = dict(
        zip(df_cons["consultoria"], df_cons["consultoria_slug"])
    )
    sede_por_slug = {
        r["consultoria_slug"]: (r["municipio_sede"], r["uf"])
        for _, r in df_cons.iterrows()
    }
except Exception:
    consultorias_base, sede_por_slug = {}, {}

try:
    usuarios = ler_aba("usuarios").fillna("")
    lista_dtcs = sorted(
        usuarios[
            (usuarios["perfil"].astype(str).str.strip() == "dtc")
            & (usuarios["dtc_nome"].astype(str).str.strip() != "")
        ]["dtc_nome"].astype(str).str.strip().unique()
    )
    lista_grs = sorted(
        usuarios[
            (usuarios["perfil"].astype(str).str.strip() == "gr")
            & (usuarios["dtc_nome"].astype(str).str.strip() != "")
        ]["dtc_nome"].astype(str).str.strip().unique()
    )
except Exception:
    lista_dtcs, lista_grs = [], []

try:
    df_mat = ler_aba("material").fillna("")
    df_mat.columns = [str(c).strip().lower() for c in df_mat.columns]
    materiais_por_cultura = {}
    depara_material = {}
    canonicos = []
    for _, m in df_mat.iterrows():
        mat = str(m["material"]).strip()
        canon = str(m.get("depara", "")).strip() or mat
        if not mat:
            continue
        if canon.upper() != mat.upper():
            # linha de grafia errada: só alimenta a tradução
            depara_material[mat.upper()] = canon
            continue
        canonicos.append(mat)
        for c in str(m["culturas"]).split(";"):
            materiais_por_cultura.setdefault(c.strip(), []).append(mat)
    todos_materiais = sorted(canonicos)
except Exception:
    materiais_por_cultura, todos_materiais, depara_material = {}, [], {}


def _canoniza_material(m: str) -> str:
    """Aplica o dePara do catálogo a um material gravado."""
    m = str(m).strip()
    return depara_material.get(m.upper(), m)

safras_base = sorted(
    (v for v in df["safra"].astype(str).str.strip().unique() if v),
    reverse=True,
)

# ------------------------------------------------------------ pendências

pendencias = (df["flag"].astype(str).str.strip() != "").sum()
so_pendencias = False
if pendencias:
    c_av, c_tg = st.columns([4, 1.4])
    with c_av:
        st.warning(f"{pendencias} registro(s) com pendências para resolver.")
    with c_tg:
        st.write("")
        so_pendencias = st.toggle("Só pendências", key="tg_pend_inv")

# ------------------------------------------------------------------ modal


def _proximo_id(safra: str) -> str:
    """'2026/27' -> prefixo '2627'; sequência = maior existente + 1."""
    pref = safra[2:4] + safra[-2:]
    existentes = df[df["safra"] == safra]["id_registro"].astype(str)
    seqs = []
    for v in existentes:
        try:
            seqs.append(int(v.split("-")[-1]))
        except (ValueError, IndexError):
            pass
    return f"{pref}-{(max(seqs) + 1) if seqs else 1:03d}"


@st.dialog("Lançar Investimento", width="large")
def _dialog_lancar() -> None:
    st.markdown(
        "<p style='font-size:12px;color:#6B7280;margin:-6px 0 10px;'>"
        "Registre um novo ensaio ou evento</p>",
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        secao("Identificação")
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            cons_sel = st.selectbox(
                "Consultoria", sorted(consultorias_base), key="fv_cons"
            )
        with c2:
            safra_atual = safras_base[0] if safras_base else "2026/27"
            safra_n = st.selectbox(
                "Safra",
                sorted({safra_atual, "2026/27", "2027/28"}, reverse=True),
                key="fv_safra",
            )
        with c3:
            variante_n = st.text_input(
                "Variante do ensaio (opcional)", key="fv_var",
                placeholder="Ex.: População, KGL",
            )

        slug_sel = consultorias_base.get(cons_sel, "")
        sede_m, sede_uf = sede_por_slug.get(slug_sel, ("", ""))
        c4, c5 = st.columns([0.7, 1.4])
        with c4:
            uf_n = st.selectbox(
                "UF", [""] + UFS,
                index=([""] + UFS).index(sede_uf) if sede_uf in UFS else 0,
                key="fv_uf",
            )
        with c5:
            lista_mun = municipios(uf_n) if uf_n else []
            if lista_mun:
                ops_m = [""] + lista_mun
                mun_n = st.selectbox(
                    "Município", ops_m,
                    index=ops_m.index(sede_m) if sede_m in ops_m else 0,
                    key="fv_mun",
                )
            else:
                mun_n = st.text_input("Município", value=sede_m,
                                      key="fv_mun_txt")

    with st.container(border=True):
        secao("Ensaio")
        c6, c7, c7b = st.columns([1, 1.6, 1.2])
        with c6:
            cultura_n = st.selectbox("Cultura", CULTURAS,
                                     format_func=rotulo, key="fv_cultura")
        with c7:
            ops_mat = materiais_por_cultura.get(cultura_n, todos_materiais)
            cultivares_n = st.multiselect(
                "Materiais", ops_mat, key="fv_cultivares",
                placeholder="Selecione do catálogo",
            )
        with c7b:
            solicitar_n = st.text_input(
                "Não achou? Solicite", key="fv_solicitar",
                placeholder="Ex.: 85KA10",
                help="O material solicitado vira pendência para o "
                     "administrador cadastrar no catálogo.",
            )
        objetivos_existentes = sorted({
            o.strip() for linha in df["objetivo"].astype(str)
            for o in linha.split(";") if o.strip()
        } | set(OBJETIVOS_SUGERIDOS))
        c_o1, c_o1b, c_o2 = st.columns([2, 0.25, 1])
        with c_o1:
            objetivo_n = st.multiselect(
                "Objetivo do ensaio", objetivos_existentes,
                format_func=rotulo, key="fv_objetivo",
                placeholder="Selecione um ou mais objetivos",
            )
        with c_o1b:
            st.write("")
            st.write("")
            estilizar_popover_info("ct_pop_obj_inv", tamanho=34)
            with st.container(key="ct_pop_obj_inv"):
                with st.popover("info", help="Para que serve o objetivo"):
                    st.markdown(_MD_OBJETIVOS)
        with c_o2:
            objetivo_novo_n = st.text_input(
                "Novo objetivo (opcional)", key="fv_obj_novo",
                placeholder="Ex.: tolerancia_seca",
            )
        c8, c9 = st.columns(2)
        with c8:
            valor_ensaio_n = st.number_input(
                "Valor do ensaio (R$)", min_value=0.0, step=1000.0,
                value=None, key="fv_vensaio",
            )
        with c9:
            valor_evento_n = st.number_input(
                "Valor dia de campo / evento (R$)", min_value=0.0,
                step=1000.0, value=None, key="fv_vevento",
            )

    with st.container(border=True):
        secao("Situação")
        c10, c11, c12, c13 = st.columns(4)
        with c10:
            status_n = st.selectbox("Status", STATUS, format_func=rotulo,
                                    key="fv_status")
        with c11:
            contrato_n = st.selectbox("Contrato", SIM_NAO,
                                      format_func=lambda v: rotulo(v) if v else "—",
                                      key="fv_contrato")
        with c12:
            pagamento_n = st.selectbox("Pagamento", PAGAMENTOS,
                                       format_func=lambda v: rotulo(v) if v else "—",
                                       key="fv_pag")
        with c13:
            resultado_n = st.selectbox("Resultado entregue", SIM_NAO,
                                       format_func=lambda v: rotulo(v) if v else "—",
                                       key="fv_res")

    with st.container(border=True):
        secao("Responsáveis e Observações")
        c14, c15 = st.columns(2)
        with c14:
            if u["perfil"] == "dtc" and u.get("dtc_nome"):
                dtc_n = u["dtc_nome"]
                st.caption(f"DTC responsável: você ({dtc_n}).")
            else:
                dtc_n = st.selectbox("DTC responsável",
                                     [""] + lista_dtcs, key="fv_dtc")
        with c15:
            gr_n = st.selectbox("GR", [""] + lista_grs, key="fv_gr")
        obs_n = st.text_area("Observações", height=70, key="fv_obs")

    if st.button("Lançar investimento", type="primary", key="fv_btn"):
        if not slug_sel:
            st.error("Selecione a consultoria.")
            return
        if not dtc_n:
            st.error("Informe o DTC responsável.")
            return
        registro = {
            "id_registro": _proximo_id(safra_n),
            "origem": "app",
            "safra": safra_n,
            "consultoria_slug": slug_sel,
            "consultoria": cons_sel,
            "variante_ensaio": texto(variante_n),
            "dtc_responsavel": dtc_n,
            "gr": gr_n,
            "municipio": texto(mun_n),
            "uf": uf_n,
            "cultura": cultura_n,
            "cultivares": ";".join(cultivares_n),
            "objetivo": multivalor(
                list(objetivo_n)
                + [o for o in texto(objetivo_novo_n).split(";") if texto(o)]
            ),
            "valor_ensaio_brl": valor_ensaio_n if valor_ensaio_n else "",
            "valor_evento_brl": valor_evento_n if valor_evento_n else "",
            "status": status_n,
            "contrato": contrato_n,
            "pagamento": pagamento_n,
            "resultado_entregue": resultado_n,
            "flag": (f"material a cadastrar: {texto(solicitar_n)}"
                     if texto(solicitar_n) else ""),
            "obs": texto(obs_n),
            "created_at": _agora(),
            "updated_at": _agora(),
            "updated_by": u["email"],
        }
        try:
            append_registro("investimento", COLS_INVESTIMENTO, registro)
            for k in list(st.session_state.keys()):
                if k.startswith("fv_"):
                    st.session_state.pop(k)
            st.session_state["msg_inv_criado"] = registro["id_registro"]
            st.rerun()
        except Exception as e:
            st.error("Falha ao gravar na planilha.")
            st.exception(e)


# ------------------------------------------------------------------ filtros

c_busca, c_safra, c_dtc, c_status, c_add = st.columns(
    [2.0, 0.9, 1.4, 1.0, 1.0]
)
with c_busca:
    busca = st.text_input(
        "Buscar", placeholder="Buscar por consultoria, cultivar...",
        label_visibility="collapsed", key="f_busca_inv",
    )
with c_safra:
    f_safra = st.selectbox("Safra", ["Safra"] + safras_base,
                           key="f_safra_inv", label_visibility="collapsed")
with c_dtc:
    dtcs_dados = sorted(
        v for v in df["dtc_responsavel"].astype(str).str.strip().unique() if v
    )
    f_dtc = st.selectbox("DTC", ["DTC responsável"] + dtcs_dados,
                         key="f_dtc_inv", label_visibility="collapsed")
with c_status:
    f_status = st.selectbox(
        "Status", ["Status"] + STATUS,
        format_func=lambda v: rotulo(v) if v != "Status" else v,
        key="f_status_inv", label_visibility="collapsed",
    )
with c_add:
    if u["perfil"] in ("dtc", "admin") and st.button(
        "Lançar", key="bt_add_inv", type="primary",
        use_container_width=True,
    ):
        st.session_state["abrir_lancamento"] = True

if st.session_state.pop("abrir_lancamento", False):
    _dialog_lancar()

if st.session_state.get("msg_inv_criado"):
    st.success(
        f"Investimento {st.session_state.pop('msg_inv_criado')} lançado."
    )

# ------------------------------------------------------------------- tabela

df_vis = df.copy()
if so_pendencias:
    df_vis = df_vis[df_vis["flag"].astype(str).str.strip() != ""]
if f_safra != "Safra":
    df_vis = df_vis[df_vis["safra"].astype(str).str.strip() == f_safra]
if f_dtc != "DTC responsável":
    df_vis = df_vis[df_vis["dtc_responsavel"].astype(str).str.strip() == f_dtc]
if f_status != "Status":
    df_vis = df_vis[df_vis["status"].astype(str).str.strip() == f_status]
if busca.strip():
    q = busca.strip().lower()
    mascara = pd.Series(False, index=df_vis.index)
    for col in df_vis.columns:
        mascara |= df_vis[col].astype(str).str.lower().str.contains(q, na=False)
    df_vis = df_vis[mascara]

# totais do recorte
_v_ens = pd.to_numeric(df_vis["valor_ensaio_brl"], errors="coerce").sum()
_v_eve = pd.to_numeric(df_vis["valor_evento_brl"], errors="coerce").sum()
m1, m2, m3, m4 = st.columns(4)
m1.metric("Registros", len(df_vis))
m2.metric("Ensaios (R$)", _brl(_v_ens))
m3.metric("Eventos (R$)", _brl(_v_eve))
m4.metric("Total (R$)", _brl(_v_ens + _v_eve))

df_vis = df_vis.assign(
    n_materiais=df_vis["cultivares"].map(
        lambda v: len([m for m in str(v).split(";") if m.strip()]) or None
    )
)
colunas_tab = ["id_registro", "safra", "consultoria", "variante_ensaio",
               "dtc_responsavel", "municipio", "uf", "cultura",
               "n_materiais", "valor_ensaio_brl", "valor_evento_brl",
               "status", "pagamento", "resultado_entregue", "flag"]
tab = df_vis[colunas_tab].copy()
tab["cultura"] = tab["cultura"].map(rotulo)
tab["status"] = tab["status"].map(rotulo)
tab["pagamento"] = tab["pagamento"].map(rotulo)
tab["resultado_entregue"] = tab["resultado_entregue"].map(rotulo)
tab["valor_ensaio_brl"] = pd.to_numeric(tab["valor_ensaio_brl"],
                                        errors="coerce")
tab["valor_evento_brl"] = pd.to_numeric(tab["valor_evento_brl"],
                                        errors="coerce")


VERDE = ("#DCFCE7", "#166534")
LARANJA = ("#FFEDD5", "#9A3412")
VERMELHO = ("#FEE2E2", "#991B1B")
AZUL = ("#DBEAFE", "#1E40AF")
CINZA = ("#F3F4F6", "#4B5563")


def _pinta(mapa):
    def f(v):
        fundo, cor = mapa.get(str(v), ("", ""))
        return f"background-color: {fundo}; color: {cor};" if fundo else ""
    return f


_cor_status = _pinta({
    "Colhido": VERDE,          # ciclo concluído
    "Plantado": AZUL,          # em campo
    "Semeado": AZUL,
    "Planejado": LARANJA,      # ainda não efetivado
    "Cotando": LARANJA,
    "Pendente": VERMELHO,
})
_cor_pagamento = _pinta({
    "Pago": VERDE,
    "Gratuito": CINZA,
    "Parcial": LARANJA,
    "Pendente": LARANJA,
    "Não pago": VERMELHO,
})
_cor_resultado = _pinta({
    "Sim": VERDE,
    "Parcial": LARANJA,
    "Não": VERMELHO,
})


def _cor_flag(v):
    return ("background-color: #FEF3C7; color: #92400E;"
            if str(v).strip() else "")


_e = tab.style
_ap = _e.map if hasattr(_e, "map") else _e.applymap
estilizado = _ap(_cor_status, subset=["status"])
for _fn, _col in [(_cor_pagamento, "pagamento"),
                  (_cor_resultado, "resultado_entregue"),
                  (_cor_flag, "flag")]:
    estilizado = (estilizado.map if hasattr(estilizado, "map")
                  else estilizado.applymap)(_fn, subset=[_col])

evento = st.dataframe(
    estilizado,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="tbl_investimentos",
    column_config={
        "id_registro": "ID", "safra": "Safra",
        "consultoria": "Consultoria", "variante_ensaio": "Variante",
        "dtc_responsavel": "DTC", "municipio": "Município", "uf": "UF",
        "cultura": "Cultura",
        "n_materiais": st.column_config.NumberColumn(
            "Materiais", format="%d",
            help="Quantidade de materiais no ensaio"),
        "valor_ensaio_brl": st.column_config.NumberColumn(
            "Ensaio (R$)", format="localized"),
        "valor_evento_brl": st.column_config.NumberColumn(
            "Evento (R$)", format="localized"),
        "status": "Status", "pagamento": "Pagamento",
        "resultado_entregue": "Resultado", "flag": "Pendência",
    },
)
st.caption(f"{len(df_vis)} de {len(df)} registros. "
           "Selecione uma linha para ver e editar.")

# --------------------------------------------------------- painel de edição

linhas_sel = evento.selection.rows if evento and evento.selection else []

if linhas_sel and linhas_sel[0] < len(df_vis):
    id_sel = str(df_vis.iloc[linhas_sel[0]]["id_registro"]).strip()
    dados = df[df["id_registro"].astype(str).str.strip() == id_sel].iloc[0]

    pode_editar = eh_admin() or (
        u["perfil"] == "dtc"
        and u.get("dtc_nome", "") == str(dados["dtc_responsavel"]).strip()
    )

    with st.container(border=True):
        _criado = str(dados.get("created_at", "")).strip()
        _editado = str(dados.get("updated_at", "")).strip()
        _por = str(dados.get("updated_by", "")).strip()
        _aud = " · ".join(x for x in [
            f"Criado em {_criado}" if _criado else "",
            f"Atualizado em {_editado}" + (f" por {_por}" if _por else "")
            if _editado else "",
        ] if x)
        secao(
            f"Gerenciar — {id_sel} · {dados['consultoria']}"
            + (f" ({dados['variante_ensaio']})"
               if str(dados['variante_ensaio']).strip() else ""),
            f"{dados['safra']} · {dados['dtc_responsavel']}"
            + (f" | {_aud}" if _aud else ""),
        )

        flag_atual = str(dados.get("flag", "")).strip()
        if flag_atual:
            c_fl, c_bt = st.columns([4, 1.2])
            with c_fl:
                st.warning(f"Pendência: {flag_atual}")
            with c_bt:
                st.write("")
                if pode_editar and st.button(
                    "Marcar resolvida", key=f"bt_flag_inv_{id_sel}",
                    use_container_width=True,
                ):
                    atualizar_registro(
                        "investimento", "id_registro", id_sel,
                        {"flag": "", "updated_at": _agora(),
                         "updated_by": u["email"]},
                    )
                    st.rerun()

        if not pode_editar:
            st.info("Somente leitura: a edição é do DTC responsável "
                    "e dos administradores.")
        else:
            c1, c2, c3, c4 = st.columns(4)

            def _idx(op, valor):
                v = dominio(valor)
                return op.index(v) if v in op else 0

            with c1:
                status_ed = st.selectbox(
                    "Status", STATUS, index=_idx(STATUS, dados["status"]),
                    format_func=rotulo, key=f"ev_status_{id_sel}",
                )
            with c2:
                contrato_ed = st.selectbox(
                    "Contrato", SIM_NAO, index=_idx(SIM_NAO, dados["contrato"]),
                    format_func=lambda v: rotulo(v) if v else "—",
                    key=f"ev_contrato_{id_sel}",
                )
            with c3:
                pag_ed = st.selectbox(
                    "Pagamento", PAGAMENTOS,
                    index=_idx(PAGAMENTOS, dados["pagamento"]),
                    format_func=lambda v: rotulo(v) if v else "—",
                    key=f"ev_pag_{id_sel}",
                )
            with c4:
                res_ed = st.selectbox(
                    "Resultado entregue", SIM_NAO,
                    index=_idx(SIM_NAO, dados["resultado_entregue"]),
                    format_func=lambda v: rotulo(v) if v else "—",
                    key=f"ev_res_{id_sel}",
                )

            def _num(v):
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return None

            c5, c6, c7 = st.columns(3)
            with c5:
                vens_ed = st.number_input(
                    "Valor do ensaio (R$)", min_value=0.0, step=1000.0,
                    value=_num(dados["valor_ensaio_brl"]),
                    key=f"ev_vens_{id_sel}",
                )
            with c6:
                veve_ed = st.number_input(
                    "Valor evento (R$)", min_value=0.0, step=1000.0,
                    value=_num(dados["valor_evento_brl"]),
                    key=f"ev_veve_{id_sel}",
                )
            with c7:
                mats_atuais = sorted({
                    _canoniza_material(m)
                    for m in str(dados["cultivares"]).split(";") if m.strip()
                })
                ops_mat_ed = sorted(set(
                    materiais_por_cultura.get(
                        dominio(dados["cultura"]), todos_materiais)
                ) | set(mats_atuais))
                cultivares_ed = st.multiselect(
                    "Materiais", ops_mat_ed, default=mats_atuais,
                    key=f"ev_cult_{id_sel}",
                )

            objs_atuais = [o.strip() for o in
                           str(dados.get("objetivo", "")).split(";")
                           if o.strip()]
            objetivos_existentes = sorted({
                o.strip() for linha in df["objetivo"].astype(str)
                for o in linha.split(";") if o.strip()
            } | set(OBJETIVOS_SUGERIDOS) | set(objs_atuais))
            objetivo_ed = st.multiselect(
                "Objetivo do ensaio", objetivos_existentes,
                default=objs_atuais, format_func=rotulo,
                key=f"ev_obj_{id_sel}",
                placeholder="Selecione um ou mais objetivos",
            )
            obs_ed = st.text_area("Observações", value=str(dados["obs"]),
                                  height=70, key=f"ev_obs_{id_sel}")

            if st.button("Salvar alterações", type="primary",
                         key=f"ev_salvar_{id_sel}"):
                atualizar_registro("investimento", "id_registro", id_sel, {
                    "status": status_ed,
                    "contrato": contrato_ed,
                    "pagamento": pag_ed,
                    "resultado_entregue": res_ed,
                    "valor_ensaio_brl": vens_ed if vens_ed else "",
                    "valor_evento_brl": veve_ed if veve_ed else "",
                    "cultivares": ";".join(cultivares_ed),
                    "objetivo": multivalor(objetivo_ed),
                    "obs": texto(obs_ed),
                    "updated_at": _agora(),
                    "updated_by": u["email"],
                })
                st.success("Alterações salvas.")
                st.rerun()
