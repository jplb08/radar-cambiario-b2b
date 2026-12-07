# =============================================================================
# RADAR CAMBIARIO B2B: MOTOR DE ALERTAS, AUDITOR DE SPREAD Y PROTECCIÓN DE MARGEN
# =============================================================================
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

class RadarCambiarioB2B:
    def __init__(self, ticker="USDMXN=X"):
        self.ticker = ticker

    def obtener_datos_interbancarios(self):
        """Descarga histórico reciente y precio spot interbancario actual."""
        df = yf.download(self.ticker, period="3mo", interval="1h", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df

    # -------------------------------------------------------------------------
    # MÓDULO A: DETECCIÓN DE ZONAS BARATAS / CARAS (FILTRO ADAPTATIVO + DESVIACIÓN)
    # -------------------------------------------------------------------------
    def analizar_ventana_mercado(self, df, periodo=24):
        """Evalúa si el USD/MXN está en zona de descuento (importador) o premio (exportador)."""
        df['Media_Ciclo'] = df['Close'].ewm(span=periodo, adjust=False).mean()
        df['Volatilidad'] = df['Close'].rolling(window=periodo).std()
        
        precio_actual = float(df['Close'].iloc[-1])
        media = float(df['Media_Ciclo'].iloc[-1])
        std = float(df['Volatilidad'].iloc[-1])
        
        # Z-Score institucional: cuántas desviaciones estándar se alejó del equilibrio
        z_score = (precio_actual - media) / std if std > 0 else 0
        
        if z_score <= -1.2:
            estado = "🟢 ZONA BARATA (Descuento Institucional)"
            accion_importador = "COMPRAR / ADELANTAR PAGOS: El dólar está estadísticamente barato."
            accion_exportador = "ESPERAR: No liquides dólares ahora salvo urgencia de flujo."
        elif z_score >= 1.2:
            estado = "🔴 ZONA CARA (Sobrecompra / Premio)"
            accion_importador = "FRENAR COMPRAS: Evita comprar spot; espera retroceso a la media."
            accion_exportador = "VENDER / LIQUIDAR COBRANZA: Excelente tipo de cambio para monetizar."
        else:
            estado = "🟡 ZONA NEUTRAL (Equilibrio de Ciclo)"
            accion_importador = "COMPRA PARCIAL: Cubre solo lo urgente de la semana."
            accion_exportador = "LIQUIDACIÓN PARCIAL: Monetiza solo el gasto operativo inmediato."
            
        return {
            "spot_interbancario": round(precio_actual, 4),
            "media_equilibrio": round(media, 4),
            "z_score": round(z_score, 2),
            "estado": estado,
            "importador": accion_importador,
            "exportador": accion_exportador
        }

    # -------------------------------------------------------------------------
    # MÓDULO B: AUDITOR DE SPREAD BANCARIO (ESCUDO INTERBANCARIO)
    # -------------------------------------------------------------------------
    def auditar_cotizacion_banco(self, spot_real, cotizacion_banco, monto_usd, tipo_operacion="compra"):
        """
        tipo_operacion: 'compra' (importador compra USD) o 'venta' (exportador vende USD)
        """
        if tipo_operacion == "compra":
            spread_mxn = cotizacion_banco - spot_real
        else:
            spread_mxn = spot_real - cotizacion_banco
            
        spread_centavos = spread_mxn * 100
        perdida_total_mxn = spread_mxn * monto_usd
        
        # Benchmark de mercado: Mesa de dinero institucional cobra ~5 a 8 centavos ($0.05 - $0.08)
        spread_justo = 0.06
        ahorro_potencial = max(0, (spread_mxn - spread_justo) * monto_usd)
        
        if spread_centavos <= 8:
            veredicto = "✅ SPREAD COMPETITIVO (Nivel Mesa de Dinero)"
        elif spread_centavos <= 20:
            veredicto = "⚠️ SPREAD MODERADO (Negociable con tu ejecutivo)"
        else:
            veredicto = "🚨 SOBREPRECIO BANCARIO ABUSIVO (Te están quitando margen)"
            
        return {
            "cotizacion_banco": cotizacion_banco,
            "spread_centavos": round(spread_centavos, 2),
            "perdida_vs_interbancario": round(perdida_total_mxn, 2),
            "ahorro_con_mesa_dinero": round(ahorro_potencial, 2),
            "veredicto": veredicto
        }

    # -------------------------------------------------------------------------
    # MÓDULO C: CALCULADORA DE PROTECCIÓN DE UTILIDAD (PUNTO DE EQUILIBRIO)
    # -------------------------------------------------------------------------
    def calcular_proteccion_margen(self, costo_mercancia_usd, precio_venta_mxn, margen_objetivo_pct, spot_actual):
        """Calcula el Tipo de Cambio Máximo Tolerable antes de erosionar la utilidad."""
        ingreso_neto_esperado = precio_venta_mxn * (1 - (margen_objetivo_pct / 100))
        tc_maximo_tolerable = ingreso_neto_esperado / costo_mercancia_usd
        colchon_mxn = tc_maximo_tolerable - spot_actual
        
        if colchon_mxn > 0.50:
            riesgo = f"🟢 MARGEN SEGURO: Tienes un colchón de ${colchon_mxn:.2f} MXN por dólar."
        elif colchon_mxn > 0:
            riesgo = f"🟡 ALERTA DE MARGEN: Solo tienes ${colchon_mxn:.2f} MXN de margen. Considera cobertura Forward."
        else:
            riesgo = f"🚨 PÉRDIDA OPERATIVA: El dólar actual supera tu punto de equilibrio por ${abs(colchon_mxn):.2f} MXN."
            
        return {
            "tc_maximo_tolerable": round(tc_maximo_tolerable, 4),
            "colchon_cambiario": round(colchon_mxn, 4),
            "diagnostico_utilidad": riesgo
        }

# =============================================================================
# EJECUCIÓN DE PRUEBA (SIMULACIÓN DE CASO REAL PARA AUDITORÍA PROPIA)
# =============================================================================
if __name__ == "__main__":
    radar = RadarCambiarioB2B()
    print("Conectando al feed interbancario USD/MXN...\n")
    datos = radar.obtener_datos_interbancarios()
    
    # 1. Ejecutar Módulo A
    mercado = radar.analizar_ventana_mercado(datos)
    print("=================================================================")
    print(f"1. RADAR DE MERCADO INTERBANCARIO ({datetime.now().strftime('%Y-%m-%d %H:%M')})")
    print("=================================================================")
    print(f"Spot Interbancario Vivo : ${mercado['spot_interbancario']} MXN")
    print(f"Equilibrio de Ciclo     : ${mercado['media_equilibrio']} MXN (Z-Score: {mercado['z_score']})")
    print(f"Diagnóstico             : {mercado['estado']}")
    print(f"-> Para Importador      : {mercado['importador']}")
    print(f"-> Para Exportador      : {mercado['exportador']}\n")
    
    # 2. Ejecutar Módulo B (Simulando un importador que comprará $40,000 USD)
    spot = mercado['spot_interbancario']
    cotizacion_simulada_banco = round(spot + 0.38, 4) # Simulamos que el banco le cotiza 38 centavos arriba
    auditoria = radar.auditar_cotizacion_banco(
        spot_real=spot,
        cotizacion_banco=cotizacion_simulada_banco,
        monto_usd=40000,
        tipo_operacion="compra"
    )
    print("=================================================================")
    print("2. AUDITORÍA DE SPREAD BANCARIO (OPERACIÓN: $40,000 USD)")
    print("=================================================================")
    print(f"Cotización de tu Banco  : ${auditoria['cotizacion_banco']} MXN")
    print(f"Spread oculto cobrado   : {auditoria['spread_centavos']} centavos por dólar")
    print(f"Costo oculto total      : ${auditoria['perdida_vs_interbancario']:,.2f} MXN")
    print(f"Ahorro si usas Mesa Din.: ${auditoria['ahorro_con_mesa_dinero']:,.2f} MXN en esta sola operación")
    print(f"Veredicto               : {auditoria['veredicto']}\n")

    # 3. Ejecutar Módulo C (Simulando mercancía de $40,000 USD vendida en $1,050,000 MXN con 20% margen)
    margen = radar.calcular_proteccion_margen(
        costo_mercancia_usd=40000,
        precio_venta_mxn=1050000,
        margen_objetivo_pct=20,
        spot_actual=spot
    )
    print("=================================================================")
    print("3. PROTECCIÓN DE UTILIDAD Y PUNTO DE EQUILIBRIO")
    print("=================================================================")
    print(f"Tipo de Cambio Máximo Tolerable : ${margen['tc_maximo_tolerable']} MXN")
    print(f"Diagnóstico de Rentabilidad     : {margen['diagnostico_utilidad']}")
    print("=================================================================")