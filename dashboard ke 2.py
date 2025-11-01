import paho.mqtt.client as mqtt
import time
import json
import threading
from dash import Dash, html, dcc
from dash.dependencies import Input, Output
import plotly.graph_objs as go
from threading import Thread, Event

# -----------------------------
# Konfigurasi MQTT
# -----------------------------
BROKER = "broker.hivemq.com"
PORT = 1883
TOPIC_DATA = "sic/dibimbing/DEVA/DANESWARA/pub/dht"
TOPIC_BUZZER = "sic/dibimbing/DEVA/DANESWARA/sub/buzzer"

# -----------------------------
# Variabel Global
# -----------------------------
suhu_data, kelembapan_data, gerakan_data, timestamp_data = [], [], [], []
buzzer_state = "OFF"
connected_flag = Event()
data_lock = threading.Lock()

# -----------------------------
# Callback MQTT
# -----------------------------
def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("[MQTT] Connected")
        client.subscribe(TOPIC_DATA)
        connected_flag.set()
    else:
        print("[MQTT] Connection failed:", rc)

def on_disconnect(client, userdata, rc, properties=None):
    print("[MQTT] Disconnected:", rc)
    connected_flag.clear()

def on_message(client, userdata, msg):
    global buzzer_state
    try:
        payload = json.loads(msg.payload.decode())
        suhu = payload.get("temperature") or payload.get("suhu")
        kelembapan = payload.get("humidity") or payload.get("kelembapan")
        gerakan = payload.get("motion") or payload.get("gerakan")

        if suhu is None or kelembapan is None:
            return

        suhu = float(suhu)
        kelembapan = float(kelembapan)
        gerakan = int(gerakan) if gerakan is not None else 0

        with data_lock:
            suhu_data.append(suhu)
            kelembapan_data.append(kelembapan)
            gerakan_data.append(gerakan)
            timestamp_data.append(time.strftime("%H:%M:%S"))

            # Batasi panjang data
            if len(suhu_data) > 30:
                suhu_data.pop(0)
                kelembapan_data.pop(0)
                gerakan_data.pop(0)
                timestamp_data.pop(0)

            # Logika Buzzer
            if suhu > 35.0 and gerakan == 1:
                buzzer_state = "ON"
            else:
                buzzer_state = "OFF"

        mqtt_client.publish(TOPIC_BUZZER, buzzer_state)
        print(f"[DATA] Suhu={suhu}°C | Gerakan={gerakan} | Buzzer={buzzer_state}")

    except Exception as e:
        print("[ERROR]", e)

# -----------------------------
# MQTT Client
# -----------------------------
mqtt_client = mqtt.Client(protocol=mqtt.MQTTv311)
mqtt_client.on_connect = on_connect
mqtt_client.on_disconnect = on_disconnect
mqtt_client.on_message = on_message

def mqtt_loop():
    while True:
        try:
            mqtt_client.connect(BROKER, PORT, 60)
            mqtt_client.loop_forever()
        except Exception as e:
            print("MQTT reconnecting:", e)
            time.sleep(5)

Thread(target=mqtt_loop, daemon=True).start()

# -----------------------------
# DASHBOARD
# -----------------------------
app = Dash(__name__)
app.title = "IoT Dashboard - Dark Mode Wave"

COLOR_PRIMARY = "#00AEEF"
COLOR_BG = "#0A0A0A"
COLOR_CARD = "#1A1A1A"
TEXT_COLOR = "#FFFFFF"

app.layout = html.Div(style={
    "display": "flex",
    "height": "100vh",
    "fontFamily": "Segoe UI",
    "backgroundColor": COLOR_BG,
    "color": TEXT_COLOR
}, children=[
    html.Div([
        html.Div("AGRISHIELD IOT", style={
            "fontSize": "26px", "fontWeight": "bold",
            "margin": "20px 0", "textAlign": "center",
            "color": COLOR_PRIMARY
        }),
    ], style={"width": "240px", "backgroundColor": "#000"}),

    html.Div(style={"flex": 1, "padding": "20px"}, children=[
        html.Div([
            html.Div(id="suhu-text", className="info-card"),
            html.Div(id="kelembapan-text", className="info-card"),
            html.Div(id="gerakan-text", className="info-card"),
            html.Div(id="buzzer-text", className="info-card")
        ], style={
            "display": "grid",
            "gridTemplateColumns": "repeat(4, 1fr)",
            "gap": "20px",
            "marginTop": "25px"
        }),

        html.Div([
            dcc.Graph(id="suhu-graph", className="graph-card"),
            dcc.Graph(id="kelembapan-graph", className="graph-card"),
            dcc.Graph(id="gerakan-graph", className="graph-card")
        ], style={"marginTop": "25px"}),

        dcc.Interval(id="update-interval", interval=2000, n_intervals=0)
    ])
])

app.index_string = '''
<!DOCTYPE html>
<html>
<head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
        body { background-color: #0A0A0A !important; color: white !important; margin: 0; overflow-x: hidden; }
        .info-card {
            background-color: #1A1A1A;
            padding: 25px;
            border-radius: 15px;
            text-align: center;
            font-weight: bold;
            box-shadow: 0 0 20px rgba(0, 174, 239, 0.2);
            transition: transform 0.2s ease;
        }
        .info-card:hover { transform: scale(1.05); }
        .graph-card {
            background-color: #1A1A1A;
            border-radius: 15px;
            padding: 10px;
            box-shadow: 0 0 25px rgba(0, 174, 239, 0.15);
        }
    </style>
</head>
<body>
    {%app_entry%}
    <footer>{%config%}{%scripts%}{%renderer%}</footer>
</body>
</html>
'''

# -----------------------------
# DASH CALLBACK
# -----------------------------
@app.callback(
    [Output("suhu-text", "children"),
     Output("kelembapan-text", "children"),
     Output("gerakan-text", "children"),
     Output("buzzer-text", "children"),
     Output("suhu-graph", "figure"),
     Output("kelembapan-graph", "figure"),
     Output("gerakan-graph", "figure")],
    [Input("update-interval", "n_intervals")]
)
def update_dashboard(n):
    global buzzer_state

    with data_lock:
        suhu_last = suhu_data[-1] if suhu_data else None
        kelembapan_last = kelembapan_data[-1] if kelembapan_data else None
        gerakan_last = gerakan_data[-1] if gerakan_data else None
        ts = timestamp_data.copy()
        suhu = suhu_data.copy()
        kelembapan = kelembapan_data.copy()
        gerakan = gerakan_data.copy()
        buzzer_now = buzzer_state

    suhu_text = f"🌡️ Suhu: {suhu_last} °C" if suhu_last else "🌡️ Menunggu data..."
    kelembapan_text = f"💧 Kelembapan: {kelembapan_last} %" if kelembapan_last else "💧 Menunggu data..."
    gerakan_text = f"🚶 Gerakan: {'Terdeteksi' if gerakan_last == 1 else 'Tidak ada'}"

    buzzer_color = "#FF4C4C" if buzzer_now == "ON" else "#888"
    buzzer_icon = "🔔" if buzzer_now == "ON" else "🔕"
    buzzer_status = "MENYALA" if buzzer_now == "ON" else "MATI"

    buzzer_text = html.Div(
        [html.Div(buzzer_icon, style={"fontSize": "30px"}), buzzer_status],
        style={"textAlign": "center", "color": buzzer_color, "fontWeight": "bold", "fontSize": "18px"}
    )

    # Grafik Gelombang
    def make_wave(x, y, title, color, fill):
        fig = go.Figure()
        if y:
            fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=color, width=3), fill="tozeroy", fillcolor=fill))
        fig.update_layout(
            title=title,
            paper_bgcolor=COLOR_CARD,
            plot_bgcolor=COLOR_CARD,
            font=dict(color="white"),
            margin=dict(l=40, r=20, t=50, b=40),
            xaxis=dict(showgrid=False),
            yaxis=dict(gridcolor="rgba(255,255,255,0.1)")
        )
        return fig

    suhu_fig = make_wave(ts, suhu, "🌡️ Suhu (°C)", "#FF6B6B", "rgba(255,107,107,0.3)")
    kelembapan_fig = make_wave(ts, kelembapan, "💧 Kelembapan (%)", "#00C2FF", "rgba(0,194,255,0.3)")

    gerakan_fig = go.Figure()
    if gerakan:
        gerakan_fig.add_trace(go.Bar(x=ts, y=gerakan, marker_color="#00FF9C", opacity=0.8))
    gerakan_fig.update_layout(
        title="🚶 Gerakan (1=Ya, 0=Tidak)",
        paper_bgcolor=COLOR_CARD,
        plot_bgcolor=COLOR_CARD,
        font=dict(color="white"),
        yaxis=dict(range=[-0.2, 1.2]),
        margin=dict(l=40, r=20, t=50, b=40),
        xaxis=dict(showgrid=False)
    )

    return suhu_text, kelembapan_text, gerakan_text, buzzer_text, suhu_fig, kelembapan_fig, gerakan_fig


# -----------------------------
# Jalankan App
# -----------------------------
if __name__ == "__main__":
    app.run(debug=True)
