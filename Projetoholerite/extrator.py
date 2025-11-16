import pytesseract
import pdfplumber
import os
import re
import pandas as pd
from datetime import datetime

# =========================================================================
# ⚠️ CONFIGURAÇÃO CRUCIAL ⚠️
# AJUSTE ESTE CAMINHO PARA ONDE O tesseract.exe ESTÁ NO SEU PC!
# =========================================================================
TESSERACT_PATH = r'C:\Program Files\Tesseract-OCR\tesseract.exe' 
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

print("Configuração inicial OK. Tesseract pronto.")

# --- Variáveis Globais ---
PASTA_HOLERITES = 'holerites_para_processar' 
# Padrão flexível para valor monetário (aceita ponto de milhar opcional, vírgula decimal)
VALOR_REGEX = r'(\d{1,3}(?:\.\d{3})*(?:,\d{2}))'
# --------------------------------------------------------------------------

# =========================================================================
# FUNÇÕES AUXILIARES
# =========================================================================

def limpar_e_converter(valor_str):
    """Função auxiliar para limpar strings monetárias e converter para float."""
    if valor_str:
        # Remove pontos de milhares, troca vírgula decimal por ponto
        limpo = valor_str.replace('.', '').replace(',', '.')
        try:
            return float(limpo)
        except ValueError:
            return 0.0
    return 0.0

def extrair_texto(caminho_arquivo):
    """Tenta extrair texto de PDFs selecionáveis ou usa OCR para imagens/escaneados."""
    
    # 1. Tenta ler como PDF selecionável (melhor precisão)
    try:
        if caminho_arquivo.lower().endswith('.pdf'):
            with pdfplumber.open(caminho_arquivo) as pdf:
                texto = ""
                for pagina in pdf.pages:
                    texto += pagina.extract_text() or ""
                if texto.strip():
                    print(f"Lido: {os.path.basename(caminho_arquivo)} via pdfplumber.")
                    return texto
    except Exception:
        pass

    # 2. Tenta ler usando OCR (para PDFs escaneados ou imagens)
    try:
        # 'por' indica o idioma português.
        texto_ocr = pytesseract.image_to_string(caminho_arquivo, lang='por')
        print(f"Lido: {os.path.basename(caminho_arquivo)} via OCR.")
        return texto_ocr
    except Exception as e:
        print(f"Erro ao tentar OCR para {os.path.basename(caminho_arquivo)}: {e}")
        return None

# =========================================================================
# FUNÇÃO PRINCIPAL DE EXTRAÇÃO DE DADOS (COM REGEX REFORÇADO)
# =========================================================================

def estruturar_dados(texto, nome_arquivo):
    """Extrai informações específicas do texto usando RegEx para o layout compartilhado."""
    dados = {'Arquivo': nome_arquivo}
    
    # --- DADOS DA EMPRESA ---
    # Busca pelo primeiro nome que aparece após "EMPREGADOR"
    match_empresa = re.search(r'EMPREGADOR\n(.*?)\n', texto)
    dados['Nome da Empresa'] = match_empresa.group(1).strip() if match_empresa else "N/A"
    
    # CNPJ: Busca após "CNPJ:" até o primeiro caractere não-numérico/ponto/traço
    match_cnpj = re.search(r'CNPJ:\n(.*?)\s+', texto)
    dados['CNPJ'] = match_cnpj.group(1).strip() if match_cnpj else "N/A"

    # --- DADOS DO FUNCIONÁRIO ---
    
    # Nome do Funcionário: Após "NOME DO FUNCIONÁRIO"
    match_nome = re.search(r'NOME DO FUNCIONÁRIO\n(.*?)\n', texto, re.IGNORECASE)
    dados['Nome do Funcionário'] = match_nome.group(1).strip() if match_nome else "N/A"
    
    # Código/Matrícula: Próximo a "Cód."
    match_cod_func = re.search(r'Cód\.\n(\d+)', texto, re.IGNORECASE)
    dados['Código/Matrícula'] = match_cod_func.group(1).strip() if match_cod_func else "N/A"
    
    # Função e CBO (Estão agrupados na mesma área)
    match_funcao_cbo = re.search(r'CBO\s+FUNÇÃO\n(.*?)\s+(.*)', texto, re.IGNORECASE | re.DOTALL)
    if match_funcao_cbo:
        dados['CBO'] = match_funcao_cbo.group(1).strip()
        dados['Função'] = match_funcao_cbo.group(2).strip()
    else:
        dados['CBO'] = "N/A"
        dados['Função'] = "N/A"
        
    # Mês/Ano de Referência
    match_mes_ano = re.search(r'Referente ao Mês\s*/\s*Ano\n(.*?)\n', texto)
    dados['Mês/Ano de Referência'] = match_mes_ano.group(1).strip() if match_mes_ano else "N/A"

    # --- VALORES DE VENCIMENTOS (PROVENTOS) ---
    
    # Salário Base (Bruto) e Referência: Linha 001
    match_sal_base = re.search(r'001\s+SALARIO\s+BASE\s*(' + VALOR_REGEX + r')\s*(' + VALOR_REGEX + r')', texto)
    if match_sal_base:
        dados['Referência Salário Base'] = match_sal_base.group(1)
        dados['Salário Base (Bruto)'] = limpar_e_converter(match_sal_base.group(2))
    else:
        dados['Referência Salário Base'] = "N/A"
        dados['Salário Base (Bruto)'] = 0.0
        
    # Comissão (Código 400)
    match_comissao = re.search(r'400\s+COMISSÃO\s*[\d\.,%]*\s*(' + VALOR_REGEX + r')', texto)
    dados['Comissão'] = limpar_e_converter(match_comissao.group(1)) if match_comissao else 0.0

    # Total dos Vencimentos: 
    match_tot_venc = re.search(r'Total\s+Vencimentos\n(' + VALOR_REGEX + r')', texto, re.IGNORECASE)
    dados['Total dos Vencimentos'] = limpar_e_converter(match_tot_venc.group(1)) if match_tot_venc else 0.0

    # --- VALORES DE DESCONTOS ---
    
    # Total dos Descontos: 
    match_tot_desc = re.search(r'Total\s+Descontos\n.*?(' + VALOR_REGEX + r')', texto, re.IGNORECASE | re.DOTALL)
    dados['Total dos Descontos'] = limpar_e_converter(match_tot_desc.group(1)) if match_tot_desc else 0.0

    # INSS Sobre Salário (Desconto - Código 903):
    # Procura o valor final da linha 903. O *? torna a busca não-gananciosa.
    match_inss_desc = re.search(r'903\s+INSS.*?(' + VALOR_REGEX + r')$', texto, re.IGNORECASE | re.MULTILINE)
    dados['INSS Sobre Salário (Desconto)'] = limpar_e_converter(match_inss_desc.group(1)) if match_inss_desc else 0.0
    
    # IRRF Sobre Salário (Desconto - Código 420):
    match_irrf_desc = re.search(r'420\s+IRRF.*?(' + VALOR_REGEX + r')$', texto, re.IGNORECASE | re.MULTILINE)
    dados['IRRF Sobre Salário (Desconto)'] = limpar_e_converter(match_irrf_desc.group(1)) if match_irrf_desc else 0.0
        
    # Desconto Vale Transporte (Código 907) e Referência:
    match_vt_desc = re.search(r'907\s+DESCONTO\s+VALE\s+TRANSPORTE\s*(' + VALOR_REGEX + r')\s*[\d\.,]*\s*(' + VALOR_REGEX + r')$', texto, re.IGNORECASE | re.MULTILINE)
    if match_vt_desc:
        dados['Referência Vale Transporte'] = match_vt_desc.group(1)
        dados['Desconto Vale Transporte'] = limpar_e_converter(match_vt_desc.group(2))
    else:
        dados['Referência Vale Transporte'] = "N/A"
        dados['Desconto Vale Transporte'] = 0.0

    # --- BASES DE CÁLCULO E VALORES FINAIS ---
    
    # Salário Líquido a Receber: (Rodapé)
    match_liquido = re.search(r'Líquido\s+a\s+Receber-->\n.*?(' + VALOR_REGEX + r')', texto, re.IGNORECASE | re.DOTALL)
    dados['Salário Líquido a Receber'] = limpar_e_converter(match_liquido.group(1)) if match_liquido else 0.0

    # Base Cálculo INSS:
    match_base_inss = re.search(r'Base\s+Cálc\s+INSS\n(' + VALOR_REGEX + r')', texto, re.IGNORECASE)
    dados['Base Cálculo INSS'] = limpar_e_converter(match_base_inss.group(1)) if match_base_inss else 0.0
    
    # Base Cálculo FGTS: 
    match_base_fgts = re.search(r'Base\s+Cálc\s+FGTS\n(' + VALOR_REGEX + r')', texto, re.IGNORECASE)
    dados['Base Cálculo FGTS'] = limpar_e_converter(match_base_fgts.group(1)) if match_base_fgts else 0.0
        
    # FGTS do Mês: 
    match_fgts_mes = re.search(r'FGTS\s+do\s+Mês\n(' + VALOR_REGEX + r')', texto, re.IGNORECASE)
    dados['FGTS do Mês'] = limpar_e_converter(match_fgts_mes.group(1)) if match_fgts_mes else 0.0

    # Faixa IRRF:
    match_faixa_irrf = re.search(r'Faixa\s+IRRF\n(\d+)', texto, re.IGNORECASE)
    dados['Faixa IRRF'] = match_faixa_irrf.group(1).strip() if match_faixa_irrf else "N/A"
    
    # Base Cálculo IRRF:
    match_base_irrf = re.search(r'420\s+IRRF\s+SOBRE\s+SALARIO\s*(' + VALOR_REGEX + r')', texto, re.IGNORECASE)
    dados['Base Cálculo IRRF'] = limpar_e_converter(match_base_irrf.group(1)) if match_base_irrf else 0.0
    
    return dados
# =========================================================================
# FUNÇÃO DE PROCESSAMENTO E EXPORTAÇÃO (AGORA EM FORMATO VERTICAL)
# =========================================================================

def processar_e_exportar_unico(pasta_entrada):
    
    # Encontra o arquivo mais recente
    arquivos_na_pasta = [
        f for f in os.listdir(pasta_entrada) 
        if f.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png'))
    ]
    
    if not arquivos_na_pasta:
        print(f"Aguardando arquivo. Coloque um PDF/Imagem na pasta '{pasta_entrada}' e execute novamente.")
        return

    arquivos_na_pasta.sort(key=lambda f: os.path.getmtime(os.path.join(pasta_entrada, f)), reverse=True)
    ARQUIVO_DE_ENTRADA = os.path.join(pasta_entrada, arquivos_na_pasta[0])
    NOME_SAIDA = f"Relatorio_Vertical_{os.path.splitext(arquivos_na_pasta[0])[0]}.xlsx"
    
    print(f"\nIniciando processamento do arquivo: {arquivos_na_pasta[0]}")

    # 1. Extrai e Estrutura
    texto_bruto = extrair_texto(ARQUIVO_DE_ENTRADA)
    
    if texto_bruto:
        
        # --- DEBUG: IMPRIME O TEXTO BRUTO LIDO (REMOVA DEPOIS DE APROVADO) ---
        print("--- Texto Bruto Lido (USE ESTE PARA AJUSTAR REGEX) ---")
        print(texto_bruto)
        print("-------------------------------------------------------")
        
        dados_holerite = estruturar_dados(texto_bruto, arquivos_na_pasta[0])
        
        # 2. Transforma os dados em formato vertical (Chave-Valor)
        # Cria um DataFrame de duas colunas: Descrição e Exemplo/Valor
        # A primeira coluna será a chave, a segunda será o valor extraído.
        
        df = pd.DataFrame(list(dados_holerite.items()), columns=['Descrição da Informação', 'Exemplo (Baseado no Holerite)'])
        
        # 3. Define a ordem das linhas conforme o seu modelo
        colunas_basicas = [
            'Arquivo', 'Mês/Ano de Referência', 
            'Nome da Empresa', 'CNPJ', 
            'Nome do Funcionário', 'Código/Matrícula', 'Função', 'CBO',
            'Salário Líquido a Receber', 
            'Total dos Vencimentos', 'Salário Base (Bruto)', 'Referência Salário Base', 'Comissão',
            'Total dos Descontos', 'INSS Sobre Salário (Desconto)', 'IRRF Sobre Salário (Desconto)', 
            'Desconto Vale Transporte', 'Referência Vale Transporte', 
            'Base Cálculo INSS', 'Base Cálculo FGTS', 'Base Cálculo IRRF', 
            'FGTS do Mês', 'Faixa IRRF'
        ]
        
        # Filtra e ordena o DataFrame
        df['Descrição da Informação'] = pd.Categorical(df['Descrição da Informação'], categories=colunas_basicas, ordered=True)
        df_final = df.sort_values('Descrição da Informação').dropna(subset=['Descrição da Informação'])
        
        # 4. Exporta para Excel
        df_final.to_excel(NOME_SAIDA, index=False)
        print(f"\n✅ SUCESSO! Relatório VERTICAL exportado para '{NOME_SAIDA}'")
    else:
        print("\n❌ Nenhuma informação foi extraída com sucesso.")

# =========================================================================
# EXECUÇÃO PRINCIPAL
# =========================================================================
if __name__ == "__main__":
    
    # 1. Cria a pasta se não existir
    if not os.path.exists(PASTA_HOLERITES):
        os.makedirs(PASTA_HOLERITES)
        print(f"Pasta '{PASTA_HOLERITES}' criada. Coloque seu holerite aqui.")

    # 2. Inicia o processamento
    if os.path.exists(PASTA_HOLERITES):
        processar_e_exportar_unico(PASTA_HOLERITES)