# -*- coding: utf-8 -*-
"""
views/materiais.py — Materiais (admin).

Catálogo de cultivares/híbridos que alimenta o lançamento de
investimentos. Admin cadastra, edita e resolve solicitações que os
DTCs registram como pendências nos investimentos.
"""

from datetime import datetime

import pandas as pd
import streamlit as st

from src.auth import requer_admin, usuario_atual
from src.sheets import ler_aba, append_registro, atualizar_registro, excluir_linha
from src.formatos import texto, rotulo, rotulo_multi
from src.estilo import aplicar_estilo_formularios, secao

requer_admin()
aplicar_estilo_formularios()
u = usuario_atual()

COLS_MATERIAL = ["material", "culturas", "flag", "obs", "depara"]
CULTURAS = ["soja", "milho_safrinha", "milho_verao"]

st.title("Materiais")
st.markdown(
    "<p style='color:#6B7280;font-size:14px;margin:-0.6rem 0 1rem;'>"
    "Admin — Catálogo de cultivares e híbridos</p>",
    unsafe_allow_html=True,
)

try:
    df = ler_aba("material")
    df.columns = [str(c).strip().lower() for c in df.columns]
except Exception as e:
    st.error("Não foi possível ler a aba `material` — crie a aba e "
             "importe o seed_material.csv.")
    st.exception(e)
    st.stop()

if df.empty:
    df = pd.DataFrame(columns=COLS_MATERIAL)
for c in COLS_MATERIAL:
    if c not in df.columns:
        df[c] = ""
df = df.fillna("")

# solicitações pendentes vindas dos investimentos
try:
    inv = ler_aba("investimento").fillna("")
    solicitacoes = inv[
        inv["flag"].astype(str).str.contains("material a cadastrar", na=False)
    ][["id_registro", "dtc_responsavel", "flag"]]
except Exception:
    inv = pd.DataFrame()
    solicitacoes = pd.DataFrame()

# ------------------------------------------- aplicar dePara em lote

_depara = {}
for _, _m in df.iterrows():
    _mat = str(_m["material"]).strip()
    _can = str(_m.get("depara", "")).strip()
    if _mat and _can and _can.upper() != _mat.upper():
        _depara[_mat.upper()] = _can

if _depara and not inv.empty:
    corrigiveis = []
    for _, _r in inv.iterrows():
        mats = [m.strip() for m in str(_r["cultivares"]).split(";")
                if m.strip()]
        novos = []
        for m in mats:
            c = _depara.get(m.upper(), m)
            if c not in novos:
                novos.append(c)
        if novos != mats:
            corrigiveis.append((str(_r["id_registro"]).strip(),
                                ";".join(mats), ";".join(novos)))

    if corrigiveis:
        with st.container(border=True):
            secao(
                f"dePara aplicável ({len(corrigiveis)} registro(s))",
                "Grafias na base de investimentos que o catálogo sabe corrigir.",
            )
            st.dataframe(
                pd.DataFrame(corrigiveis,
                             columns=["id_registro", "atual", "corrigido"]),
                use_container_width=True, hide_index=True,
                column_config={"id_registro": "Registro",
                               "atual": "Como está",
                               "corrigido": "Como fica"},
            )
            if st.button("Aplicar dePara nos investimentos",
                         type="primary", key="bt_aplicar_depara"):
                from datetime import datetime as _dt
                agora = _dt.now().strftime("%Y-%m-%d %H:%M")
                n = 0
                with st.spinner("Aplicando correções..."):
                    for id_reg, _, corrigido in corrigiveis:
                        n += atualizar_registro(
                            "investimento", "id_registro", id_reg,
                            {"cultivares": corrigido,
                             "updated_at": agora,
                             "updated_by": u["email"]},
                        )
                st.success(f"{n} registro(s) corrigido(s).")
                st.rerun()

if not solicitacoes.empty:
    with st.container(border=True):
        secao(f"Solicitações de material ({len(solicitacoes)})",
              "Selecione uma solicitação para atender: o material entra no "
              "catálogo, é aplicado ao registro e a pendência se resolve.")
        ev_sol = st.dataframe(
            solicitacoes, use_container_width=True, hide_index=True,
            on_select="rerun", selection_mode="single-row", key="tbl_solic",
            column_config={"id_registro": "Registro",
                           "dtc_responsavel": "DTC", "flag": "Solicitação"},
        )
        sel_sol = ev_sol.selection.rows if ev_sol and ev_sol.selection else []
        if sel_sol and sel_sol[0] < len(solicitacoes):
            reg_id = str(solicitacoes.iloc[sel_sol[0]]["id_registro"]).strip()
            reg = inv[inv["id_registro"].astype(str).str.strip()
                      == reg_id].iloc[0]
            flag_txt = str(reg["flag"])
            pedido = ""
            for parte in flag_txt.split(";"):
                if "material a cadastrar" in parte:
                    pedido = parte.split(":", 1)[-1].strip()
            st.markdown(
                f"<p style='margin:4px 0;color:#374151;font-size:14px;'>"
                f"Registro <b>{reg_id}</b> — {reg['consultoria']} · "
                f"{rotulo(reg['cultura'])} · materiais atuais: "
                f"{reg['cultivares'] or '—'}</p>",
                unsafe_allow_html=True,
            )
            c_s1, c_s2 = st.columns([1, 2])
            with c_s1:
                mat_sol = st.text_input(
                    "Material a cadastrar", value=pedido.upper(),
                    key=f"sol_mat_{reg_id}",
                    help="Ajuste a grafia antes de cadastrar, se preciso.",
                )
            with c_s2:
                cult_sugerida = ([dominio_reg] if (dominio_reg := str(
                    reg["cultura"]).strip()) in CULTURAS else [])
                cult_sol = st.multiselect(
                    "Culturas", CULTURAS, default=cult_sugerida,
                    format_func=rotulo, key=f"sol_cult_{reg_id}",
                )
            c_b1, c_b2 = st.columns([1.4, 1])
            from datetime import datetime as _dt

            def _limpa_flag() -> str:
                partes = [p.strip() for p in flag_txt.split(";")
                          if p.strip()
                          and "material a cadastrar" not in p]
                return "; ".join(partes)

            with c_b1:
                if st.button("Cadastrar material e resolver",
                             type="primary", key=f"sol_ok_{reg_id}"):
                    m = texto(mat_sol).upper()
                    if not m:
                        st.error("Informe o material.")
                    elif not cult_sol:
                        st.error("Selecione ao menos uma cultura.")
                    else:
                        ja_existe = (
                            df["material"].astype(str).str.strip()
                            .str.upper() == m
                        ).any()
                        if not ja_existe:
                            append_registro("material", COLS_MATERIAL, {
                                "material": m,
                                "culturas": ";".join(cult_sol),
                                "flag": "",
                                "obs": f"solicitado no registro {reg_id}",
                                "depara": m,
                            })
                        mats = [x.strip() for x in
                                str(reg["cultivares"]).split(";")
                                if x.strip()]
                        if m not in mats:
                            mats.append(m)
                        atualizar_registro(
                            "investimento", "id_registro", reg_id,
                            {"cultivares": ";".join(mats),
                             "flag": _limpa_flag(),
                             "updated_at": _dt.now().strftime(
                                 "%Y-%m-%d %H:%M"),
                             "updated_by": u["email"]},
                        )
                        st.success(
                            f"{m} {'já existia' if ja_existe else 'cadastrado'}"
                            f", aplicado ao registro {reg_id} e pendência "
                            "resolvida."
                        )
                        st.rerun()
            with c_b2:
                if st.button("Dispensar solicitação",
                             key=f"sol_nao_{reg_id}"):
                    atualizar_registro(
                        "investimento", "id_registro", reg_id,
                        {"flag": _limpa_flag(),
                         "updated_at": _dt.now().strftime("%Y-%m-%d %H:%M"),
                         "updated_by": u["email"]},
                    )
                    st.rerun()

# ------------------------------------------------------------------ filtros

c_busca, c_add = st.columns([3, 1])
with c_busca:
    busca = st.text_input("Buscar", placeholder="Buscar material...",
                          label_visibility="collapsed", key="f_busca_mat")
with c_add:
    add_aberto = st.toggle("Adicionar", key="tg_add_mat")

if add_aberto:
    with st.container(border=True):
        secao("Novo material")
        c1, c2 = st.columns([1, 2])
        with c1:
            mat_n = st.text_input("Material", key="fm_mat",
                                  placeholder="Ex.: 85KA10")
        with c2:
            cult_n = st.multiselect("Culturas", CULTURAS,
                                    format_func=rotulo, key="fm_cult")
        c_o, c_d = st.columns(2)
        with c_o:
            obs_n = st.text_input("Observações (opcional)", key="fm_obs")
        with c_d:
            depara_n = st.text_input(
                "dePara (nome canônico)", key="fm_depara",
                placeholder="deixe vazio = igual ao nome",
                help="Igual ao nome quando a grafia está correta. Se esta "
                     "linha for uma grafia errada, aponte aqui o nome certo "
                     "— o app corrige automaticamente.",
            )
        if st.button("Cadastrar material", type="primary", key="fm_btn"):
            m = texto(mat_n).upper()
            if not m:
                st.error("Informe o material.")
            elif (df["material"].astype(str).str.strip().str.upper() == m).any():
                st.error(f"{m} já está no catálogo.")
            elif not cult_n:
                st.error("Selecione ao menos uma cultura.")
            else:
                append_registro("material", COLS_MATERIAL, {
                    "material": m,
                    "culturas": ";".join(cult_n),
                    "flag": "",
                    "obs": texto(obs_n),
                    "depara": texto(depara_n).upper() or m,
                })
                st.success(f"Material {m} cadastrado.")
                st.rerun()

# ------------------------------------------------------------------- tabela

df_vis = df.copy()
if busca.strip():
    q = busca.strip().lower()
    mascara = pd.Series(False, index=df_vis.index)
    for col in df_vis.columns:
        mascara |= df_vis[col].astype(str).str.lower().str.contains(q, na=False)
    df_vis = df_vis[mascara]

tab = df_vis.copy()
tab["culturas"] = tab["culturas"].map(rotulo_multi)


def _cor_flag(v):
    return ("background-color: #FEF3C7; color: #92400E;"
            if str(v).strip() else "")


_e = tab.style
estilizado = (_e.map if hasattr(_e, "map") else _e.applymap)(
    _cor_flag, subset=["flag"])

evento = st.dataframe(
    estilizado, use_container_width=True, hide_index=True,
    on_select="rerun", selection_mode="single-row", key="tbl_materiais",
    column_config={"material": "Material", "culturas": "Culturas",
                   "flag": "Pendência", "obs": "Observações",
                   "depara": "dePara (grafias)"},
)
st.caption(f"{len(df_vis)} de {len(df)} materiais. "
           "Selecione uma linha para editar.")

linhas_sel = evento.selection.rows if evento and evento.selection else []
if linhas_sel and linhas_sel[0] < len(df_vis):
    mat_sel = str(df_vis.iloc[linhas_sel[0]]["material"]).strip()
    dados = df[df["material"].astype(str).str.strip() == mat_sel].iloc[0]

    with st.container(border=True):
        secao(f"Gerenciar — {mat_sel}")

        flag_atual = str(dados.get("flag", "")).strip()
        if flag_atual:
            c_fl, c_bt = st.columns([4, 1.2])
            with c_fl:
                st.warning(f"Pendência: {flag_atual}")
            with c_bt:
                st.write("")
                if st.button("Marcar resolvida", key=f"bt_flag_mat_{mat_sel}",
                             use_container_width=True):
                    atualizar_registro("material", "material", mat_sel,
                                       {"flag": ""})
                    st.rerun()

        cult_atuais = [c for c in str(dados["culturas"]).split(";")
                       if c.strip()]
        nome_ed = st.text_input(
            "Nome do material", value=mat_sel, key=f"em_nome_{mat_sel}",
            help="Renomear propaga a correção para todos os registros de "
                 "investimento que usam este material; o nome antigo entra "
                 "no dePara automaticamente.",
        )
        c1, c2 = st.columns([2, 2])
        with c1:
            cult_ed = st.multiselect(
                "Culturas", CULTURAS,
                default=[c for c in cult_atuais if c in CULTURAS],
                format_func=rotulo, key=f"em_cult_{mat_sel}",
            )
        with c2:
            obs_ed = st.text_input("Observações", value=str(dados["obs"]),
                                   key=f"em_obs_{mat_sel}")
        depara_ed = st.text_input(
            "dePara (nome canônico)",
            value=str(dados.get("depara", "")) or mat_sel,
            key=f"em_depara_{mat_sel}",
            help="Igual ao nome quando a grafia está correta. Se esta linha "
                 "for grafia errada, aponte o nome certo — o dePara em lote "
                 "corrige os investimentos.",
        )

        c3, c4 = st.columns([1, 1])
        with c3:
            if st.button("Salvar alterações", type="primary",
                         key=f"em_salvar_{mat_sel}"):
                novo_nome = texto(nome_ed).upper()
                renomeou = novo_nome and novo_nome != mat_sel
                if renomeou and (
                    df["material"].astype(str).str.strip().str.upper()
                    == novo_nome
                ).any():
                    st.error(f"{novo_nome} já existe no catálogo — para "
                             "fundir dois materiais, use o dePara.")
                else:
                    depara_final = (novo_nome if renomeou
                                    else (texto(depara_ed).upper() or mat_sel))
                    atualizar_registro("material", "material", mat_sel, {
                        "material": novo_nome if renomeou else mat_sel,
                        "culturas": ";".join(cult_ed),
                        "obs": texto(obs_ed),
                        "depara": depara_final,
                    })
                    if renomeou:
                        append_registro("material", COLS_MATERIAL, {
                            "material": mat_sel,
                            "culturas": ";".join(cult_ed),
                            "flag": "",
                            "obs": f"grafia antiga de {novo_nome}",
                            "depara": novo_nome,
                        })
                    n_prop = 0
                    if renomeou and not inv.empty:
                        from datetime import datetime as _dt
                        agora = _dt.now().strftime("%Y-%m-%d %H:%M")
                        for _, _r in inv.iterrows():
                            mats = [m.strip() for m in
                                    str(_r["cultivares"]).split(";")
                                    if m.strip()]
                            if mat_sel in mats:
                                novos = [novo_nome if m == mat_sel else m
                                         for m in mats]
                                dedup = []
                                for m in novos:
                                    if m not in dedup:
                                        dedup.append(m)
                                n_prop += atualizar_registro(
                                    "investimento", "id_registro",
                                    str(_r["id_registro"]).strip(),
                                    {"cultivares": ";".join(dedup),
                                     "updated_at": agora,
                                     "updated_by": u["email"]},
                                )
                    if renomeou:
                        st.success(
                            f"{mat_sel} → {novo_nome}: catálogo atualizado, "
                            f"{n_prop} investimento(s) corrigido(s); a "
                            "grafia antiga virou linha de dePara."
                        )
                    else:
                        st.success("Alterações salvas.")
                    st.rerun()
        with c4:
            with st.popover("Excluir material"):
                st.markdown(
                    f"Excluir **{mat_sel}** do catálogo? Registros de "
                    "investimento que já o usam não são alterados."
                )
                if st.button("Confirmar exclusão", type="primary",
                             key=f"em_excluir_{mat_sel}"):
                    excluir_linha("material", {"material": mat_sel})
                    st.rerun()
