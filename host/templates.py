# templates.py

HTML_PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Cognitive Labot SPA</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link href="https://assets.calendly.com/assets/external/widget.css" rel="stylesheet">
<script src="https://assets.calendly.com/assets/external/widget.js" type="text/javascript"></script>
<script type="text/javascript" src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<style>
    html, body { height: 100%; margin: 0; }
    body {
        font-family: Inter, Arial, sans-serif;
        padding: 24px;
        background: #0f1222 url('{{ url_for('static', filename='wallpaper.png') }}') no-repeat center;
        background-size: cover;
        color: #e2e8f0;
    }
    .container { max-width: 96%; margin: 0 auto; }
    h1 {
        color: #ffffff; margin: 0 0 24px 0; font-weight: 800; font-size: 36px; letter-spacing: -0.5px;
        background: linear-gradient(135deg, #ffffff 0%, #93c5fd 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        text-shadow: 0 4px 16px rgba(0,0,0,0.3);
    }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
    .card { background: rgba(255,255,255,0.95); border-radius: 16px;
            box-shadow: 0 12px 28px rgba(0,0,0,0.25); overflow: hidden;
            display: flex; flex-direction: column; min-height: 220px; cursor: pointer;
            border: 1px solid rgba(255, 255, 255, 0.4);
            transition: transform 0.25s cubic-bezier(0.4, 0, 0.2, 1), box-shadow 0.25s cubic-bezier(0.4, 0, 0.2, 1);
    }
    .card:hover {
        transform: translateY(-6px) scale(1.01);
        box-shadow: 0 20px 40px rgba(59, 130, 246, 0.3);
    }
    .card header { background: linear-gradient(135deg, #4f46e5, #2563eb); color: #fff; padding: 16px 20px; font-weight: 700; font-size: 18px; }
    .card .body { padding: 20px; display: grid; gap: 14px; color: #334155; }
    .btn { padding: 10px 18px; border-radius: 10px; border: none; cursor: pointer; background: linear-gradient(135deg, #3b82f6, #2563eb); color: #fff; font-weight: 600; box-shadow: 0 6px 14px rgba(37,99,235,0.35); transition: all 0.2s ease; }
    .btn:hover { transform: translateY(-2px); filter: brightness(1.1); box-shadow: 0 8px 20px rgba(37,99,235,0.5); }
    .btn:active { transform: translateY(0); }
    .btn.secondary { background: linear-gradient(135deg, #10b981, #059669); box-shadow: 0 6px 14px rgba(16,185,129,0.35); }
    .btn.danger { background: linear-gradient(135deg, #ef4444, #dc2626); box-shadow: 0 6px 14px rgba(239,68,68,0.35); }
    .hidden { display: none; }
    .row { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
    .col { display: flex; flex-direction: column; gap: 10px; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    select, input[type="date"], input[type="time"] { padding: 8px 12px; border-radius: 8px; border: 1px solid #cbd5e1; font-family: inherit; }
    .status { font-size: 13px; color: #1e293b; margin-top: 8px; background: #f1f5f9; padding: 10px 14px; border-radius: 8px; border-left: 4px solid #3b82f6; font-weight: 500; }
    .table-wrap { overflow-x: auto; }

    /* --- SIDE-BY-SIDE FULL PAGE BREADBOARD LAYOUT --- */
    .workspace-split {
        display: grid;
        grid-template-columns: 1fr 1.3fr;
        gap: 24px;
        align-items: start;
        margin-top: 16px;
    }
    @media (max-width: 1400px) {
        .workspace-split {
            grid-template-columns: 1fr;
        }
    }
    .panel-card {
        background: rgba(255, 255, 255, 0.98);
        border: 1px solid rgba(226, 232, 240, 0.9);
        border-radius: 16px;
        padding: 24px;
        box-shadow: 0 16px 36px rgba(15, 23, 42, 0.18);
        backdrop-filter: blur(12px);
    }
    .right-sidebar {
        position: sticky;
        top: 20px;
        max-height: calc(100vh - 40px);
        overflow-y: auto;
        border-top: 4px solid #3b82f6;
    }
    .left-panel {
        border-top: 4px solid #6366f1;
    }

    /* --- NEW BREADBOARD UI STYLES --- */
    .breadboard-container {
        overflow-x: auto; white-space: nowrap;
        padding-bottom: 8px;
        margin-bottom: 12px;
        background: #fff;
        border: 1px solid #ddd;
        border-radius: 8px; }

    table.physical-grid {
        border-collapse: separate;
        border-spacing: 4px;
        background: #f7f9ff; padding: 10px;
        display: inline-table;
        min-width: 100%;
    }

    table.physical-grid th, table.physical-grid td {
        border: 1px solid #cdd2e7; text-align: center;
        padding: 0;
    }

    /* Column Headers (1-28) */
    table.physical-grid thead th {
        background: #eef2ff; color: #555;
        font-size: 10px;
        font-weight: 700;
        min-width: 32px;
        height: 20px;
        border-radius: 4px; }

    /* Row Headers (A-I) */
    th.row-label {
        background: #eef2ff; color: #2e3192; font-weight: 800; font-size: 12px;
        width: 40px; min-width: 40px; text-align: center; border-radius: 4px;
    }

    /* The Holes (Cells) */
    td.cell {
        width: 32px; height: 32px; border-radius: 50%;
        background: radial-gradient(circle at 30% 30%, #f0f0f0 1px, #d0d0d0 3px, #a0a0a0 100%); box-shadow: inset 1px 1px 2px rgba(0,0,0,0.2);
        cursor: pointer; transition: transform 0.1s; border: 1px solid #ccc; color: transparent; font-size: 9px; vertical-align: middle;
    }

    td.cell:hover { transform: scale(1.1); box-shadow: 0 0 5px rgba(15,140,255,0.5); color: #aaa; }
    td.cell.selected { box-shadow: 0 0 0 3px #8e44ad; transform: scale(1.2); z-index: 10; border-color: #8e44ad; }

    /* GR Row Styling */
    tr.ground-row th { background: #ffe8e8 !important; color: #a03333 !important; }
    tr.ground-row td { border-color: #ffcccc; }

    td.cell.faded { opacity: 1; filter: saturate(1.2); background: radial-gradient(circle at 40% 40%, #fff 2px, #0f8cff 5px, #004080 100%); box-shadow: 0 0 8px rgba(15,140,255,0.6); }
    td.cell.faded-gnd { opacity: 1; filter: saturate(1.2); background: radial-gradient(circle at 40% 40%, #fff 2px, #444 5px, #111 100%); box-shadow: 0 0 8px rgba(0,0,0,0.6); }
    td.cell.probe-red { background: radial-gradient(circle at 40% 40%, #fff 2px, #ff3333 5px, #7a0000 100%) !important; box-shadow: 0 0 10px rgba(255, 51, 51, 0.65) !important; border-color: #ff3333 !important; }
    td.cell.probe-black { background: radial-gradient(circle at 40% 40%, #fff 2px, #333 5px, #000 100%) !important; box-shadow: 0 0 10px rgba(0, 0, 0, 0.55) !important; border-color: #111 !important; }/* --- NEW: Dark Pink style for the Black Probe placement --- */
    td.cell.probe-darkpink { background: radial-gradient(circle at 40% 40%, #fff 2px, #ff1493 5px, #8b008b 100%) !important;
box-shadow: 0 0 10px rgba(255, 20, 147, 0.65) !important; border-color: #ff1493 !important; 
}

    .flash-ok { animation: flashGreen 650ms ease; }
    @keyframes flashGreen { 0% { background: #c2f7cf; } 100% { background: #fff; } }
    .toast { position: fixed; bottom: 20px; right: 20px; background: #222; color: #fff; padding: 10px 14px; border-radius: 6px; box-shadow: 0 6px 16px rgba(0,0,0,0.35); display: none; z-index: 9999; }
    .toast.show { display: block; }
    .kbd { font-family: monospace; background:#eee; border-radius:4px; padding:2px 6px; }
    .section { background: rgba(255,255,255,0.95); border-radius: 12px; box-shadow: 0 10px 24px rgba(0,0,0,0.25); margin-top: 16px; padding: 16px; }
    .back-row { margin-bottom: 8px; }

    /* Probe button UX states */
    .btn.probe-active { outline: 3px solid rgba(15,140,255,0.35); filter: brightness(1.05); }
    .btn.probe-inuse { background: #9b9b9b !important; color: #fff !important; box-shadow: none !important; }

    /* Tray Styles */
    td.tray-cell { border-radius: 6px; background: #fff; border: 1px solid #ccc; width: auto; height: 50px; color: #333; font-size: 11px; vertical-align: middle; padding: 4px; color: #333 !important; }
    td.tray-cell:hover { background: #f0f8ff; border-color: #0f8cff; }
    .tray-id { font-weight: bold; color: #2e3192; font-size: 12px; }
    .tray-val { font-size: 10px; color: #555; }

    /* Canvas Schematic Editor */
    .canvas-wrap { background: #f8fbff; border: 2px solid #9dd1ff; border-radius: 12px; padding: 8px; }
    .toolbar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
    .tool-btn { background: #eef2ff; border: 1px solid #cdd2e7; border-radius: 8px; padding: 8px 12px; cursor: pointer; font-weight: 600; color: #333; }
    .tool-btn.active { background: #5556ff; color: #fff; border-color: #2e3192; }

    /* Manual Jog cluster layout */
    .jog-cluster { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; margin-top: 10px; }
    .arrow-pad { display: grid; grid-template-columns: 56px 56px 56px; grid-template-rows: 56px 56px; gap: 8px; align-items: center; justify-items: center; padding: 10px; background: #f8fbff; border: 1px solid #cdd2e7; border-radius: 12px; }
    .arrow-pad button { width: 56px; height: 56px; border-radius: 12px; font-size: 18px; font-weight: 800; }
    .arrow-up { grid-column: 2; grid-row: 1; }
    .arrow-left { grid-column: 1; grid-row: 2; }
    .arrow-down { grid-column: 2; grid-row: 2; }
    .arrow-right { grid-column: 3; grid-row: 2; }
    .z-pad { display: flex; flex-direction: column; gap: 8px; padding: 10px; background: #f8fbff; border: 1px solid #cdd2e7; border-radius: 12px; }
    .z-pad button { width: 120px; height: 56px; border-radius: 12px; font-size: 14px; font-weight: 800; }
    .home-pad { display: flex; flex-direction: column; gap: 8px; padding: 10px; background: #fff7e6; border: 1px solid #ffd59a; border-radius: 12px; }
    .home-pad button { width: 140px; height: 56px; border-radius: 12px; font-size: 14px; font-weight: 800; background: #ff9800; box-shadow: 0 6px 14px rgba(255,152,0,0.35); color: #fff; }
    
    /* ── Robot Gantry Crosshair ── */
    .robot-bar-x {
        position: fixed;
        height: 6px;
        border-radius: 3px;
        background: linear-gradient(90deg, transparent 0%, rgba(0,230,118,0.25) 10%, rgba(0,230,118,0.55) 50%, rgba(0,230,118,0.25) 90%, transparent 100%);
        pointer-events: none;
        z-index: 9998;
        opacity: 0;
        transition: opacity 1.5s ease, top 0.3s ease-out;
    }
    .robot-bar-y {
        position: fixed;
        width: 6px;
        border-radius: 3px;
        background: linear-gradient(180deg, transparent 0%, rgba(0,230,118,0.25) 10%, rgba(0,230,118,0.55) 50%, rgba(0,230,118,0.25) 90%, transparent 100%);
        pointer-events: none;
        z-index: 9998;
        opacity: 0;
        transition: opacity 1.5s ease, left 0.3s ease-out;
    }
    .robot-crosshair {
        position: fixed;
        width: 10px;
        height: 10px;
        border-radius: 50%;
        background: rgba(0,230,118,0.85);
        box-shadow: 0 0 8px rgba(0,255,136,0.7);
        pointer-events: none;
        z-index: 9999;
        opacity: 0;
        transform: translate(-50%, -50%);
        transition: opacity 1.5s ease, top 0.3s ease-out, left 0.3s ease-out;
    }
    .robot-bar-x.active, .robot-bar-y.active, .robot-crosshair.active { opacity: 1; }
    .robot-bar-x.idle, .robot-bar-y.idle, .robot-crosshair.idle { opacity: 0.15; }
</style>
</head>
<body>

{# --- JINJA MACRO FOR BREADBOARD --- #}
{% macro render_board(id_prefix, rows, cols) %}
<div class="breadboard-container">
  <table class="physical-grid" id="{{ id_prefix }}">
    <thead>
      <tr>
        <th style="background:transparent; border:none;"></th>
        {% for c in cols %}
          <th>{{ c }}</th>
        {% endfor %}
      </tr>
    </thead>
    <tbody>
      {% for r in rows %}
      <tr>
        <th class="row-label">{{ r }}</th>
        {% for c in cols %}
          <td class="cell" data-slot="{{ r }}{{ c }}" title="{{ r }}{{ c }}">{{ r }}{{ c }}</td>
        {% endfor %}
      </tr>
      {% endfor %}
      <tr class="ground-row">
        <th class="row-label">GR</th>
        {% for c in cols %}
          <td class="cell" data-slot="GR{{ c }}" title="GR{{ c }}">GR{{ c }}</td>
        {% endfor %}
      </tr>
    </tbody>
  </table>
</div>
{% endmacro %}

{# --- NEW JINJA MACRO FOR 6x4 TRAY --- #}
{% macro render_tray(id_prefix) %}
<div class="breadboard-container">
  <table class="physical-grid" id="{{ id_prefix }}" style="table-layout: fixed; width: 100%;"> 
    <thead>
      <tr>
        <th style="background:transparent; border:none; width: 40px;"></th> <th>A</th><th>B</th><th>C</th><th>D</th><th>E</th><th>F</th>
      </tr>
    </thead>
    <tbody>
    {% set tray_cols = ['A', 'B', 'C', 'D', 'E', 'F'] %}
    {% set tray_rows = [1, 2, 3, 4] %}
    {% for r in tray_rows %}
      <tr>
        <th class="row-label">{{ r }}</th>
        {% for c in tray_cols %}
          {% set slot_name = 'T' ~ c ~ r %}
          {% set details = inventory.get(slot_name) %}
          {% if details %}
            <td class="tray-cell cell" data-slot="{{ slot_name }}" style="cursor: pointer;">
              <div class="tray-id">{{ slot_name }} ({{ details.get('type', '') }})</div>
              <div class="tray-val" style="font-weight: bold; font-size: 13px;">{{ details.get('value','') }}</div>
              <div style="font-size:9px; color:#0f8cff; margin-top:2px;">Qty: {{ details.get('count', 0) }}</div>
            </td>
          {% else %}
            <td class="tray-cell cell faded" data-slot="{{ slot_name }}" style="background:#f4f4f4; cursor: not-allowed; opacity: 0.6;">
              <div class="tray-id" style="color:#aaa;">{{ slot_name }}</div>
              <div class="tray-val" style="color:#aaa;">Empty</div>
            </td>
          {% endif %}
        {% endfor %}
      </tr>
    {% endfor %}
    </tbody>
  </table>
</div>
{% endmacro %}

<div class="container">
    <h1>Cognitive Labot</h1>

    <div id="mainMenu" class="cards">
        <div class="card" onclick="openSection('schedule')">
            <header>Schedule a Meeting</header>
            <div class="body">
                <p>Plan collaboration, reviews, or lab time. Book via Calendly.</p>
                <button class="btn">Open</button>
            </div>
        </div>
        <div class="card" onclick="openSection('designer')">
            <header>Schematic Editor (Canvas)</header>
            <div class="body">
                <p>Draw resistors, capacitors, a battery, ground, and variable voltage. Connect ports with wires. Compile to safe slots.</p>
                <button class="btn">Open</button>
            </div>
        </div>
        <div class="card" onclick="openSection('upload')">
            <header>Upload Schematic & Measure</header>
            <div class="body">
                <p>Upload a KiCad schematic, visualize occupied slots, and control RED/BLACK probes.</p>
                <button class="btn">Open</button>
            </div>
        </div>
        <div class="card" onclick="openSection('manual')">
            <header>Manual Control Center</header>
            <div class="body">
                <p>Jog axes, move to any slot, and interact with trays. Safety-aware pick/place workflow.</p>
                <button class="btn">Open</button>
            </div>
        </div>
        <div class="card" onclick="openSection('calibration')">
            <header>Calibration Tool</header>
            <div class="body">
                <p>Fine-tune the probe offsets interactively with repeated test cycles.</p>
                <button class="btn">Open</button>
            </div>
        </div>
    </div>

    <div id="scheduleSection" class="section hidden">
        <div class="back-row"><button class="btn" onclick="backToMenu()">← Back to Menu</button></div>
        <h2>Schedule a Meeting</h2>
        <div class="table-wrap" style="margin-top:8px;">
            <div class="calendly-inline-widget" data-url="https://calendly.com/cognitivelabot/30min" style="min-width:320px;height:700px;"></div>
        </div>
    </div>

    <div id="designerSection" class="section hidden" style="background: transparent; box-shadow: none; padding: 0;">
        <div class="back-row"><button class="btn" onclick="backToMenu()">← Back to Menu</button></div>
        <div class="workspace-split">
            <div class="panel-card left-panel">
                <h2 style="margin-top: 0; color: #1e293b; border-bottom: 2px solid #e2e8f0; padding-bottom: 12px;">🎨 Schematic Editor (Canvas)</h2>
                <div class="col">
                    <div class="toolbar" style="display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px;">
                        <button id="tool-select" class="tool-btn active" onclick="setTool('select')">Select/Move</button>
                        <button id="tool-wire" class="tool-btn" onclick="setTool('wire')">Wire</button>
                        <button id="tool-add-res" class="tool-btn" onclick="addComponent('R')">Add Resistor</button>
                        <button id="tool-add-cap" class="tool-btn" onclick="addComponent('C')">Add Capacitor</button>
                        <button id="tool-add-diode" class="tool-btn" onclick="addComponent('D')">Add Diode</button>
                        <button id="tool-add-bat" class="tool-btn" onclick="addComponent('V')">Add Battery</button>
                        <button id="tool-add-gnd" class="tool-btn" onclick="addComponent('GND')">Add Ground</button>
                        <button id="tool-add-vk" class="tool-btn" onclick="addComponent('VK')">Add Var Voltage</button>
                    </div>
                    <div class="canvas-wrap" style="display: flex; justify-content: center; background: #f8fafc; border: 2px dashed #cbd5e1; border-radius: 12px; padding: 12px; overflow: hidden;">
                        <canvas id="schematicCanvas" width="700" height="420" style="max-width: 100%; height: auto; background: #ffffff; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.05);"></canvas>
                    </div>
                    <div class="row" style="margin-top:12px; justify-content: flex-start;">
                        <button class="btn" onclick="applyCanvasPlan()">Apply Plan</button>
                        <button class="btn secondary" onclick="buildFromDesigner()">Build Circuit</button>
                        <button class="btn" style="background: #20c997; box-shadow: 0 6px 14px rgba(32,201,151,0.35);" onclick="announceCircuit()">🔊 Announce</button>
                        <button class="btn" style="background: #e67e22; box-shadow: 0 6px 14px rgba(230,126,34,0.35);" onclick="openSaveLibraryModal()">💾 Save to Library</button>
                        <button class="btn danger" onclick="clearCanvas()">Clear</button>
                        <button class="btn" style="background: #8e44ad; box-shadow: 0 6px 14px rgba(142,68,173,0.35);" onclick="measureDesignerVoltage()">Measure Voltage</button>
                        <button class="btn secondary" onclick="doneMeasureDesigner()">Measure Done</button>
                    </div>
                    <div id="designerStatus" class="status">Tip: Wire tool: click a port circle and drag to another to connect. Ctrl+R to rotate, Delete to remove.</div>
                </div>
            </div>

            <div class="panel-card right-sidebar">
                <h2 style="margin-top: 0; color: #1e293b; border-bottom: 2px solid #e2e8f0; padding-bottom: 12px;">🔌 Live Breadboard & Inventory</h2>
                <div style="margin-top:12px;">
                    <h4 style="color: #475569; margin-bottom: 8px;">Physical Grid Preview (Live Mirror)</h4>
                    <div class="breadboard-container">
                        {{ render_board('designerGrid', rows, cols) }}
                    </div>
                </div>
                
                <div class="table-wrap" style="margin-top:20px; border-top: 1px solid #e2e8f0; padding-top: 16px;">
                    <h4 style="color: #475569; margin-bottom: 8px;">Component Tray & Inventory</h4>
                    {{ render_tray('designerTray') }}
                </div>
            </div>
        </div>
    </div>  

    <div id="uploadSection" class="section hidden" style="background: transparent; box-shadow: none; padding: 0;">
        <div class="back-row"><button class="btn" onclick="backToMenu()">← Back to Menu</button></div>
        <div class="workspace-split">
            <div class="panel-card left-panel">
                <h2 style="margin-top: 0; color: #1e293b; border-bottom: 2px solid #e2e8f0; padding-bottom: 12px;">📁 Upload Schematic & Probe Control</h2>
                <form id="uploadForm">
                    <div class="row">
                        <input type="file" id="fileInput" name="file" accept=".kicad_sch" required style="background: #f8fafc; border: 1px solid #cbd5e1; padding: 8px; border-radius: 8px; flex: 1;">
                        <button type="submit" class="btn">Upload</button>
                    </div>
                </form>
                <div class="status" id="uploadStatus"></div>
                <div id="recognitionStatus" style="margin-top: 10px; font-weight: bold; color: #2e3192; font-size: 15px; background: #eef2ff; padding: 12px; border-radius: 10px; display: none; border: 1px solid #cdd2e7;"></div>

                <div id="circuitGraph" style="width: 100%; height: 350px; background: #fff; border: 1px solid #cbd5e1; border-radius: 12px; margin-top: 12px; display: none; box-shadow: 0 4px 12px rgba(0,0,0,0.05);"></div>

                <div id="probeControls" class="hidden">
                    <div class="row" style="margin-top:12px;">
                        <button id="redToggle" class="btn secondary">Select RED Probe</button>
                        <button id="blackToggle" class="btn secondary">Select BLACK Probe</button>
                        <button id="executeMeasureBtn" class="btn" style="background: #8e44ad; box-shadow: 0 6px 14px rgba(142,68,173,0.35);">Measure Voltage</button>
                        <button id="doneMeasure" class="btn">Measurement Done</button>
                        <button class="btn" style="background: #20c997; box-shadow: 0 6px 14px rgba(32,201,151,0.35);" onclick="announceCircuit()">🔊 Announce</button>
                        <button class="btn" style="background: #e67e22; box-shadow: 0 6px 14px rgba(230,126,34,0.35);" onclick="openSaveLibraryModal()">💾 Save to Library</button>
                        <button id="buildBtn" class="btn secondary">Build Circuit</button>
                        <button id="nextCircuitBtn" class="btn danger">Next Circuit</button>
                    </div>
                    <div class="status" id="probeStatus" style="margin-top: 12px;">Select RED or BLACK then click a grid cell or a NET in the graph to queue.</div>
                </div>
            </div>

            <div class="panel-card right-sidebar">
                <h2 style="margin-top: 0; color: #1e293b; border-bottom: 2px solid #e2e8f0; padding-bottom: 12px;">🔌 Probe Grid & Inventory</h2>
                <div style="margin-top:12px;">
                    <h4 style="color: #475569; margin-bottom: 8px;">Probe Control Grid</h4>
                    <div class="breadboard-container">
                        {{ render_board('probeGrid', rows, cols) }}
                    </div>
                </div>
                
                <div class="table-wrap" style="margin-top:20px; border-top: 1px solid #e2e8f0; padding-top: 16px;">
                    <h4 style="color: #475569; margin-bottom: 8px;">Component Tray Preview</h4>
                    {{ render_tray('uploadTray') }}
                </div>
            </div>
        </div>
    </div>

    <div id="calibrationSection" class="section hidden">
        <div class="back-row"><button class="btn" onclick="backToMenu()">← Back to Menu</button></div>
        <h2>Probe Calibration Tool</h2>
        <div class="row">
            <label>Pick Slot:</label>
            <input type="text" id="calPickSlot" value="A19" style="width: 80px;">
            <label>Place Slot:</label>
            <input type="text" id="calPlaceSlot" value="A1" style="width: 80px;">
        </div>
        <div class="row">
            <label>X Offset:</label>
            <input type="number" step="0.1" id="calOffsetX" value="12.0" style="width: 80px;">
            <label>Y Offset:</label>
            <input type="number" step="0.1" id="calOffsetY" value="0.0" style="width: 80px;">
        </div>
        <div class="row" style="margin-top: 15px;">
            <button class="btn" onclick="runCalibration()">Run Calibration Cycle</button>
        </div>
        <div class="status" id="calStatus">Ready to run calibration.</div>
    </div>

    <div id="manualSection" class="section hidden">
        <div class="back-row"><button class="btn" onclick="backToMenu()">← Back to Menu</button></div>
        <h2>Manual Control Center</h2>
        <div class="row">
            <label for="stepSize">Step Size:</label>
            <select id="stepSize">
                <option value="1">1 mm</option>
                <option value="10" selected>10 mm</option>
                <option value="50">50 mm</option>
            </select>
            <button id="clearBtn" class="btn danger">Clear Board</button>
        </div>

        <div class="jog-cluster">
            <div class="arrow-pad" aria-label="XY jog arrows">
                <button id="xUpBtn" class="btn secondary arrow-up" title="X Up/Back">▲</button>
                <button id="yLeftBtn" class="btn secondary arrow-left" title="Y Left">◄</button>
                <button id="xDownBtn" class="btn secondary arrow-down" title="X Down/Front">▼</button>
                <button id="yRightBtn" class="btn secondary arrow-right" title="Y Right">►</button>
            </div>

            <div class="z-pad" aria-label="Z jog buttons">
                <button id="zUpBtn" class="btn secondary" title="Z Up">PageUp Z+</button>
                <button id="zDownBtn" class="btn secondary" title="Z Down">PageDown Z-</button>
            </div>

            <div class="home-pad" aria-label="Home controls">
                <button id="goHomeBtn" class="btn" title="Return robot to home">Go Home</button>
                <div class="status" id="homeStatus">Ready.</div>
            </div>
        </div>

        <div class="status" id="jogStatus">
            Keyboard: Use <span class="kbd">←</span> <span class="kbd">→</span> for Y,
            <span class="kbd">↑</span> <span class="kbd">↓</span> for X,
            <span class="kbd">PageUp</span>/<span class="kbd">PageDown</span> for Z.
        </div>

        <div class="table-wrap" style="margin-top:12px;">
            <h4>Board Grid</h4>
            {{ render_board('boardGrid', rows, cols) }}
        </div>

        <div class="table-wrap" style="margin-top:12px;">
            <h4>Component Trays (6x4)</h4>
            {{ render_tray('trayGrid') }}
        </div>

        <div class="row" style="margin-top:8px;">
            <button id="pickBtn" class="btn">Pick</button>
            <button id="placeBtn" class="btn">Place</button>
            <button id="pickProbeBtn" class="btn secondary">Pick Probe</button>
            <button id="placeProbeBtn" class="btn secondary">Place Probe</button>
        </div>
        <div class="status" id="manualStatus">Select a tray cell to Move XY, then press Pick/Place.</div>
    </div>
</div>

<div class="toast" id="toast"></div>

<script>
// --- CORE APP LOGIC ---
let redActive = false;
let blackActive = false;
let occupiedSlots = new Set(['GR1', 'GR3']);
let groundSlots = new Set(['GR1', 'GR3']);
let isHoldingComponent = false;
let selectedTrayCell = null;
let selectedBoardCell = null;
let targetRedNet = null;
let targetBlackNet = null;
window.isRobotMoving = false;
let lastParsedNetlist = null;
let circuitNetwork = null;

const canvas = document.getElementById('schematicCanvas');
const ctx = canvas.getContext('2d');

let components = [];
let wires = [];
let nextId = 1;
let tool = 'select';
let dragging = null;
let wiring = null;
let hover = null;
const PORT_RADIUS = 5;
const COMP_W = 120;
const COMP_H = 50;
const GRID = 10;

function snap(val) { return Math.round(val / GRID) * GRID; }

document.addEventListener('DOMContentLoaded', () => {
    applyOccupancy('designerGrid');
    applyOccupancy('probeGrid');
    applyOccupancy('boardGrid');
});

function showToast(msg) {
    const t = document.getElementById('toast');
    t.textContent = msg; t.classList.add('show');
    setTimeout(() => t.classList.remove('show'), 2500);
}

function showCriticalError(msg) {
    document.getElementById('criticalErrorText').textContent = msg;
    document.getElementById('criticalErrorModal').style.display = 'flex';
}

function openSection(section) {
    document.getElementById('mainMenu').classList.add('hidden');
    document.getElementById('scheduleSection').classList.add('hidden');
    document.getElementById('designerSection').classList.add('hidden');
    document.getElementById('uploadSection').classList.add('hidden');
    document.getElementById('manualSection').classList.add('hidden');
    document.getElementById('calibrationSection').classList.add('hidden');
    if (section === 'schedule') document.getElementById('scheduleSection').classList.remove('hidden');
    if (section === 'designer') document.getElementById('designerSection').classList.remove('hidden');
    if (section === 'upload') document.getElementById('uploadSection').classList.remove('hidden');
    if (section === 'manual') document.getElementById('manualSection').classList.remove('hidden');
    if (section === 'calibration') document.getElementById('calibrationSection').classList.remove('hidden');
}

function backToMenu() {
    document.getElementById('mainMenu').classList.remove('hidden');
    document.getElementById('scheduleSection').classList.add('hidden');
    document.getElementById('designerSection').classList.add('hidden');
    document.getElementById('uploadSection').classList.add('hidden');
    document.getElementById('manualSection').classList.add('hidden');
    document.getElementById('calibrationSection').classList.add('hidden');
}

// --- CANVAS & GRAPH DRAWING ---
function drawGrid() {
    ctx.fillStyle = '#ccc';
    for(let x=0; x<=canvas.width; x+=GRID) {
        for(let y=0; y<=canvas.height; y+=GRID) {
            ctx.beginPath(); ctx.arc(x, y, 1, 0, Math.PI*2); ctx.fill();
        }
    }
}

let canvasProbes = {
    red: { x: 30, y: 30, r: 12, color: '#ff3333', attachedTo: null, isProbe: true },
    black: { x: 70, y: 30, r: 12, color: '#333333', attachedTo: null, isProbe: true }
};

function drawCircuitGraph(parsedNetlist) {
    const container = document.getElementById('circuitGraph');
    if (!container) return;
    if (!parsedNetlist || !parsedNetlist.components || !parsedNetlist.nets) { container.style.display = 'none'; return; }
    const nodes = []; const edges = [];
    (parsedNetlist.components || []).forEach((comp) => {
        if (!comp || !comp.ref) return;
        nodes.push({ id: comp.ref, label: comp.ref, shape: 'box', color: '#eef2ff' });
    });
    Object.keys(parsedNetlist.nets || {}).forEach((netName) => {
        nodes.push({ id: netName, label: netName, shape: 'circle', color: '#ffb3ba', font: { color: '#900' } });
    });
    Object.keys(parsedNetlist.nets || {}).forEach((netName) => {
        const conns = parsedNetlist.nets[netName] || [];
        conns.forEach((c) => {
            const ref = c && c.ref; if (!ref) return;
            edges.push({ from: ref, to: netName });
        });
    });
    const data = { nodes: new vis.DataSet(nodes), edges: new vis.DataSet(edges) };
    const options = {
        layout: { hierarchical: { enabled: true, direction: 'UD', sortMethod: 'directed', nodeSpacing: 150, levelSeparation: 100 } },
        physics: { enabled: false }, interaction: { hover: true },
        nodes: { font: { size: 16, face: 'monospace', color: '#333' }, borderWidth: 2 },
        edges: { color: { color: '#0f8cff', highlight: '#ff5555' }, width: 2, smooth: { type: 'orthogonal' } }
    };
    circuitNetwork = new vis.Network(container, data, options);
    circuitNetwork.on("click", function(params) {
        if (window.isRobotMoving) { showToast('Robot is moving. Please wait.'); return; }
        if (!params || !params.nodes || params.nodes.length === 0) return;
        const clickedId = params.nodes[0];
        const isNet = parsedNetlist.nets && Object.prototype.hasOwnProperty.call(parsedNetlist.nets, clickedId);
        if (!isNet) return;
        if (!redActive && !blackActive) { showToast('Select RED or BLACK first.'); return; }
        const probeStatus = document.getElementById('probeStatus');
        if (redActive) {
            targetRedNet = clickedId; data.nodes.update({ id: clickedId, color: { background: '#ff3333' } });
            probeStatus.textContent = `RED target queued: ${clickedId}`; showToast(`RED queued: ${clickedId}`);
        } else if (blackActive) {
            targetBlackNet = clickedId; data.nodes.update({ id: clickedId, color: { background: '#333333', border: '#111' }, font: { color: '#fff' } });
            probeStatus.textContent = `BLACK target queued: ${clickedId}`; showToast(`BLACK queued: ${clickedId}`);
        }
    });
}

function setTool(t) {
    tool = t;
    document.querySelectorAll('.tool-btn').forEach(b => b.classList.remove('active'));
    if (document.getElementById('tool-'+t)) document.getElementById('tool-'+t).classList.add('active');
}

function addComponent(type) {
    const c = { id: nextId++, type, x: snap(100 + Math.random()*400), y: snap(80 + Math.random()*200), w: COMP_W, h: COMP_H, rot: 0, value: '' };
    components.push(c); renderCanvas();
}

function clearCanvas() {
    components = []; wires = []; nextId = 1;
    canvasProbes.red.attachedTo = null; canvasProbes.red.x = 30; canvasProbes.red.y = 30;
    canvasProbes.black.attachedTo = null; canvasProbes.black.x = 70; canvasProbes.black.y = 30;
    
    occupiedSlots = new Set(['GR1', 'GR3']); 
    groundSlots = new Set(['GR1', 'GR3']); // <-- RESET GROUND
    
    applyOccupancy('designerGrid'); renderCanvas();
    document.getElementById('designerStatus').textContent = 'Canvas cleared.';
}

function compPorts(c) {
    if (c.type === 'GND') { return { '1': { x: c.x, y: c.y - c.h/2 + 10 } }; }
    if (c.rot === 90) { return { '1': { x: c.x, y: c.y - c.w/2 + 10 }, '2': { x: c.x, y: c.y + c.w/2 - 10 } }; } 
    else { return { '1': { x: c.x - c.w/2 + 10, y: c.y }, '2': { x: c.x + c.w/2 - 10, y: c.y } }; }
}

function drawPort(x, y) {
    ctx.beginPath(); ctx.arc(x, y, PORT_RADIUS, 0, Math.PI*2);
    ctx.fillStyle = '#2e3192'; ctx.fill(); ctx.strokeStyle = '#5556ff'; ctx.stroke();
}

function drawResistor(c) {
    const ports = compPorts(c); const A = ports['1'], B = ports['2']; if (!A || !B) return;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2;
    if (c.rot === 90) {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x, c.y-15); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x, c.y+15); ctx.stroke();
        const startY = c.y-15, endY = c.y+15, midX = c.x; const seg = 8, amp = 10;
        ctx.beginPath(); ctx.moveTo(midX, startY); let dir = 1; const step = (endY - startY) / seg;
        for (let i=1;i<=seg;i++){ ctx.lineTo(midX + dir*amp, startY + i*step); dir *= -1; }
        ctx.stroke();
    } else {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x-15, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x+15, c.y); ctx.stroke();
        const startX = c.x-15, endX = c.x+15, midY = c.y; const seg = 8, amp = 10;
        ctx.beginPath(); ctx.moveTo(startX, midY); let dir = 1; const step = (endX - startX) / seg;
        for (let i=1;i<=seg;i++){ ctx.lineTo(startX + i*step, midY + dir*amp); dir *= -1; }
        ctx.stroke();
    }
    drawPort(A.x, A.y); drawPort(B.x, B.y);
}

function drawCapacitor(c) {
    const ports = compPorts(c); const A = ports['1'], B = ports['2']; if (!A || !B) return;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2;
    if (c.rot === 90) {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x, c.y-5); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x, c.y+5); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x-15, c.y-5); ctx.lineTo(c.x+15, c.y-5); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x-15, c.y+5); ctx.lineTo(c.x+15, c.y+5); ctx.stroke();
    } else {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x-5, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x+5, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x-5, c.y-15); ctx.lineTo(c.x-5, c.y+15); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x+5, c.y-15); ctx.lineTo(c.x+5, c.y+15); ctx.stroke();
    }
    drawPort(A.x, A.y); drawPort(B.x, B.y);
}

function drawDiode(c) {
    const ports = compPorts(c); const K = ports['1'], A = ports['2']; 
    if (!A || !K) return;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2; ctx.fillStyle = '#333';
    if (c.rot === 90) {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x, c.y-10); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(K.x, K.y); ctx.lineTo(c.x, c.y+10); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x-10, c.y-10); ctx.lineTo(c.x+10, c.y-10); ctx.lineTo(c.x, c.y+10); ctx.fill(); 
        ctx.beginPath(); ctx.moveTo(c.x-10, c.y+10); ctx.lineTo(c.x+10, c.y+10); ctx.stroke(); 
    } else {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x-10, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(K.x, K.y); ctx.lineTo(c.x+10, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(c.x-10, c.y-10); ctx.lineTo(c.x-10, c.y+10); ctx.lineTo(c.x+10, c.y); ctx.fill(); 
        ctx.beginPath(); ctx.moveTo(c.x+10, c.y-10); ctx.lineTo(c.x+10, c.y+10); ctx.stroke(); 
    }
    drawPort(A.x, A.y); drawPort(K.x, K.y);
    ctx.fillStyle = '#8e44ad'; ctx.font = 'bold 10px Arial';
    if(c.rot === 90){ ctx.fillText('A', A.x-14, A.y+4); ctx.fillText('K', K.x-14, K.y+4); }
    else { ctx.fillText('A', A.x-4, A.y-12); ctx.fillText('K', K.x-4, K.y-12); }
}

function drawBattery(c) {
    const ports = compPorts(c); const A = ports['1'], B = ports['2']; if (!A || !B) return;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2;
    if (c.rot === 90) {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x, c.y-16); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x, c.y+16); ctx.stroke();
    } else {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x-16, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x+16, c.y); ctx.stroke();
    }
    const cx = c.x, cy = c.y, r = 16;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI*2); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx-6, cy); ctx.lineTo(cx-2, cy); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx+2, cy-3); ctx.lineTo(cx+2, cy+3); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx-1, cy); ctx.lineTo(cx+5, cy); ctx.stroke();
    drawPort(A.x, A.y); drawPort(B.x, B.y);
}

function drawVarVoltage(c) {
    const ports = compPorts(c); const A = ports['1'], B = ports['2']; if (!A || !B) return;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2;
    if (c.rot === 90) {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x, c.y-18); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x, c.y+18); ctx.stroke();
    } else {
        ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(c.x-18, c.y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(B.x, B.y); ctx.lineTo(c.x+18, c.y); ctx.stroke();
    }
    ctx.beginPath(); ctx.arc(c.x, c.y, 18, 0, Math.PI*2); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(c.x, c.y); ctx.lineTo(c.x + 10, c.y - 10); ctx.stroke();
    drawPort(A.x, A.y); drawPort(B.x, B.y);
}

function drawGround(c) {
    const p = compPorts(c)['1']; if (!p) return;
    const x = p.x; const y0 = p.y;
    ctx.strokeStyle = '#333'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y0 + 22); ctx.stroke();
    const y1 = y0 + 26; const y2 = y0 + 32; const y3 = y0 + 38;
    ctx.beginPath(); ctx.moveTo(x - 18, y1); ctx.lineTo(x + 18, y1); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(x - 12, y2); ctx.lineTo(x + 12, y2); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(x - 6,  y3); ctx.lineTo(x + 6,  y3); ctx.stroke();
    drawPort(p.x, p.y);
}

function drawLabel(c) {
    ctx.fillStyle = '#333'; ctx.font = '12px Inter, Arial, sans-serif';
    const ref = c.ref ? c.ref : (c.type); const val = c.value ? ` ${c.value}` : '';
    ctx.fillText(`${ref}${val}`, c.x - c.w/2, c.y + c.h/2 + 14);
}

function drawComponent(c) {
    ctx.save();
    if (hover && hover.id === c.id) {
        ctx.fillStyle = 'rgba(85,86,255,0.08)';
        if (c.rot === 90) { ctx.fillRect(c.x - c.h/2, c.y - c.w/2, c.h, c.w); } 
        else { ctx.fillRect(c.x - c.w/2, c.y - c.h/2, c.w, c.h); }
    }
    if (c.type === 'GND') drawGround(c);
    else if (c.type === 'VK') drawVarVoltage(c);
    else if (c.type === 'R') drawResistor(c);
    else if (c.type === 'C') drawCapacitor(c);
    else if (c.type === 'D') drawDiode(c);
    else drawBattery(c);
    drawLabel(c); ctx.restore();
}

function drawWires() {
    ctx.strokeStyle = '#0f8cff'; ctx.lineWidth = 2;
    wires.forEach((w) => {
        const c1 = components.find(c => c.id===w.from.compId);
        const c2 = components.find(c => c.id===w.to.compId);
        if (!c1 || !c2) return;
        const p1 = compPorts(c1)[w.from.port]; const p2 = compPorts(c2)[w.to.port];
        if (!p1 || !p2) return;
        
        ctx.beginPath(); ctx.moveTo(p1.x, p1.y);
        if (w.points && w.points.length > 0) { w.points.forEach(pt => ctx.lineTo(pt.x, pt.y)); }
        ctx.lineTo(p2.x, p2.y); ctx.stroke();
    });

    if (wiring) {
        ctx.strokeStyle = '#0f8cff'; ctx.setLineDash([4,3]);
        ctx.beginPath(); ctx.moveTo(wiring.points[0].x, wiring.points[0].y);
        wiring.points.forEach(pt => ctx.lineTo(pt.x, pt.y));
        const lastPt = wiring.points[wiring.points.length - 1];
        ctx.lineTo(wiring.currentX, lastPt.y); 
        ctx.lineTo(wiring.currentX, wiring.currentY); 
        ctx.stroke(); ctx.setLineDash([]);
    }
}

function drawProbe(p) {
    ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI*2);
    ctx.fillStyle = 'rgba(255,255,255,0.85)'; ctx.fill();
    ctx.lineWidth = 3; ctx.strokeStyle = p.color; ctx.stroke();
    ctx.beginPath(); ctx.moveTo(p.x + p.r*0.7, p.y + p.r*0.7);
    ctx.lineTo(p.x + p.r*2.2, p.y + p.r*2.2); ctx.lineWidth = 4; ctx.stroke();
    if (p.attachedTo) {
        ctx.beginPath(); ctx.arc(p.attachedTo.x, p.attachedTo.y, 4, 0, Math.PI*2);
        ctx.fillStyle = p.color; ctx.fill();
    }
}

function renderCanvas() {
    ctx.clearRect(0,0,canvas.width, canvas.height); 
    drawGrid(); drawWires(); components.forEach(drawComponent);
    drawProbe(canvasProbes.red); drawProbe(canvasProbes.black);
}

function getMousePos(evt) {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    return { 
        x: (evt.clientX - rect.left) * scaleX, 
        y: (evt.clientY - rect.top) * scaleY 
    };
}

function getCompAt(x, y) {
    for (let i = components.length - 1; i >= 0; i--) {
        const c = components[i];
        const w = c.rot === 90 ? c.h : c.w;
        const h = c.rot === 90 ? c.w : c.h;
        if (x >= c.x - w/2 && x <= c.x + w/2 && y >= c.y - h/2 && y <= c.y + h/2) return c;
    }
    return null;
}

function getPortAt(x, y) {
    for (let c of components) {
        const ports = compPorts(c);
        for (let p in ports) {
            if (Math.hypot(ports[p].x - x, ports[p].y - y) <= PORT_RADIUS + 3) {
                return { compId: c.id, port: p, x: ports[p].x, y: ports[p].y };
            }
        }
    }
    return null;
}

canvas.addEventListener('contextmenu', e => { if (tool === 'wire') e.preventDefault(); });

canvas.addEventListener('mousedown', (e) => {
    const pos = getMousePos(e);
    const sx = snap(pos.x); const sy = snap(pos.y);

    if (tool === 'select') {
        if (Math.hypot(pos.x - canvasProbes.red.x, pos.y - canvasProbes.red.y) <= canvasProbes.red.r) { dragging = canvasProbes.red; return; }
        if (Math.hypot(pos.x - canvasProbes.black.x, pos.y - canvasProbes.black.y) <= canvasProbes.black.r) { dragging = canvasProbes.black; return; }
        const c = getCompAt(pos.x, pos.y);
        if (c) { dragging = c; dragging.offsetX = c.x - sx; dragging.offsetY = c.y - sy; }
    } else if (tool === 'wire') {
        if (e.button === 2) { wiring = null; renderCanvas(); return; }
        const p = getPortAt(pos.x, pos.y);
        if (!wiring) {
            if (p) { wiring = { from: p, points: [{x: p.x, y: p.y}], currentX: p.x, currentY: p.y }; }
        } else {
            if (p && (p.compId !== wiring.from.compId || p.port !== wiring.from.port)) {
                const lastPt = wiring.points[wiring.points.length - 1];
                const newPoints = [...wiring.points, {x: p.x, y: lastPt.y}];
                wires.push({ from: wiring.from, to: p, points: newPoints });
                wiring = null;
            } else if (!p) {
                const lastPt = wiring.points[wiring.points.length - 1];
                wiring.points.push({x: sx, y: lastPt.y}); wiring.points.push({x: sx, y: sy}); 
            }
        }
        renderCanvas();
    }
});

canvas.addEventListener('mousemove', (e) => {
    const pos = getMousePos(e); let needsRender = false;
    if (dragging) {
        const sx = snap(pos.x); const sy = snap(pos.y);
        if (dragging.isProbe) {
            dragging.x = sx; dragging.y = sy; dragging.attachedTo = null; 
        } else {
            dragging.x = sx + dragging.offsetX; dragging.y = sy + dragging.offsetY;
        }
        needsRender = true;
    } else if (wiring) {
        const p = getPortAt(pos.x, pos.y);
        if (p) { wiring.currentX = p.x; wiring.currentY = p.y; } 
        else { wiring.currentX = snap(pos.x); wiring.currentY = snap(pos.y); }
        needsRender = true;
    } else {
        const c = getCompAt(pos.x, pos.y);
        if (c !== hover) { hover = c; needsRender = true; }
    }
    if (needsRender) renderCanvas();
});

canvas.addEventListener('mouseup', (e) => {
    if (dragging) {
        if (dragging.isProbe) {
            const pos = getMousePos(e); const p = getPortAt(pos.x, pos.y);
            if (p) { dragging.x = p.x; dragging.y = p.y; dragging.attachedTo = p; }
        }
        dragging = null; renderCanvas();
    }
});

canvas.addEventListener('dblclick', (e) => {
    const pos = getMousePos(e); const c = getCompAt(pos.x, pos.y);
    if (c) {
        const val = prompt(`Enter value for ${c.type} (e.g., 10k, 100nF, 9V):`, c.value);
        if (val !== null) { c.value = val; renderCanvas(); }
    }
});

document.addEventListener('keydown', (e) => {
    if (document.getElementById('designerSection').classList.contains('hidden')) return;
    if (e.key === 'Escape' && wiring) { wiring = null; renderCanvas(); } 
    else if (hover && (e.key === 'Delete' || e.key === 'Backspace')) {
        components = components.filter(c => c.id !== hover.id);
        wires = wires.filter(w => w.from.compId !== hover.id && w.to.compId !== hover.id);
        hover = null; renderCanvas();
    } else if (hover && (e.key === 'r' || e.key === 'R')) {
        hover.rot = hover.rot === 0 ? 90 : 0; renderCanvas();
    }
});

async function doneMeasureDesigner() {
    if (window.isRobotMoving) return;
    showToast("Returning probes to storage...");
    try {
        const res = await fetch('/probes_return', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            showToast("Probes returned.");
            canvasProbes.red.attachedTo = null; canvasProbes.red.x = 30; canvasProbes.red.y = 30;
            canvasProbes.black.attachedTo = null; canvasProbes.black.x = 70; canvasProbes.black.y = 30;
            renderCanvas();
            
            // --- NEW: Remove grid highlights when done ---
            document.querySelectorAll('#designerGrid td.cell').forEach(td => {
                td.classList.remove('probe-red', 'probe-darkpink');
            });
            // ---------------------------------------------
            
        } else { showToast("Return failed: " + data.message); }
    } catch (err) { showToast("Request error: " + err); }
}

async function measureDesignerVoltage() {
    if (window.isRobotMoving) return;
    if (!canvasProbes.red.attachedTo || !canvasProbes.black.attachedTo) { showToast('Place both RED and BLACK probes on component ports first.'); return; }
    const uf = {};
    function find(i) { if(uf[i]===undefined) uf[i]=i; while(uf[i]!==i) { i=uf[i]; } return i; }
    function union(i, j) { uf[find(i)] = find(j); }
    
    wires.forEach(w => { union(`${w.from.compId}_${w.from.port}`, `${w.to.compId}_${w.to.port}`); });
    const netGroups = {};
    components.forEach(c => {
        const ports = compPorts(c);
        for(let p in ports) {
            const root = find(`${c.id}_${p}`);
            if(!netGroups[root]) netGroups[root] = [];
            netGroups[root].push({ ref: (c.ref || c.type + c.id), pin: p });
        }
    });
    
    const rootToNetName = {}; let netIdx = 1;
    for(let root in netGroups) {
        if(netGroups[root].length > 1) { rootToNetName[root] = 'Net_'+netIdx; netIdx++; }
    }
    
    const redRoot = find(`${canvasProbes.red.attachedTo.compId}_${canvasProbes.red.attachedTo.port}`);
    const blackRoot = find(`${canvasProbes.black.attachedTo.compId}_${canvasProbes.black.attachedTo.port}`);
    const targetRedNet = rootToNetName[redRoot]; const targetBlackNet = rootToNetName[blackRoot];
    
    if (!targetRedNet || !targetBlackNet) { showToast('Both probes must be connected to wired connections (Nets).'); return; }
    document.getElementById('designerStatus').textContent = 'Robot is moving to measure...';
    window.isRobotMoving = true;
    try {
        // Clear previous highlights
        document.querySelectorAll('#designerGrid td.cell').forEach(td => {
            td.classList.remove('probe-red', 'probe-darkpink');
        });

        // Step 1: Move RED Probe
        const resRed = await fetch('/measure_single_net', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ probe: 'RED', net_name: targetRedNet })
        });
        const dataRed = await resRed.json();
        if (dataRed.status !== 'ok') throw new Error(dataRed.message || 'RED Probe failed');
        
        // Immediately color RED slot
        const redCell = document.querySelector(`#designerGrid td.cell[data-slot="${dataRed.target_slot}"]`);
        if (redCell) redCell.classList.add('probe-red');
        document.getElementById('designerStatus').textContent = 'Robot is moving BLACK probe...';

        // Step 2: Move BLACK Probe
        const resBlack = await fetch('/measure_single_net', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ probe: 'BLACK', net_name: targetBlackNet })
        });
        const dataBlack = await resBlack.json();
        if (dataBlack.status !== 'ok') throw new Error(dataBlack.message || 'BLACK Probe failed');

        // Immediately color BLACK slot
        const blackCell = document.querySelector(`#designerGrid td.cell[data-slot="${dataBlack.target_slot}"]`);
        if (blackCell) blackCell.classList.add('probe-darkpink');
        
        // Step 3: Finish and Announce
        const msg = `Measuring voltage between ${targetRedNet} and ${targetBlackNet}.`;
        document.getElementById('designerStatus').textContent = msg;
        showToast('Measurement executed.');
        fetch('/announce_text', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: msg }) });

    } catch (err) {
        showToast('Request error: ' + err.message);
        document.getElementById('designerStatus').textContent = 'Error: ' + err.message;
    } finally { 
        window.isRobotMoving = false; 
    }
}

function validateCanvas() {
    if (components.length === 0) return { valid: false, msg: 'Canvas is empty!' };
    const uf = {};
    function find(i) { if(uf[i]===undefined) uf[i]=i; while(uf[i]!==i) { i=uf[i]; } return i; }
    function union(i, j) { uf[find(i)] = find(j); }
    wires.forEach(w => { union(`${w.from.compId}_${w.from.port}`, `${w.to.compId}_${w.to.port}`); });
    
    let hasShort = false, shortRef = ""; let hasOpen = false, openRef = ""; const netCounts = {};
    components.forEach(c => {
        const ports = compPorts(c);
        if (ports['1'] && ports['2'] && find(`${c.id}_1`) === find(`${c.id}_2`)) {
            hasShort = true; shortRef = c.ref || c.type + c.id;
        }
        for(let p in ports) {
            const root = find(`${c.id}_${p}`);
            if(!netCounts[root]) netCounts[root] = 0;
            netCounts[root]++;
        }
    });

    if (hasShort) return { valid: false, msg: `Build Aborted! Circuit Error: ${shortRef} is short-circuited. Please fix the circuit first.` };
    components.forEach(c => {
        const ports = compPorts(c);
        for(let p in ports) {
            const root = find(`${c.id}_${p}`);
            if(netCounts[root] === 1) { hasOpen = true; openRef = c.ref || c.type + c.id; }
        }
    });
    if (hasOpen) return { valid: false, msg: `Build Aborted! Circuit Error: ${openRef} has an open connection. Please fix the circuit first.` };
    return { valid: true };
}

async function applyCanvasPlan() {
    const val = validateCanvas();
    if (!val.valid) { showCriticalError(val.msg); document.getElementById('designerStatus').textContent = val.msg; return; }
    
    const uf = {};
    function find(i) { if(uf[i]===undefined) uf[i]=i; while(uf[i]!==i) { i=uf[i]; } return i; }
    function union(i, j) { uf[find(i)] = find(j); }
    
    wires.forEach(w => { union(`${w.from.compId}_${w.from.port}`, `${w.to.compId}_${w.to.port}`); });
    const netGroups = {};
    components.forEach(c => {
        const ports = compPorts(c);
        for(let p in ports) {
            const root = find(`${c.id}_${p}`);
            if(!netGroups[root]) netGroups[root] = [];
            let compRef = c.ref || c.type + c.id;
            if (c.type === 'VK') compRef = compRef.replace('VK', 'V');
            netGroups[root].push({ ref: compRef, pin: p }); 
        }
    });
    
    const netlistNets = {}; let netIdx = 1;
    for(let root in netGroups) {
        if(netGroups[root].length > 1) { netlistNets['Net_'+netIdx] = netGroups[root]; netIdx++; }
    }
    
    const counts = {}; const netlistComps = [];
    components.forEach(c => {
        if (c.type !== 'GND') {
            counts[c.type] = (counts[c.type] || 0) + 1;
            let compRef = c.ref || c.type + c.id;
            if (c.type === 'VK') compRef = compRef.replace('VK', 'V');
            netlistComps.push({ ref: compRef, type: c.type === 'VK' ? 'V' : c.type, value: c.value || '' });
        }
    });
    
    const payload = { components: netlistComps, nets: netlistNets, counts: counts };
    lastParsedNetlist = payload; // Update global for Save to Library
    document.getElementById('designerStatus').textContent = 'Planning placement...';
    try {
        let res = await fetch('/apply_designer_plan', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ netlist: payload, force: false })
        });
        let data = await res.json();
        if (data.status === 'confirmation_needed') {
            // Substitutions are never applied without the operator's consent.
            const ok = confirm('Some values are not in stock:\n' + (data.alerts || []).map(a => a.msg).join('\n') + '\n\nUse these substitutions?');
            if (!ok) { document.getElementById('designerStatus').textContent = 'Cancelled: substitutions not accepted.'; return; }
            res = await fetch('/apply_designer_plan', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ netlist: payload, force: true })
            });
            data = await res.json();
        }
        if (data.status === 'ok') {
            occupiedSlots = new Set(data.occupied_slots || []);
            groundSlots = new Set(data.ground_slots || []); // <-- Load exact ground locations!
            
            applyOccupancy('designerGrid');
            document.getElementById('designerStatus').textContent = 'Plan applied successfully.';
            
            if (data.recognized_circuit) {
                showLibraryMatch(data.recognized_circuit.name, data.recognized_circuit.description);
            }
            
            if(data.synthesis_report && data.synthesis_report !== 'No synthesis required.') { showToast(data.synthesis_report); } 
            else { showToast('Plan applied.'); }
        } else {
            showToast(data.message || 'Plan failed');
            document.getElementById('designerStatus').textContent = data.message || 'Plan failed.';
        }
    } catch(e) {
        showToast('Error applying plan'); document.getElementById('designerStatus').textContent = 'Error: ' + e;
    }
}

async function buildFromDesigner() {
    if (window.isRobotMoving) return;
    const val = validateCanvas();
    if (!val.valid) { showCriticalError(val.msg); document.getElementById('designerStatus').textContent = val.msg; return; }
    try {
        const res = await fetch('/build', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            showToast('Build started from Canvas...');
            document.getElementById('designerStatus').textContent = 'Build started... Check terminal.';
        } else { 
            showCriticalError(data.message || 'Build failed.'); 
            document.getElementById('designerStatus').textContent = 'Build aborted by safety check.';
        }
    } catch(err) { showToast('Request error: ' + err); }
}

renderCanvas();

function applyOccupancy(gridId) {
    document.querySelectorAll(`#${gridId} td.cell`).forEach(td => {
        const slot = td.dataset.slot;
        td.classList.remove('faded', 'faded-gnd'); // Clear colors first
        
        if (occupiedSlots.has(slot)) {
            // If it is exactly the ground jumper hole, paint it black
            if (groundSlots.has(slot)) {
                td.classList.add('faded-gnd'); 
            } else { 
                // Otherwise, it's a normal component, paint it blue
                td.classList.add('faded'); 
            }
        }
    });
}

document.getElementById('uploadForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fileEl = document.getElementById('fileInput'); if (!fileEl.files[0]) return;
    const fd = new FormData(); fd.append('file', fileEl.files[0]);
    document.getElementById('uploadStatus').textContent = 'Uploading...';
    try {
        let res = await fetch('/upload', { method: 'POST', body: fd });
        let data = await res.json();
        if (data.status === 'confirmation_needed') {
            // Substitutions are never applied without the operator's consent.
            const ok = confirm('Some values are not in stock:\n' + (data.alerts || []).map(a => a.msg).join('\n') + '\n\nUse these substitutions?');
            if (!ok) { document.getElementById('uploadStatus').textContent = 'Cancelled: substitutions not accepted.'; return; }
            const fd2 = new FormData(); fd2.append('force', 'true');
            res = await fetch('/upload', { method: 'POST', body: fd2 });
            data = await res.json();
        }
        if (data.status === 'ok') {
            occupiedSlots = new Set(data.occupied_slots || []);
            groundSlots = new Set(data.ground_slots || []); // <-- Load exact ground locations!
            
            document.getElementById('uploadStatus').textContent = 'Upload successful. Probe grid enabled.';
            document.getElementById('uploadForm').classList.add('hidden');
            document.getElementById('probeControls').classList.remove('hidden');
            applyOccupancy('probeGrid');
            lastParsedNetlist = data.parsed_netlist || null;
            const recStatus = document.getElementById('recognitionStatus');
            if (data.recognized_circuit) {
                recStatus.style.display = 'block';
                recStatus.innerHTML = `🔍 Recognized Circuit: <strong>${data.recognized_circuit.name}</strong><br><span style="font-weight:normal; color:#555; font-size: 13px;">${data.recognized_circuit.description}</span>`;
                showToast(`Circuit recognized: ${data.recognized_circuit.name}`);
                showLibraryMatch(data.recognized_circuit.name, data.recognized_circuit.description);
            } else { recStatus.style.display = 'none'; recStatus.innerHTML = ''; }
            targetRedNet = null; targetBlackNet = null;
            const graphEl = document.getElementById('circuitGraph');
            if (graphEl && lastParsedNetlist) {
                graphEl.style.display = 'block'; drawCircuitGraph(lastParsedNetlist);
            }
            if (data.synthesis_report && data.synthesis_report !== 'No synthesis required.') { showToast(data.synthesis_report); }
        } else { document.getElementById('uploadStatus').textContent = data.message || 'Upload failed.'; }
    } catch (err) { document.getElementById('uploadStatus').textContent = 'Upload error: ' + err; }
});

const redBtn = document.getElementById('redToggle'); const blackBtn = document.getElementById('blackToggle');
function setProbeSelection(which) {
    if (window.isRobotMoving) return; 
    if (which === 'RED') {
        redActive = true; blackActive = false; redBtn.classList.add('probe-active'); blackBtn.classList.remove('probe-active');
        document.getElementById('probeStatus').textContent = 'RED selected. Click a grid cell or a NET in the graph to queue.';
    } else if (which === 'BLACK') {
        blackActive = true; redActive = false; blackBtn.classList.add('probe-active'); redBtn.classList.remove('probe-active');
        document.getElementById('probeStatus').textContent = 'BLACK selected. Click a grid cell or a NET in the graph to queue.';
    } else {
        redActive = false; blackActive = false; redBtn.classList.remove('probe-active'); blackBtn.classList.remove('probe-active');
        document.getElementById('probeStatus').textContent = 'Selection cleared.';
    }
}

redBtn.addEventListener('click', () => { if (redActive) setProbeSelection(null); else setProbeSelection('RED'); });
blackBtn.addEventListener('click', () => { if (blackActive) setProbeSelection(null); else setProbeSelection('BLACK'); });

document.querySelectorAll('#probeGrid td.cell').forEach(td => {
    td.addEventListener('click', async () => {
        if (window.isRobotMoving) return; 
        const slot = td.dataset.slot;
        if (!redActive && !blackActive) { showToast('Select RED or BLACK first.'); return; }
        const probe = redActive ? 'RED' : 'BLACK';
        document.getElementById('probeStatus').textContent = `Moving ${probe} to ${slot}...`;
        window.isRobotMoving = true;
        try {
            const res = await fetch('/probe_move', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ probe, slot })
            });
            const data = await res.json();
            if (data.status === 'ok') {
                if (probe === 'RED') { td.classList.add('probe-red'); redBtn.classList.remove('probe-active'); redBtn.classList.add('probe-inuse'); redActive = false; } 
                else { td.classList.add('probe-black'); blackBtn.classList.remove('probe-active'); blackBtn.classList.add('probe-inuse'); blackActive = false; }
                td.classList.add('flash-ok'); setTimeout(() => td.classList.remove('flash-ok'), 650);
                document.getElementById('probeStatus').textContent = `${probe} placed at ${slot}.`;
            } else { showToast(data.message || 'Probe move failed.'); document.getElementById('probeStatus').textContent = data.message || 'Probe move failed.'; }
        } catch (err) { showToast('Request error: ' + err); document.getElementById('probeStatus').textContent = 'Request error: ' + err; } 
        finally { window.isRobotMoving = false; }
    });
});

document.getElementById('executeMeasureBtn').addEventListener('click', async (e) => {
    e.preventDefault(); if (window.isRobotMoving) return;
    const s = document.getElementById('probeStatus');
    if (!targetRedNet || !targetBlackNet) {
        showToast('Queue both RED and BLACK nets first via graph.');
        s.textContent = 'Queue both RED and BLACK nets first via graph, then press Measure Voltage.'; return;
    }
    window.isRobotMoving = true; s.textContent = 'Robot is moving to measure...';
    
    try {
        // Clear previous highlights
        document.querySelectorAll('#probeGrid td.cell').forEach(td => td.classList.remove('probe-red', 'probe-darkpink'));

        // Step 1: Move RED Probe
        const resRed = await fetch('/measure_single_net', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ probe: 'RED', net_name: targetRedNet })
        });
        const dataRed = await resRed.json();
        if (dataRed.status !== 'ok') throw new Error(dataRed.message || 'RED Probe failed');
        
        // Immediately color RED slot
        const redCell = document.querySelector(`#probeGrid td.cell[data-slot="${dataRed.target_slot}"]`);
        if (redCell) redCell.classList.add('probe-red');
        s.textContent = 'Robot is moving BLACK probe...';

        // Step 2: Move BLACK Probe
        const resBlack = await fetch('/measure_single_net', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ probe: 'BLACK', net_name: targetBlackNet })
        });
        const dataBlack = await resBlack.json();
        if (dataBlack.status !== 'ok') throw new Error(dataBlack.message || 'BLACK Probe failed');

        // Immediately color BLACK slot
        const blackCell = document.querySelector(`#probeGrid td.cell[data-slot="${dataBlack.target_slot}"]`);
        if (blackCell) blackCell.classList.add('probe-darkpink');
        
        // Step 3: Finish and Announce
        const msg = `Measuring voltage between ${targetRedNet} and ${targetBlackNet}.`;
        s.textContent = msg;
        showToast('Measurement executed.');
        fetch('/announce_text', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: msg }) });
        
        targetRedNet = null; targetBlackNet = null;
    } catch (err) { 
        showToast('Request error: ' + err.message); s.textContent = 'Error: ' + err.message;
    } finally { 
        window.isRobotMoving = false; 
    }
});

document.getElementById('doneMeasure').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    document.getElementById('probeStatus').textContent = 'Returning probes to storage...';
    try {
        const res = await fetch('/probes_return', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            document.getElementById('probeStatus').textContent = 'Probes returned.';
            redBtn.classList.remove('probe-inuse'); blackBtn.classList.remove('probe-inuse');
            
            // --- NEW: Remove grid highlights when done ---
            document.querySelectorAll('#probeGrid td.cell').forEach(td => {
                td.classList.remove('probe-red', 'probe-darkpink');
            });
            // ---------------------------------------------
            
        } else { document.getElementById('probeStatus').textContent = data.message || 'Return failed.'; }
    } catch (err) { document.getElementById('probeStatus').textContent = 'Request error: ' + err; }
});

document.getElementById('nextCircuitBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    try {
        const res = await fetch('/reset_system', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            document.getElementById('probeControls').classList.add('hidden');
            document.getElementById('uploadForm').classList.remove('hidden');
            document.getElementById('uploadStatus').textContent = '';
            document.getElementById('probeStatus').textContent = '';
            redActive = false; blackActive = false; targetRedNet = null; targetBlackNet = null;
            redBtn.classList.remove('probe-inuse', 'probe-active'); blackBtn.classList.remove('probe-inuse', 'probe-active');
            const graphEl = document.getElementById('circuitGraph');
            if (graphEl) graphEl.style.display = 'none';
            lastParsedNetlist = null; circuitNetwork = null;
            const fileEl = document.getElementById('fileInput'); if (fileEl) fileEl.value = '';
            showToast('System ready for next circuit');
        } else { showToast(data.message || 'Reset failed.'); }
    } catch (err) { showToast('Request error: ' + err); }
});
// --- UPLOAD PAGE BUILD BUTTON LOGIC ---
document.getElementById('buildBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) {
        showToast("Robot is currently moving. Please wait.");
        return;
    }

    try {
        const uploadStat = document.getElementById('uploadStatus');
        if (uploadStat) { uploadStat.textContent = 'Sending build command to robot...'; }
        
        // This triggers the Python backend build sequence!
        const res = await fetch('/build', { method: 'POST' });
        const data = await res.json();
        
        if (data.status === 'ok') {
            showToast('Build started...');
            if (uploadStat) { uploadStat.textContent = 'Build started... Check terminal for progress.'; }
        } else { 
            showCriticalError(data.message || 'Build failed.'); 
            if (uploadStat) { uploadStat.textContent = 'Build aborted by safety check.'; }
        }
    } catch (err) { 
        showToast('Request error: ' + err); 
    }
});
// -------------- MANUAL MODE -----------------
document.querySelectorAll('#trayGrid td.tray-cell').forEach(td => {
    td.addEventListener('click', async () => {
        if (window.isRobotMoving) return;
        if (selectedTrayCell) selectedTrayCell.style.borderColor = '#ccc';
        selectedTrayCell = td;
        const slot = td.dataset.slot;
        td.style.borderColor = '#0f8cff'; td.style.borderWidth = '2px';
        
        document.getElementById('manualStatus').textContent = `Moving XY to ${slot}...`;
        window.isRobotMoving = true;
        try {
            const res = await fetch('/manual_move_xy', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ slot: slot }) });
            const data = await res.json();
            if(data.status === 'ok') { document.getElementById('manualStatus').textContent = `Reached ${slot}. Press 'Pick'.`; } 
            else { document.getElementById('manualStatus').textContent = `Move failed: ${data.message}`; }
        } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
        window.isRobotMoving = false;
    });
});

document.querySelectorAll('#boardGrid td.cell').forEach(td => {
    td.addEventListener('click', async () => {
        if (window.isRobotMoving) return;
        if (selectedBoardCell) selectedBoardCell.classList.remove('selected');
        selectedBoardCell = td;
        const slot = td.dataset.slot;
        td.classList.add('selected');
        
        document.getElementById('manualStatus').textContent = `Moving XY to target ${slot}...`;
        window.isRobotMoving = true;
        try {
            const res = await fetch('/manual_move_xy', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ slot: slot }) });
            const data = await res.json();
            if(data.status === 'ok') { document.getElementById('manualStatus').textContent = `Reached ${slot}. Press 'Place'.`; } 
            else { document.getElementById('manualStatus').textContent = `Move failed: ${data.message}`; }
        } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
        window.isRobotMoving = false;
    });
});

document.getElementById('pickBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    if (!selectedTrayCell) { showToast('Select a tray cell first.'); return; }
    
    document.getElementById('manualStatus').textContent = `Executing Pick...`;
    window.isRobotMoving = true;
    try {
        const res = await fetch('/manual_pick', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            isHoldingComponent = true; showToast("Picked component!");
            document.getElementById('manualStatus').textContent = `Holding component. Select a board cell to move there.`;
        } else { document.getElementById('manualStatus').textContent = `Pick failed: ${data.message}`; }
    } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
    window.isRobotMoving = false;
});

document.getElementById('placeBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    if (!selectedBoardCell) { showToast('Select a board cell first.'); return; }
    if (!isHoldingComponent) { showToast('Robot is not holding a component!'); return; }
    
    document.getElementById('manualStatus').textContent = `Executing Place...`;
    window.isRobotMoving = true;
    try {
        const res = await fetch('/manual_place', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            isHoldingComponent = false;
            selectedBoardCell.classList.add('faded'); occupiedSlots.add(selectedBoardCell.dataset.slot);
            showToast("Placed component!");
            document.getElementById('manualStatus').textContent = `Placement complete. Select a new tray component.`;
        } else { document.getElementById('manualStatus').textContent = `Place failed: ${data.message}`; }
    } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
    window.isRobotMoving = false;
});

document.getElementById('pickProbeBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    
    document.getElementById('manualStatus').textContent = `Executing Probe Pick...`;
    window.isRobotMoving = true;
    try {
        const res = await fetch('/manual_pick_probe', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            isHoldingComponent = true; showToast("Picked probe!");
            document.getElementById('manualStatus').textContent = `Holding probe. Select a board cell to move there.`;
        } else { document.getElementById('manualStatus').textContent = `Probe Pick failed: ${data.message}`; }
    } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
    window.isRobotMoving = false;
});

document.getElementById('placeProbeBtn').addEventListener('click', async () => {
    if (window.isRobotMoving) return;
    if (!isHoldingComponent) { showToast('Robot is not holding a probe!'); return; }
    
    document.getElementById('manualStatus').textContent = `Executing Probe Place...`;
    window.isRobotMoving = true;
    try {
        const res = await fetch('/manual_place_probe', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
            isHoldingComponent = false;
            showToast("Placed probe!");
            document.getElementById('manualStatus').textContent = `Probe Placement complete.`;
        } else { document.getElementById('manualStatus').textContent = `Probe Place failed: ${data.message}`; }
    } catch(e) { document.getElementById('manualStatus').textContent = `Error: ${e}`; }
    window.isRobotMoving = false;
});

document.getElementById('goHomeBtn').addEventListener('click', async (e) => {
    e.preventDefault();
    if (window.isRobotMoving) return;
    const s = document.getElementById('homeStatus'); s.textContent = 'Homing...';
    try {
        const res = await fetch('/go_home', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') { showToast('Returned to home'); s.textContent = 'At home.'; } 
        else { showToast(data.message || 'Home failed.'); s.textContent = 'Home failed.'; }
    } catch (err) { showToast('Request error: ' + err); s.textContent = 'Home request error.'; }
});

function jogRobot(dx, dy, dz) {
    if (window.isRobotMoving) return;
    const step = parseInt(document.getElementById('stepSize').value, 10) || 10;
    const payload = { x: dx * step, y: dy * step, z: dz * step };
    document.getElementById('jogStatus').innerHTML = `Jogging X:${payload.x} Y:${payload.y} Z:${payload.z}...`;
    
    fetch('/jog', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    }).then(res => res.json()).then(data => {
        if (data.status === 'ok') { document.getElementById('jogStatus').innerHTML = `Moved. Current Pos: X:${data.position.x} Y:${data.position.y} Z:${data.position.z}`; } 
        else { showToast(data.message || 'Jog failed'); document.getElementById('jogStatus').innerHTML = 'Jog failed.'; }
    }).catch(err => { showToast('Jog error: ' + err); document.getElementById('jogStatus').innerHTML = 'Jog error.'; });
}

// INVERTED BUTTON AND KEYBOARD LISTENERS
document.getElementById('xUpBtn').addEventListener('click', () => jogRobot(-1, 0, 0));
document.getElementById('xDownBtn').addEventListener('click', () => jogRobot(1, 0, 0));
document.getElementById('yLeftBtn').addEventListener('click', () => jogRobot(0, 1, 0));
document.getElementById('yRightBtn').addEventListener('click', () => jogRobot(0, -1, 0));
document.getElementById('zUpBtn').addEventListener('click', () => jogRobot(0, 0, -1));
document.getElementById('zDownBtn').addEventListener('click', () => jogRobot(0, 0, 1));

document.addEventListener('keydown', (e) => {
    if (document.getElementById('manualSection').classList.contains('hidden')) return;
    if (e.key === 'ArrowUp') { e.preventDefault(); jogRobot(-1, 0, 0); }
    if (e.key === 'ArrowDown') { e.preventDefault(); jogRobot(1, 0, 0); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); jogRobot(0, 1, 0); }
    if (e.key === 'ArrowRight') { e.preventDefault(); jogRobot(0, -1, 0); }
    if (e.key === 'PageUp') { e.preventDefault(); jogRobot(0, 0, -1); }
    if (e.key === 'PageDown') { e.preventDefault(); jogRobot(0, 0, 1); }
});

// --- EDUCATIONAL LIBRARY LOGIC ---
let currentAnalysis = "";

function showLibraryMatch(name, desc) {
    document.getElementById('matchName').textContent = name;
    document.getElementById('matchDesc').textContent = desc;
    document.getElementById('libraryMatchModal').style.display = 'flex';
}

function openSaveLibraryModal() {
    if (!lastParsedNetlist) {
        showToast("Apply a plan or upload a circuit first!"); return;
    }
    document.getElementById('libName').value = "";
    document.getElementById('libDesc').value = "";
    document.getElementById('saveLibraryModal').style.display = 'flex';
}

async function submitSaveLibrary() {
    const name = document.getElementById('libName').value.trim();
    const desc = document.getElementById('libDesc').value.trim();
    if (!name || !desc) { showToast("Name and description required."); return; }
    
    document.getElementById('saveLibraryModal').style.display = 'none';
    showToast("Saving to Library...");
    
    try {
        const res = await fetch('/save_to_library', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: name, description: desc })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            showToast("✅ Successfully added to Knowledge Base!");
        } else {
            showToast("Failed to save: " + data.message);
        }
    } catch(err) { showToast("Error saving: " + err); }
}

async function announceCircuit() {
    if (window.isRobotMoving) { showToast("Robot is busy. Please wait."); return; }
    showToast("Analyzing circuit & generating speech...");
    try {
        const res = await fetch('/announce_topology', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') { showAnalysisPopup(data.message); } 
        else { showToast(data.message || 'Analysis failed.'); }
    } catch(err) { showToast('Request error: ' + err); }
}

function showAnalysisPopup(text) {
    if (!text || text === "") return;
    currentAnalysis = text;
    document.getElementById('analysisText').textContent = text;
    document.getElementById('analysisModal').style.display = 'flex';
    document.getElementById('infoBtn').style.display = 'flex';
}

function closeAnalysis() { document.getElementById('analysisModal').style.display = 'none'; }
function openAnalysis() {
    if (currentAnalysis) { document.getElementById('analysisModal').style.display = 'flex'; } 
    else { showToast("No analysis available yet."); }
}

console.log("Cognitive Labot Interface Loaded Successfully!");

    async function runCalibration() {
        const pickSlot = document.getElementById('calPickSlot').value.trim();
        const placeSlot = document.getElementById('calPlaceSlot').value.trim();
        const offsetX = parseFloat(document.getElementById('calOffsetX').value);
        const offsetY = parseFloat(document.getElementById('calOffsetY').value);
        const statusEl = document.getElementById('calStatus');
        
        statusEl.textContent = "Running calibration cycle... please wait.";
        try {
            const res = await fetch('/run_probe_calibration', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    pick_slot: pickSlot,
                    place_slot: placeSlot,
                    offset_x: offsetX,
                    offset_y: offsetY
                })
            });
            const data = await res.json();
            if(data.status === 'ok') {
                statusEl.textContent = "Success: " + data.message + " (Ready for next test)";
            } else {
                statusEl.textContent = "Failed: " + data.message;
            }
        } catch(e) {
            statusEl.textContent = "Error: " + e;
        }
    }
</script>

<style>
    .analysis-modal {
        display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%;
        background: rgba(0,0,0,0.6); z-index: 10000; align-items: center; justify-content: center;
        backdrop-filter: blur(4px);
    }
    .analysis-content {
        background: #fff; padding: 28px; border-radius: 12px; width: 90%; max-width: 500px;
        box-shadow: 0 20px 40px rgba(0,0,0,0.4); text-align: center; position: relative;
    }
    .analysis-content h3 { margin-top: 0; color: #2e3192; font-size: 22px; }
    .analysis-text { font-size: 18px; color: #333; line-height: 1.6; margin-bottom: 24px; font-weight: 500; }
    .close-btn {
        position: absolute; top: 12px; right: 16px; font-size: 28px; font-weight: bold;
        color: #aaa; cursor: pointer; border: none; background: none; transition: 0.2s;
    }
    .close-btn:hover { color: #dc3545; transform: scale(1.1); }
    
    .floating-info-btn {
        position: fixed; bottom: 80px; right: 20px; background: #20c997; color: white;
        width: 56px; height: 56px; border-radius: 50%; display: none; align-items: center;
        justify-content: center; font-size: 28px; box-shadow: 0 6px 14px rgba(0,0,0,0.3);
        cursor: pointer; z-index: 9998; border: none; transition: 0.2s;
    }
    .floating-info-btn:hover { background: #17a2b8; transform: scale(1.1); }
</style>

<div class="analysis-modal" id="analysisModal">
    <div class="analysis-content">
        <button class="close-btn" onclick="closeAnalysis()">×</button>
        <h3>Circuit Analysis</h3>
        <div class="analysis-text" id="analysisText">No analysis yet.</div>
        <button class="btn secondary" onclick="closeAnalysis()">Got it</button>
    </div>
</div>

<button class="floating-info-btn" id="infoBtn" onclick="openAnalysis()" title="Show Last Analysis">ℹ️</button>

<div class="analysis-modal" id="libraryMatchModal">
    <div class="analysis-content" style="border-top: 6px solid #e67e22;">
        <button class="close-btn" onclick="document.getElementById('libraryMatchModal').style.display='none'">×</button>
        <h3 style="color: #e67e22;">📚 Circuit Recognized!</h3>
        <h4 id="matchName" style="color: #333; margin-bottom: 8px;">Name</h4>
        <div class="analysis-text" id="matchDesc" style="font-size: 16px; color: #555;">Description</div>
        <button class="btn" style="background: #e67e22;" onclick="document.getElementById('libraryMatchModal').style.display='none'">Awesome!</button>
    </div>
</div>

<div class="analysis-modal" id="saveLibraryModal">
    <div class="analysis-content">
        <button class="close-btn" onclick="document.getElementById('saveLibraryModal').style.display='none'">×</button>
        <h3>💾 Save to Library</h3>
        <p style="font-size:14px; color:#555; margin-bottom: 16px;">Save this circuit so Cognitive Labot can recognize it and teach students in the future.</p>
        
        <div style="text-align: left; margin-bottom: 12px;">
            <label style="font-weight:bold; font-size:14px;">Circuit Name:</label>
            <input type="text" id="libName" style="width:95%; padding: 8px; margin-top:4px;" placeholder="e.g. My Custom Filter">
        </div>
        <div style="text-align: left; margin-bottom: 20px;">
            <label style="font-weight:bold; font-size:14px;">Educational Description:</label>
            <textarea id="libDesc" style="width:95%; height: 80px; padding: 8px; margin-top:4px;" placeholder="Explain what this circuit does for future students..."></textarea>
        </div>
        
        <button class="btn" style="background: #e67e22; width: 100%;" onclick="submitSaveLibrary()">Save Circuit</button>
    </div>
</div>

<style>
    .critical-error-modal {
        display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%;
        background: rgba(0,0,0,0.5); z-index: 10005; align-items: center; justify-content: center;
        backdrop-filter: blur(3px);
    }
    .critical-error-box {
        background: rgba(35, 35, 35, 0.95); color: #fff; padding: 30px 40px;
        border-radius: 12px; text-align: center; box-shadow: 0 15px 40px rgba(0,0,0,0.5);
        border: 1px solid #555; max-width: 450px;
    }
    .critical-error-box h2 { color: #ff4d4d; margin-top: 0; margin-bottom: 16px; font-size: 26px; }
    .critical-error-box p { font-size: 18px; margin-bottom: 24px; line-height: 1.5; }
    .critical-error-box button {
        background: #555; color: white; border: none; padding: 10px 24px;
        border-radius: 6px; font-size: 16px; cursor: pointer; transition: 0.2s;
    }
    .critical-error-box button:hover { background: #777; }
</style>

<div class="critical-error-modal" id="criticalErrorModal">
    <div class="critical-error-box">
        <h2>⚠️ Build Aborted</h2>
        <p id="criticalErrorText">Error message goes here.</p>
        <button onclick="document.getElementById('criticalErrorModal').style.display='none'">I will fix it</button>
    </div>
</div>
<div id="robot-bar-x" class="robot-bar-x"></div>
<div id="robot-bar-y" class="robot-bar-y"></div>
<div id="robot-crosshair" class="robot-crosshair"></div>

<script>
// ── Live Robot Gantry Crosshair ──
let lastRobotX = null;
let lastRobotY = null;
let lastMoveTime = Date.now();

setInterval(() => {
    fetch('/api/robot/position')
        .then(res => res.json())
        .then(data => {
            if (data.status !== 'ok') return;

            const barX  = document.getElementById('robot-bar-x');
            const barY  = document.getElementById('robot-bar-y');
            const dot   = document.getElementById('robot-crosshair');
            const els   = [barX, barY, dot];

            // ── Movement detection ──
            if (lastRobotX !== data.x || lastRobotY !== data.y) {
                lastMoveTime = Date.now();
                lastRobotX = data.x;
                lastRobotY = data.y;
                els.forEach(el => { el.classList.add('active'); el.classList.remove('idle'); });
            } else if (Date.now() - lastMoveTime > 10000) {
                els.forEach(el => el.classList.add('idle'));
            }

            // ── Find visible grid table ──
            const boardIds = ['designerGrid', 'probeGrid', 'boardGrid'];
            const trayIds  = ['designerTray', 'trayGrid'];
            const search   = data.region === 'board' ? boardIds : trayIds;
            let gridEl = null;

            for (const id of search) {
                const el = document.getElementById(id);
                if (el && el.offsetParent !== null) { gridEl = el; break; }
            }
            // Fallback: try the other region
            if (!gridEl) {
                for (const id of [...boardIds, ...trayIds]) {
                    const el = document.getElementById(id);
                    if (el && el.offsetParent !== null) { gridEl = el; break; }
                }
            }
            if (!gridEl) return;

            // ── Get reference cells (first & last data cells) ──
            const allCells = gridEl.querySelectorAll('tbody td.cell');
            if (allCells.length < 2) return;

            const firstRect = allCells[0].getBoundingClientRect();
            const lastRect  = allCells[allCells.length - 1].getBoundingClientRect();

            // Center points of corner cells
            const x1 = firstRect.left + firstRect.width / 2;
            const y1 = firstRect.top  + firstRect.height / 2;
            const x2 = lastRect.left  + lastRect.width / 2;
            const y2 = lastRect.top   + lastRect.height / 2;

            // ── Interpolate pixel position ──
            const px = x1 + data.frac_x * (x2 - x1);
            const py = y1 + data.frac_y * (y2 - y1);

            // Grid bounding rect
            const gr = gridEl.getBoundingClientRect();

            // Horizontal bar (tracks Y / row)
            barX.style.top   = py + 'px';
            barX.style.left  = gr.left + 'px';
            barX.style.width = gr.width + 'px';

            // Vertical bar (tracks X / column)
            barY.style.left   = px + 'px';
            barY.style.top    = gr.top + 'px';
            barY.style.height = gr.height + 'px';

            // Crosshair dot
            dot.style.left = px + 'px';
            dot.style.top  = py + 'px';
        })
        .catch(err => console.error("Robot poll error:", err));
}, 1000);
</script>

</body>
</html>
"""
