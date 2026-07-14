# -*- coding: utf-8 -*-
"""
src/sheets.py — Conexão com o Google Sheets (backend do app).

Ordem de autenticação:
  1. st.secrets["gcp_service_account"]  -> Streamlit Cloud e local via secrets.toml
  2. cred.json na raiz do projeto       -> fallback para desenvolvimento local

Toda leitura/escrita do app passa por aqui, para que a futura migração
para o Supabase troque apenas este módulo.
"""

import gspread
import pandas as pd
import streamlit as st
from requests.exceptions import ConnectionError as _ErroConexao


@st.cache_resource
def get_spreadsheet() -> gspread.Spreadsheet:
    """Cliente autenticado + planilha aberta (cacheado por sessão do servidor)."""
    if "gcp_service_account" in st.secrets:
        gc = gspread.service_account_from_dict(dict(st.secrets["gcp_service_account"]))
    else:
        gc = gspread.service_account(filename="cred.json")
    return gc.open_by_key(st.secrets["sheets"]["spreadsheet_id"])


def _worksheet(nome: str) -> gspread.Worksheet:
    """Abre uma aba com reconexão automática.

    A conexão fica cacheada (cache_resource) e pode 'morrer' se a máquina
    dormir ou trocar de rede. Se a chamada falhar por conexão, descartamos
    o cache e tentamos exatamente uma vez com uma conexão nova.
    """
    try:
        return get_spreadsheet().worksheet(nome)
    except (_ErroConexao, OSError):
        get_spreadsheet.clear()
        return get_spreadsheet().worksheet(nome)


@st.cache_data(ttl=120)
def ler_aba(nome: str) -> pd.DataFrame:
    """Lê uma aba inteira como DataFrame (cabeçalho = linha 1)."""
    ws = _worksheet(nome)
    df = pd.DataFrame(ws.get_all_records())
    df.columns = [str(c).strip() for c in df.columns]
    return df


def limpar_cache_leitura() -> None:
    """Invalida o cache de leitura após qualquer escrita."""
    ler_aba.clear()


def garantir_aba(nome: str, header: list[str]) -> gspread.Worksheet:
    """Garante que a aba exista com o cabeçalho correto; cria se necessário."""
    try:
        ws = _worksheet(nome)
    except gspread.WorksheetNotFound:
        sh = get_spreadsheet()
        ws = sh.add_worksheet(title=nome, rows=1000, cols=len(header))
        ws.append_row(header, value_input_option="RAW")
        return ws
    if not ws.row_values(1):
        ws.append_row(header, value_input_option="RAW")
    return ws


def append_registro(nome_aba: str, header: list[str], registro: dict) -> None:
    """Escrita padrão do app: sempre append, nunca reescrita da aba.

    Grava pelo cabeçalho REAL da aba (casamento por nome, ignorando
    caixa/espaços) — a ordem das colunas na planilha é irrelevante.
    `header` serve de fallback para criar a aba se ela não existir.
    """
    ws = garantir_aba(nome_aba, header)
    header_real = [str(h).strip() for h in ws.row_values(1)]
    if not any(header_real):
        header_real = header
    valores_por_nome = {str(k).strip().lower(): v for k, v in registro.items()}
    linha = [valores_por_nome.get(h.lower(), "") for h in header_real]
    ws.append_row(linha, value_input_option="RAW")
    limpar_cache_leitura()


def atualizar_registro(nome_aba: str, col_chave: str, valor_chave: str,
                       registro: dict, todas: bool = False) -> int:
    """Atualiza células da(s) linha(s) onde col_chave == valor_chave.

    `registro` = {coluna: novo_valor}. Retorna quantas linhas atualizou.
    Uso restrito a dimensões/relações editadas via app (fatos são append-only).
    """
    ws = _worksheet(nome_aba)
    header = ws.row_values(1)
    idx_por_nome = {str(h).strip().lower(): i
                    for i, h in enumerate(header)}
    if col_chave.strip().lower() not in idx_por_nome:
        return 0
    idx_chave = idx_por_nome[col_chave.strip().lower()] + 1
    coluna = [str(v).strip() for v in ws.col_values(idx_chave)]
    alvo = str(valor_chave).strip()

    linhas = [i for i, v in enumerate(coluna[1:], start=2) if v == alvo]
    if not linhas:
        return 0
    if not todas:
        linhas = linhas[:1]

    celulas = []
    for linha in linhas:
        for col, valor in registro.items():
            chave = col.strip().lower()
            if chave in idx_por_nome:
                celulas.append(
                    gspread.Cell(linha, idx_por_nome[chave] + 1, valor)
                )
    if celulas:
        ws.update_cells(celulas, value_input_option="RAW")
        limpar_cache_leitura()
    return len(linhas)


def excluir_linha(nome_aba: str, filtros: dict) -> bool:
    """Exclui a primeira linha que casa com TODOS os filtros {coluna: valor}.

    Uso restrito a relações gerenciadas pelo app (ex.: desvincular DTC).
    """
    ws = _worksheet(nome_aba)
    valores = ws.get_all_values()
    if not valores:
        return False
    header = valores[0]
    try:
        idxs = {c: header.index(c) for c in filtros}
    except ValueError:
        return False
    for i, linha in enumerate(valores[1:], start=2):
        if all(str(linha[idxs[c]]).strip() == str(v).strip()
               for c, v in filtros.items()):
            ws.delete_rows(i)
            limpar_cache_leitura()
            return True
    return False
