import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import altair as alt
from datetime import datetime

# =============================================================================
# CONFIGURACIÓN DE PÁGINA
# =============================================================================
st.set_page_config(page_title="Control de Utilidad Cambiaria B2B", layout="wide")

# =============================================================================
# 1. MOTOR CUANTITATIVO INTERNO (OCULTO AL USUARIO FINAL)
# =============================================================================
class MotorCuantitativoB2B:
    def __init__(self, ticker="USDMXN=X", horizonte="Semanal (5 a 7 días)"):
        self.ticker = ticker
        if "Intradía" in horizonte:
            self.period, self.interval = "1mo", "1h"
            self.hp_p, self.ss_p, self.fisher_l, self.alpha_it = 24, 6, 10, 0.08
        elif "Mensual" in horizonte:
            self.period, self.interval = "1y", "1d"
            self.hp_p, self.ss_p, self.fisher_l, self.alpha_it = 30, 8, 12, 0.07
        else:
            self.period, self.interval = "3mo", "1h"
            self.hp_p, self.ss_p, self.fisher_l, self.alpha_it = 48, 10, 14, 0.07

    def descargar_datos(self):
        df = yf.download(self.ticker, period=self.period, interval=self.interval, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df.dropna()

    def analizar_mercado(self, df):
        close = df['Close'].values
        n = len(close)

        # Equilibrio Real (Instantaneous Trendline)
        alpha = self.alpha_it
        it = np.zeros(n)
        for i in range(n):
            if i < 2:
                it[i] = close[i]
            elif i < 7:
                it[i] = (close[i] + 2 * close[i-1] + close[i-2]) / 4.0
            else:
                it[i] = ((alpha - (alpha**2)/4.0) * close[i] +
                         0.5 * (alpha**2) * close[i-1] -
                         (alpha - 0.75 * (alpha**2)) * close[i-2] +
                         2 * (1 - alpha) * it[i-1] -
                         ((1 - alpha)**2) * it[i-2])
        df['Equilibrio'] = it

        # Filtrado de Ciclo Limpio (Roofing + Fisher)
        alpha1 = (np.cos(0.707 * 2 * np.pi / self.hp_p) + np.sin(0.707 * 2 * np.pi / self.hp_p) - 1) / np.cos(0.707 * 2 * np.pi / self.hp_p)
        hp = np.zeros(n)
        for i in range(2, n):
            hp[i] = ((1 - alpha1 / 2) ** 2) * (close[i] - 2 * close[i-1] + close[i-2]) + 2 * (1 - alpha1) * hp[i-1] - ((1 - alpha1) ** 2) * hp[i-2]

        a1 = np.exp(-1.414 * np.pi / self.ss_p)
        b1 = 2 * a1 * np.cos(1.414 * np.pi / self.ss_p)
        c2, c3 = b1, -a1 * a1
        c1 = 1 - c2 - c3
        roof = np.zeros(n)
        for i in range(2, n):
            roof[i] = c1 * (hp[i] + hp[i-1]) / 2 + c2 * roof[i-1] + c3 * roof[i-2]

        fisher = np.zeros(n)
        val1 = np.zeros(n)
        for i in range(self.fisher_l, n):
            ventana = roof[i-self.fisher_l+1:i+1]
            rango = max(np.max(ventana) - np.min(ventana), 1e-6)
            norm = 2 * ((roof[i] - np.min(ventana)) / rango - 0.5)
            val1[i] = np.clip(0.33 * norm + 0.67 * val1[i-1], -0.999, 0.999)
            fisher[i] = 0.5 * np.log((1 + val1[i]) / (1 - val1[i])) + 0.5 * fisher[i-1]
        df['Indice_Oportunidad'] = fisher

        # Detección de Tendencia vs Rango (Cyber Cycle + Sinewave)
        smooth = np.zeros(n)
        cycle = np.zeros(n)
        for i in range(3, n):
            smooth[i] = (close[i] + 2*close[i-1] + 2*close[i-2] + close[i-3]) / 6.0
        for i in range(7, n):
            cycle[i] = ((1 - 0.5 * 0.07)**2) * (smooth[i] - 2*smooth[i-1] + smooth[i-2]) + 2*(1 - 0.07)*cycle[i-1] - ((1 - 0.07)**2)*cycle[i-2]

        sine, lead_sine = np.zeros(n), np.zeros(n)
        for i in range(14, n):
            re = cycle[i] - cycle[i-3]
            im = cycle[i-1] - cycle[i-4]
            fase = np.arctan2(im, re) if (abs(re) + abs(im)) > 0 else 0.0
            sine[i] = np.sin(fase)
            lead_sine[i] = np.sin(fase + np.pi / 4.0)

        df['Sine'] = sine
        df['Lead_Sine'] = lead_sine
        return df

# =============================================================================
# 2. ENVÍO DE REPORTE EJECUTIVO (TELEGRAM)
# =============================================================================
def enviar_alerta_telegram(token, chat_id, mensaje):
    if not token or not chat_id:
        return False, "Configura tu Token y Chat ID en el menú izquierdo para activar el envío."
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": mensaje, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=10)
        return r.status_code == 200, r.text
    except Exception as e:
        return False, str(e)

# =============================================================================
# 3. TABLERO EJECUTIVO DE DIRECCIÓN
# =============================================================================
st.title("📊 Control de Utilidad Cambiaria y Auditoría Bancaria")
st.markdown("Evalúa en segundos tu ganancia real frente al tipo de cambio de venta y detecta cuánto te cuesta el sobreprecio de tu banco frente al mercado interbancario.")

MERCADOS = {
    "Dólar Estadounidense (USD/MXN)": ("USDMXN=X", "MXN"),
    "Euro (EUR/MXN)": ("EURMXN=X", "MXN"),
    "Dólar Canadiense (CAD/MXN)": ("CADMXN=X", "MXN"),
    "Cobre Industrial (USD/lb)": ("HG=F", "USD"),
    "Gas Natural (USD/MMBtu)": ("NG=F", "USD")
}

with st.sidebar:
    st.header("1. Perfil de Operación")
    mercado_sel = st.selectbox("Divisa o Insumo:", list(MERCADOS.keys()))
    ticker_sel, moneda = MERCADOS[mercado_sel]
    
    perfil = st.radio(
        "¿Cuál es tu operación?",
        [
            "Importador (Vendí en pesos / Compro divisas)",
            "Exportador (Costeé en pesos / Vendo divisas)"
        ]
    )
    es_compra = "Importador" in perfil
    
    frecuencia_anual = st.selectbox(
        "Frecuencia de esta operación:",
        ["Una vez al mes (12 al año)", "Cada quincena (24 al año)", "Cada semana (52 al año)", "Operación única"]
    )
    mult_anual = 12 if "mes" in frecuencia_anual else (24 if "quincena" in frecuencia_anual else (52 if "semana" in frecuencia_anual else 1))
    horizonte_sel = st.selectbox(
        "Horizonte de Decisión:",
        ["Semanal (5 a 7 días)", "Intradía / Urgente (24 a 48 hrs)", "Mensual / Coberturas (30 días)"],
        index=0
    )
    
    st.divider()
    st.header("📲 Alertas a Dirección (Opcional)")
    tg_token = st.text_input("Bot Token Telegram:", type="password", value="")
    tg_chat_id = st.text_input("Chat ID Telegram:", value="")

# Ejecución del análisis
motor = MotorCuantitativoB2B(ticker=ticker_sel, horizonte=horizonte_sel)
with st.spinner("Consultando precio interbancario en vivo..."):
    df = motor.descargar_datos()
    df = motor.analizar_mercado(df)

spot_vivo = float(df['Close'].iloc[-1])
equilibrio = float(df['Equilibrio'].iloc[-1])
oportunidad_idx = float(df['Indice_Oportunidad'].iloc[-1])
max_reciente = float(df['Close'].tail(120).max())
min_reciente = float(df['Close'].tail(120).min())

distancia_eq = abs(spot_vivo - equilibrio) / equilibrio
en_tendencia = (distancia_eq > 0.008) and (abs(float(df['Sine'].iloc[-1]) - float(df['Lead_Sine'].iloc[-1])) < 0.25)

# =============================================================================
# PARÁMETROS OPERATIVOS DE LA FACTURA / OPERACIÓN
# =============================================================================
st.subheader("⚙️ Datos de tu Operación Actual")
c_in1, c_in2, c_in3, c_in4 = st.columns(4)

with c_in1:
    monto_op = st.number_input("Monto de la operación (USD / Unidades):", min_value=1000, value=50000, step=5000)

with c_in2:
    etiqueta_tc_op = "TC al que vendiste tu mercancía:" if es_compra else "TC al que costeaste tu producción:"
    default_venta = round(spot_vivo + 0.15, 4) if es_compra else round(spot_vivo - 0.15, 4)
    tc_operacion = st.number_input(f"{etiqueta_tc_op} ({moneda})", value=default_venta, format="%.4f", step=0.01)

with c_in3:
    default_banco = round(spot_vivo + 0.35, 4) if es_compra else round(spot_vivo - 0.35, 4)
    tc_banco = st.number_input(f"TC que te cotiza tu Banco hoy ({moneda}):", value=default_banco, format="%.4f", step=0.01)

with c_in4:
    st.metric(
        label=f"Precio Interbancario Real ({moneda})",
        value=f"${spot_vivo:.4f}",
        delta=f"{spot_vivo - tc_operacion:+.4f} vs tu TC de venta",
        delta_color="inverse" if es_compra else "normal"
    )

# =============================================================================
# CÁLCULOS FINANCIEROS DIRECTOS SOBRE LA UTILIDAD DEL NEGOCIO
# =============================================================================
if es_compra:
    dif_unit_banco = tc_operacion - tc_banco
    dif_unit_interbancario = tc_operacion - spot_vivo
    sobreprecio_unit = tc_banco - spot_vivo
else:
    dif_unit_banco = tc_banco - tc_operacion
    dif_unit_interbancario = spot_vivo - tc_operacion
    sobreprecio_unit = spot_vivo - tc_banco

utilidad_hoy_banco = dif_unit_banco * monto_op
utilidad_posible_interbancario = dif_unit_interbancario * monto_op
costo_sobreprecio_banco = sobreprecio_unit * monto_op
costo_sobreprecio_anual = costo_sobreprecio_banco * mult_anual
tarifa_justa_unit = spot_vivo * 0.003

# =============================================================================
# BLOQUE 1: RESUMEN EJECUTIVO DE 3 TARJETAS
# =============================================================================
st.divider()
st.subheader("📌 Diagnóstico Ejecutivo de tu Operación")

col_card1, col_card2, col_card3 = st.columns(3)

with col_card1:
    with st.container(border=True):
        st.caption("1. TU UTILIDAD HOY (CON POSTURA DEL BANCO)")
        if utilidad_hoy_banco >= 0:
            st.markdown(f"### 🟢 +${utilidad_hoy_banco:,.2f} {moneda}")
            st.write(f"Vendiste a **${tc_operacion:.4f}** y tu banco te cierra a **${tc_banco:.4f}**. Conservas una ganancia cambiaria de **${dif_unit_banco:.4f} {moneda}** por dólar.")
        else:
            st.markdown(f"### 🔴 -${abs(utilidad_hoy_banco):,.2f} {moneda}")
            st.write(f"Vendiste a **${tc_operacion:.4f}**, pero tu banco te cotiza a **${tc_banco:.4f}**. Cerrar hoy te genera una **pérdida directa de ${abs(dif_unit_banco):.4f} {moneda}** por dólar.")
            if utilidad_posible_interbancario > 0:
                st.caption(f"Nota: Al precio interbancario (**${spot_vivo:.4f}**), tu operación SÍ tiene utilidad (+${utilidad_posible_interbancario:,.2f} {moneda}). El banco se está comiendo tu ganancia.")

with col_card2:
    with st.container(border=True):
        st.caption("2. COSTO DEL SOBREPRECIO BANCARIO")
        if costo_sobreprecio_banco > 0:
            st.markdown(f"### 🚨 ${costo_sobreprecio_banco:,.2f} {moneda}")
            st.write(f"Tu banco te cobra **${sobreprecio_unit:.4f} {moneda}** ({(sobreprecio_unit/spot_vivo)*100:.2f}%) arriba del interbancario (**${spot_vivo:.4f}**).")
            st.write(f"En {mult_anual} operaciones al año, este sobreprecio te cuesta **${costo_sobreprecio_anual:,.0f} {moneda}**.")
        else:
            st.markdown("### ✅ $0.00 (Sin Sobreprecio)")
            st.write(f"Tu banco te está cotizando igual o mejor que el interbancario (**${spot_vivo:.4f}**). Excelente ejecución.")

with col_card3:
    with st.container(border=True):
        st.caption("3. MOMENTO DEL MERCADO Y ACCIÓN HOY")
        if oportunidad_idx <= -1.2:
            if es_compra:
                ventaja_sem = (max_reciente - spot_vivo) * monto_op
                st.markdown("### 🟢 COMPRAR / FIJAR HOY")
                st.write(f"El interbancario (**${spot_vivo:.4f}**) está en zona barata. Negocia tu tarifa bancaria y cierra hoy para asegurar **${ventaja_sem:,.0f} {moneda}** vs. el pico semanal.")
            else:
                st.markdown("### 🟡 ESPERAR REBOTE")
                st.write(f"El interbancario está en zona baja (**${spot_vivo:.4f}**). Si tu flujo lo permite, espera un regreso hacia **${equilibrio:.4f}**.")
        elif oportunidad_idx >= 1.2:
            if es_compra:
                st.markdown("### 🔴 FRENAR COMPRAS GRANDES")
                st.write(f"El interbancario (**${spot_vivo:.4f}**) está en zona alta. Compra solo lo urgente y espera retroceso hacia **${equilibrio:.4f}**.")
            else:
                ventaja_sem = (spot_vivo - min_reciente) * monto_op
                st.markdown("### 🟢 LIQUIDAR COBRANZA HOY")
                st.write(f"El interbancario (**${spot_vivo:.4f}**) está en zona alta. Aprovecha para vender tus divisas y ganar **${ventaja_sem:,.0f} {moneda}** extra vs. el mínimo semanal.")
        else:
            if en_tendencia and ((es_compra and spot_vivo > equilibrio) or (not es_compra and spot_vivo < equilibrio)):
                st.markdown("### 🟠 ASEGURAR 50% HOY")
                st.write(f"El interbancario muestra tendencia adversa lejos de su equilibrio (**${equilibrio:.4f}**). Cierra la mitad hoy para proteger tu margen de **${tc_operacion:.4f}**.")
            else:
                st.markdown("### 🔵 OPERAR SOLO LO NECESARIO")
                st.write(f"El interbancario (**${spot_vivo:.4f}**) está pegado a su equilibrio (**${equilibrio:.4f}**). Negocia el diferencial bancario antes de cerrar.")

# =============================================================================
# BLOQUE 1.5: NUESTRA OPINIÓN SOBRE LA EVOLUCIÓN DEL TIPO DE CAMBIO
# =============================================================================
st.divider()
st.subheader(f"🧭 Nuestra Perspectiva de Evolución ({horizonte_sel})")

pendiente_eq = float(df['Equilibrio'].iloc[-1] - df['Equilibrio'].iloc[-5])
volatilidad_reciente = float(df['Close'].tail(48).std())
piso_est = min(spot_vivo, equilibrio) - (1.2 * volatilidad_reciente)
techo_est = max(spot_vivo, equilibrio) + (1.2 * volatilidad_reciente)

if pendiente_eq > 0.015 and oportunidad_idx < 1.0:
    sesgo_titulo = "Sesgo Alcista (Presión de subida en el tipo de cambio)"
    tesis_evolucion = (
        f"La inercia de mercado apunta al alza por encima de su equilibrio de **${equilibrio:.4f} {moneda}** y aún no muestra señales de agotamiento. "
        f"Esperamos que el precio busque probar la zona de **${techo_est:.4f} {moneda}** en este horizonte."
    )
    accion_evolucion = "Recomendamos **fijar tipo de cambio o adelantar compras** antes de que el movimiento encarezca tu costo." if es_compra else "Recomendamos **escalonar ventas** para capturar niveles más altos conforme avance el impulso."
elif pendiente_eq < -0.015 and oportunidad_idx > -1.0:
    sesgo_titulo = "Sesgo Bajista (Retroceso / Fortalecimiento de la moneda local)"
    tesis_evolucion = (
        f"El mercado mantiene presión a la baja por debajo de su equilibrio de **${equilibrio:.4f} {moneda}**. "
        f"Vemos espacio para que la cotización descanse hacia el piso operativo de **${piso_est:.4f} {moneda}** antes de encontrar soporte."
    )
    accion_evolucion = "Si tu calendario de pagos lo permite, **conviene esperar un retroceso** hacia la zona baja antes de cerrar." if es_compra else "Recomendamos **asegurar liquidez pronto**, ya que la tendencia favorece precios más bajos."
elif oportunidad_idx >= 1.2:
    sesgo_titulo = "Agotamiento Alcista (Alta probabilidad de retroceso)"
    tesis_evolucion = (
        f"El impulso de subida alcanzó una zona estadísticamente estirada cerca de **${techo_est:.4f} {moneda}**. "
        f"Nuestra lectura indica agotamiento comprador y alta probabilidad de corrección de regreso hacia **${equilibrio:.4f} {moneda}**."
    )
    accion_evolucion = "**No persigas el precio arriba:** espera el regreso hacia el equilibrio para ejecutar tu compra." if es_compra else "**Ventana óptima para vender:** aprovecha este pico antes de que el mercado corrija."
elif oportunidad_idx <= -1.2:
    sesgo_titulo = "Agotamiento Bajista (Alta probabilidad de rebote)"
    tesis_evolucion = (
        f"La caída reciente tocó un piso estadístico cerca de **${piso_est:.4f} {moneda}**. "
        f"Detectamos agotamiento vendedor y alta probabilidad de rebote técnico de regreso hacia **${equilibrio:.4f} {moneda}**."
    )
    accion_evolucion = "**Ventana óptima para comprar:** fija tu operación hoy antes de que el precio rebote." if es_compra else "**Evita vender en el piso:** espera el rebote hacia el equilibrio si tu flujo de caja lo permite."
else:
    sesgo_titulo = "Consolidación Lateral (Mercado en rango controlado)"
    tesis_evolucion = (
        f"No observamos una tendencia agresiva; el mercado oscila alrededor de su equilibrio en **${equilibrio:.4f} {moneda}**, "
        f"dentro de un corredor estimado entre **${piso_est:.4f}** (piso) y **${techo_est:.4f}** (techo)."
    )
    accion_evolucion = "En mercados laterales, **la mayor ganancia está en negociar el diferencial bancario** más que en esperar grandes saltos de precio."

with st.container(border=True):
    col_op1, col_op2 = st.columns([2, 1])
    with col_op1:
        st.markdown(f"#### {sesgo_titulo}")
        st.write(tesis_evolucion)
        st.markdown(f"**Postura sugerida:** {accion_evolucion}")
    with col_op2:
        st.metric("Piso Operativo Estimado", f"${piso_est:.4f} {moneda}")
        st.metric("Techo Operativo Estimado", f"${techo_est:.4f} {moneda}")

# =============================================================================
# BLOQUE 2: TABLA COMPARATIVA DE UTILIDAD + GRÁFICA DE OPORTUNIDAD
# =============================================================================
st.divider()
col_tabla, col_graf = st.columns([1.15, 1.35])

with col_tabla:
    st.subheader("💵 Comparativo de Utilidad según Tipo de Cambio")
    st.caption(f"Simulación sobre **${monto_op:,.0f}** frente a tu precio de referencia de **${tc_operacion:.4f} {moneda}**:")
    
    tc_mesa = round(spot_vivo + tarifa_justa_unit, 4) if es_compra else round(spot_vivo - tarifa_justa_unit, 4)
    
    util_banco = (tc_operacion - tc_banco) * monto_op if es_compra else (tc_banco - tc_operacion) * monto_op
    util_mesa = (tc_operacion - tc_mesa) * monto_op if es_compra else (tc_mesa - tc_operacion) * monto_op
    util_spot = (tc_operacion - spot_vivo) * monto_op if es_compra else (spot_vivo - tc_operacion) * monto_op

    df_comp = pd.DataFrame({
        "Escenario": [
            "1. Tu Precio de Venta / Costeo",
            "2. Postura Actual de tu Banco",
            "3. Tarifa Justa Mesa de Dinero (0.3%)",
            "4. Precio Interbancario Vivo (Mercado)"
        ],
        f"Tipo Cambio ({moneda})": [
            f"${tc_operacion:.4f}",
            f"${tc_banco:.4f}",
            f"${tc_mesa:.4f}",
            f"${spot_vivo:.4f}"
        ],
        f"Utilidad / Resultado ({moneda})": [
            "$0.00 (Punto Equilibrio)",
            f"${util_banco:+,.2f}",
            f"${util_mesa:+,.2f}",
            f"${util_spot:+,.2f}"
        ],
        "Diferencia vs Interbancario": [
            f"${abs(tc_operacion - spot_vivo):.4f}/u",
            f"${sobreprecio_unit:.4f}/u (-${costo_sobreprecio_banco:,.0f})",
            f"${tarifa_justa_unit:.4f}/u (-${tarifa_justa_unit*monto_op:,.0f})",
            "$0.00 (Precio Base)"
        ]
    })
    st.dataframe(df_comp, hide_index=True, use_container_width=True)
    
    st.info(
        f"📞 **Argumento directo para negociar con tu banco ahora mismo:**\n\n"
        f"*\"Tengo en pantalla el tipo de cambio interbancario en **${spot_vivo:.4f}**. Tu postura de **${tc_banco:.4f}** me está costando **${costo_sobreprecio_banco:,.2f} {moneda}** de sobreprecio en esta operación. Si me mejoras a **${tc_mesa:.4f}**, cerramos en este momento.\"*"
    )

with col_graf:
    st.subheader(f"📈 Comportamiento del Precio Interbancario ({horizonte_sel})")
    df_g = df[['Close', 'Equilibrio']].tail(100).reset_index()
    df_g.columns = ['Fecha', 'Precio', 'Equilibrio']
    df_g['Zona_Barata'] = df_g['Equilibrio'] * 0.993
    df_g['Zona_Cara'] = df_g['Equilibrio'] * 1.007

    min_y = min(df_g['Precio'].min(), df_g['Zona_Barata'].min(), tc_operacion) * 0.998
    max_y = max(df_g['Precio'].max(), df_g['Zona_Cara'].max(), tc_operacion) * 1.002

    base = alt.Chart(df_g).encode(x=alt.X('Fecha:T', title=''))
    
    banda = base.mark_area(opacity=0.14, color='#34a853').encode(
        y=alt.Y('Zona_Barata:Q', scale=alt.Scale(domain=[min_y, max_y]), title=f'Cotización ({moneda})'),
        y2='Zona_Cara:Q'
    )
    linea_eq = base.mark_line(color='#f9ab00', strokeDash=[4, 4], strokeWidth=2).encode(y='Equilibrio:Q')
    linea_precio = base.mark_line(color='#1a73e8', strokeWidth=2.5).encode(
        y='Precio:Q',
        tooltip=[
            alt.Tooltip('Fecha:T', format='%d/%b %H:%M', title='Fecha'),
            alt.Tooltip('Precio:Q', format='$.4f', title='Interbancario'),
            alt.Tooltip('Equilibrio:Q', format='$.4f', title='Equilibrio')
        ]
    )
    linea_op = alt.Chart(pd.DataFrame({'y': [tc_operacion]})).mark_rule(color='#ea4335', strokeDash=[6, 3], strokeWidth=2).encode(y='y:Q')

    st.altair_chart((banda + linea_eq + linea_precio + linea_op).properties(height=285), use_container_width=True)
    st.caption(f"🔵 **Azul:** Interbancario real.  🔴 **Roja punteada (${tc_operacion:.4f}):** Tu TC de venta/costeo.  🟡 **Amarilla:** Equilibrio de mercado.")

# =============================================================================
# BOTÓN DE ENVÍO EJECUTIVO A TELEGRAM
# =============================================================================
st.divider()
if st.button("📲 Enviar Ficha de Utilidad a Telegram", type="primary"):
    reporte_tg = (
        f"📊 *AUDITORÍA DE UTILIDAD CAMBIARIA — {mercado_sel}*\n"
        f"🕒 {datetime.now().strftime('%d/%m/%Y %H:%M')}\n\n"
        f"🏷️ *TC de Venta/Costeo:* ${tc_operacion:.4f} {moneda}\n"
        f"💵 *Interbancario Vivo:* ${spot_vivo:.4f} {moneda}\n"
        f"🏦 *Postura Banco:* ${tc_banco:.4f} {moneda}\n\n"
        f"🧭 *Perspectiva ({horizonte_sel}):* {sesgo_titulo} (Rango: ${piso_est:.4f} - ${techo_est:.4f})\n"
        f"💰 *Utilidad real hoy con banco:* ${utilidad_hoy_banco:+,.2f} {moneda}\n"
        f"🚨 *Costo del sobreprecio bancario:* ${costo_sobreprecio_banco:,.2f} {moneda} (${costo_sobreprecio_anual:,.0f}/año)\n"
        f"🎯 *Objetivo negociación Mesa:* ${tc_mesa:.4f} {moneda}"
    )
    ok, resp = enviar_alerta_telegram(tg_token, tg_chat_id, reporte_tg)
    if ok:
        st.success("✅ Ficha ejecutiva enviada a Telegram.")
    else:
        st.error(f"No se pudo enviar: {resp}")